# BRH Admin Portal Backend
## Overview
The major components of the BRH Portal Backend are:
* REST API (API Gateway, a Lambda authorizer and a Lambda handler)
* Persistent Storage (DynamoDB)
* Workspace Account Provisioning Step Functions Workflow
* An S3 assets bucket holding the workspace baseline artifacts, and per-workspace SNS topics for usage notifications

## Persistent Storage (DynamoDB)
The DynamoDB table created as part of the backend infrastructure relies on a Partition Key and a Sort Key. The Partition Key is the user_id (parsed from the JWT ID token under `.context.user.name`). The sort key is the bmh_workspace_id. This ID is an automatically generated UUID, created when a BMH workspace request is submitted. The table has an auto-generated physical name (`bmh-admin-portal-backend-bmhworkspacetable<HASH>`), and the live name is stored in SSM parameter `/bmh/workspace-dynamodb-table`. During this request, the other internal fields are automatically created:

* total-usage: Updated automatically by provisioned Workspace Accounts
* strides-credits: If the workspace type is STRIDES credits, this will include the default (or specified) credits amount.
* soft-limit/hard-limit: An SNS message will be sent to the workspace's SNS topic when the total-usage surpasses the soft-limit and the hard-limit.
* direct_pay_limit: Used by Direct Pay workspaces.
* request_status: used to track the status of the request. It starts as `pending`, becomes `provisioning` when `/provision` is called, and `active` once limits are set or provisioning succeeds. The usage trigger lambda moves it between `active` and `above limit`. Failed provisioning leaves it as `failed` or `error`.
* Other: Any other fields sent from the UI for the workspace request are also persisted in the database.

### Global Secondary Index: bmh-workspace-index
A Global Secondary Index is provided which uses bmh_workspace_id as the Partition Key (projecting keys only). Using this index will allow looking up User IDs based on BMH Workspace ID. The physical name has a suffix (`bmh-workspace-index-<suffix>`) and is stored in SSM parameter `/bmh/workspace-dynamodb-gsindex`.

## REST API
The base URL is stored in SSM parameter `/bmh/workspaces-api/url`. The stage is `api` (so the routes below are served under `/api/`), and CORS is enabled on every resource.

| Route | Authorization |
|---|---|
| `GET /auth/get-tokens` | API Key |
| `PUT /auth/refresh-tokens` | API Key |
| `POST /workspaces` | JWT |
| `GET /workspaces` | JWT |
| `GET /workspaces/{workspace_id}` (including the special value `admin_all`) | JWT |
| `POST /workspaces/{workspace_id}/provision` | JWT |
| `PUT /workspaces/{workspace_id}/limits` | JWT |
| `PUT /workspaces/{workspace_id}/direct-pay-limit` | JWT |
| `PUT /workspaces/{workspace_id}/total-usage` | API Key (the key created for that workspace account) |

"JWT" means the Lambda authorizer, described next. Only the `/auth/*` routes and `total-usage` use an API Key.

### Authorizer (JWT)
The Lambda authorizer validates the bearer token against the keys at `{auth_oidc_uri}/.well-known/jwks`, and checks that the token's audience matches one of the client IDs in `allowed_client_id_audience` (a `|` separated list in the backend config).

* **User tokens** carry `context.user.name`, which becomes the `user_id`. They are allowed to call all of the JWT routes above.
* **Application tokens** (fetched with client_credentials) have no `context.user.name` and are keyed by the client's `azp`. They are limited to `PUT /workspaces/*/limits`, `PUT /workspaces/*/direct-pay-limit`, `GET /workspaces/*` and `POST /workspaces`. Because of the `GET /workspaces/*` pattern this includes `GET /workspaces/{id}` and also `GET /workspaces/admin_all`, but not the bare `GET /workspaces` list. They cannot call `/provision`. The user the request acts for is passed as a `user` query parameter (GET) or a `user` field in the body (POST and PUT).

The authorizer does not distinguish administrators. Any valid user token can call `GET /workspaces/admin_all` and `POST .../provision`. The UI only hides these behind an Arborist check.

### GET api/auth/get-tokens
* **Authorization**: Required, API Key.

* **Description** This request takes a `code` as a query string parameter and exchanges this code for user credentials with the configured auth service (OAuth) using the client id and client secret. Used by UI frontend.

### PUT api/auth/refresh-tokens
* **Authorization**: Required, API Key

* **Description**: Takes a refresh token and exchanges it for a new ID Token from the configured Auth service (OAuth).

* **Request:** `{"refresh_token": "<token>"}`

* **Response:** `{"id_token": "...", "refresh_token": "..."}`

### POST api/workspaces
* **Authorization**: Required, valid JWT token.

* **Description:** Assigns a unique workspace request ID, stores the request with status `pending`, and (for STRIDES types) sends the provided information to the configured request email. A root account email address of the form `root_<uuid>@<email_domain>` is generated here and stored with the request. The `Direct Pay` type uses `occ_email_domain` instead.

* **Request:** Body should be a json encoded object of key value attributes. The only required parameter in the body is `workspace_type`, which should have one of the following values: "STRIDES Credits", "STRIDES Grant" or "Direct Pay". All other attributes provided in the body json will be stored in the database.
  * **NOTE:** If the request is being sent using an `access_token` fetched using client_credentials, the body must have a parameter `user` with the email address of the user the workspace is for.

* **Direct Pay differences:** soft and hard limits are set to 0, no request email is sent, and the response also includes `workspace_request_id`.

* **Response:** Will return status code 200 and body: {"message":"success"} on success, 401 if invalid token was provided, 400 if a required attribute is missing, or 50X if an internal error occurred (an unrecognized `workspace_type` currently results in a 500).

### GET api/workspaces
* **Authorization**: Required, valid JWT Token

* **Description:** This request will return a list of Workspaces from DynamoDB which are associated with the authenticated user.

* **Response:** Will only return the Workspaces associated with the authenticated user. If no workspaces are found associated with the user, will return a status code of 204. *Note* This API Endpoint will only return a subset of values which are required for the UI to render the workspaces table (as seen below). If other values are present in the DynamoDB table, they will be omitted. The user's own `user_id` is not part of the response. Example response data structure:

      [{
          "total-usage": 216.73,
          "strides-credits": 250,
          "hard-limit": 225,
          "direct_pay_limit": 0,
          "bmh_workspace_id": "2bbdfd3b-b402-47a2-b244-b0b053dde101",
          "soft-limit": 150,
          "request_status": "active",
          "workspace_type": "STRIDES Credits",
          "nih_funded_award_number": "4325534543"
      },
      ....
      ]

### GET api/workspaces/admin_all
* **Authorization**: Required, valid JWT token

* **Description:** This is not a separate API Gateway resource. It is `GET /workspaces/{workspace_id}` called with the literal ID `admin_all`, which the handler treats as a special case. It scans the whole table and returns every item with all of its attributes. Used by the `/admin` page of the UI. This includes internal attributes such as the workspace's `api-key`, and the API does not check that the caller is an administrator.

### GET api/workspaces/{workspace_id}
* **Authorization**: Required, valid JWT token

* **Description:** This request will return a single workspace representation (see above), if a resource exists with the specified workspace_id.
  * **NOTE:** If the request is being sent using an `access_token` fetched using client_credentials, the request needs to be accompanied by a query parameter `user` with the value of the email address of the user linked with the `workspace_id`.

* **Response:** Will return a single representation of a workspace. Otherwise, will return status code 404 if no workspace with the given ID can be found.

      {
          "total-usage": 216.73,
          "strides-credits": 250,
          "hard-limit": 225,
          "direct_pay_limit": 0,
          "bmh_workspace_id": "2bbdfd3b-b402-47a2-b244-b0b053dde101",
          "soft-limit": 150,
          "request_status": "active",
          "workspace_type": "STRIDES Credits",
          "nih_funded_award_number": "4325534543"
      }

### POST api/workspaces/{workspace_id}/provision
* **Authorization**: Required, valid JWT token (user tokens only; application tokens are rejected)

* **Description**: Begins the provisioning process for a BRH Workspace. The request must currently be in `pending`, `failed` or `error` status, otherwise it is rejected.
  1. Create the account specific API Key (`workspace-<id>-key`) and a per-workspace SNS topic (`bmh-workspace-topic-<id>`). The topic is subscribed with the configured `user_services_email` and the usage trigger lambda.
  2. Store the status (`provisioning`) in the database.
  3. Start the step functions workflow (see below).

* **Request:** The body must contain `account_id`, the ID of the already-created AWS account to deploy into. It may also contain `strides_credits_amount` to override the default credits.

* **Response**: Status code 200 on success. Body: {"message":"success"}

### PUT api/workspaces/{workspace_id}/limits
* **Authorization**: Required, valid JWT token

* **Description:** Used to set the hard and soft cost and usage limits of a single workspace. Separate endpoints for hard or soft limits do not exist. Stores new values in the DynamoDB table. Both values are required, and the soft limit must be lower than the hard limit. As a side effect, the workspace's `request_status` is set to `active`.

* **Request:**

      {
          "soft-limit": 2500,
          "hard-limit": 4750
      }
  * **NOTE:** If the request is being sent using an `access_token` fetched using client_credentials, the request body must have a parameter `user` with the value of the email address of the user linked with the `workspace_id`.

  * **Request:**
      ```
      {
          "soft-limit": 2500,
          "hard-limit": 4750,
          "user": "abc@example.com"
      }
      ```

* **Response:** Returns the updated item, including internal attributes such as `api-key` and `sns-topic`, with the new values for hard and soft limits. A missing workspace or invalid values currently produce a 500 error.

### PUT api/workspaces/{workspace_id}/total-usage
* **Authorization**: Valid API Key (associated with Workspace Account)

* **Description:** Used by the workspace account to automatically set total cost and usage of that account. This method will store that information to the DynamoDB table. This will also publish a message to the workspace's SNS topic alerting if the current total cost and usage exceeds either of the limits. This should only happen when the old total cost and usage is less than the limit, and the new cost and usage is greater than the limit. The workspace must have been provisioned first, because the SNS topic is created at provisioning time.

* **Request:**

      {
          "total-usage": 234.84
      }

* **Response:** Will return 200 status code on success (with empty body '{}').

### PUT api/workspaces/{workspace_id}/direct-pay-limit
* **Authorization**: Required, valid JWT token

* **Description:** Used to set the direct pay limit of a single workspace. Stores new values in the DynamoDB table. The value must be zero or greater, at least as large as both the soft and hard limits, and not lower than the current direct pay limit.

* **Request:**

      {
          "direct_pay_limit": 250
      }
  * **NOTE:** If the request is being sent using an `access_token` fetched using client_credentials, the request body must have a parameter `user` with the value of the email address of the user linked with the `workspace_id`.

  * **Request:**
      ```
      {
          "direct_pay_limit": 250,
          "user": "abc@example.com"
      }
      ```

* **Response:** Returns the updated item with the new value for direct pay amount. A missing workspace or a value that fails validation currently produces a 500 error.


## Step Functions (Provisioning Workflow)
<img src="../images/step-functions.png" alt="Step Functions" width="400" />

> **Note:** this diagram predates the removal of several states and still shows them. The current workflow is described below.

The state machine is a short chain, and every lambda step is handled by the `step_functions_handler` lambda (the `action` field picks the handler):

1. `deploy_brh_infra_task` (action `provision_brh`): records the account ID, then, using the cross account role named by `cross_account_role_name`, deploys the BRH CloudFormation template found in `bmh_workspace/templates/BMHAccountBaseline.yml` into the workspace account as stack `brh-infrastructure-cur`. It also adds a statement for that account to the assets bucket policy so the account can read the artifacts.
2. `email_task` (action `email`): currently a no-op.
3. `success-task` (action `success`): marks the request `active`.

If either of the first two steps fails, the workflow goes to `handle-error-task` and the failure is recorded on the request.

The OCC/DDI account creation task, the SSM Run Command task, and the polling steps (`wait-polling-task`, `ssm-check-status-task`, `choice-task-command-polling`) are no longer part of the workflow.

### SNS notifications
The CDK application does **not** create a topic for the workflow itself. SNS topics are per workspace: `bmh-workspace-topic-<workspace id>` is created when `/provision` is called and carries total-usage and limit notifications. See the [backend README](../../bmh_admin_portal_backend/README.md#sns-topics-and-subscriptions) for who is subscribed and the confirmation step.

## Misc
### Receiving Emails via SES
The `POST /workspaces` request generates a unique email address which is stored with the workspace request and included in the request email sent to the STRIDES request address. This is intended to be used as the root account email address for the AWS account created for the workspace. In order to receive these emails, you can setup SES to receive emails on your behalf. This process is described in detail in the [AWS Docs](https://docs.aws.amazon.com/ses/latest/DeveloperGuide/receiving-email.html) and in brief below:

1. Verify your email domain (follow the instructions [here](https://docs.aws.amazon.com/ses/latest/DeveloperGuide/verify-domain-procedure.html))
2. Ensure your mx records are correctly configured for the domain (for domains registered with Route53, tested with the MX record set to inbound-smtp.us-east-1.amazonaws.com). *Note* SMTP inbound endpoints only exist in us-east-1, us-west-2 and eu-west-1 at the moment. For up-to-date information see [this page](https://docs.aws.amazon.com/ses/latest/DeveloperGuide/regions.html#region-endpoints)
3. Setup a receipt rule. You can setup all emails to be written to S3 and setup SNS notifications when a new email is received.
4. Send a test email to ensure everything is configured correctly.

Sending is separate from receiving. The portal sends from `request@<email_domain>`, so that identity (or the whole domain) must be verified in SES in the stack's region. While the account is in the SES sandbox, the recipient addresses (`strides_credits_request_email`, `strides_grant_request_email`) must be verified too.

## Running Back End Unit Tests
```bash
cd bmh_admin_portal_backend
# Activate python virtual env
pip install poetry
poetry install -vv
poetry run pytest -vv --cov-report xml tests
```
The authorizer's tests run separately in CI, with the dependencies from `lambdas/lambda_authorizer/requirements.txt`.
