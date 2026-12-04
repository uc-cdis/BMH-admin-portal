# BMH Admin Portal Backend

This CDK application provides the code and infrastructure to deploy the backend infrastructure used by the
BMH Portal.

## Stack: bmh-admin-portal-backend

This stack generates the CloudFormation templates which deploy the following resources:
* DynamoDB for persisting request information.
* API Gateway REST API endpoints for receiving requests from the frontend, with a Lambda authorizer that validates Fence/OIDC JWTs.
* Lambda function to handle REST API calls.
* Step Functions state machine to coordinate the BRH Workspace Provisioning Process.
* An S3 assets bucket that receives the workspace baseline artifacts from `bmh_workspace/` (built and uploaded automatically during deploy).
* An API Gateway usage plan and a test API key.
* A Lambda that reacts to usage notifications published to per-workspace SNS topics. Those topics are created at provision time, not at deploy time.

## Deployment
### Dependencies
* AWS CDK - [go here](https://docs.aws.amazon.com/cdk/latest/guide/getting_started.html) for instructions on how to install CDK.
* Python >= 3.13 and [poetry](https://python-poetry.org/).
* Docker, running. It is expected to be needed because the Lambda authorizer is bundled in a container.
* `bash` and `zip`. The stack runs `bmh_workspace/build.sh` while it is being constructed, including for `cdk ls` and `cdk synth`. Run all `cdk` commands from this directory (`bmh_admin_portal_backend/`), because the stack uses relative paths.
* AWS default profile (appropriate configuration for the AWS CLI, with default
region and account).
* An AWS Secrets Manager secret for the Fence client secret (see `auth_client_secret_arn` below).
* Amazon SES configured to send from your `email_domain`, plus verified recipients if your account is in the SES sandbox (see the [SES notes](../docs/backend/developer-backend.md#misc)).

*Note*: The OCC/DDI account creation lambda is **no longer** a dependency. The workflow does not call it.

*Note*: If this is the first time deploying a CDK application into this account, you may need to run `cdk bootstrap` before deploying this application. The stack uploads files to S3, so bootstrap is required.

### 1. Configure the deployment

Copy `bmh_admin_portal_backend/bmh_admin_portal_backend/bmh_admin_portal_config_TEMPLATE.py` to `bmh_admin_portal_backend/bmh_admin_portal_backend/bmh_admin_portal_config.py` (paths relative to the repository root). The copy is gitignored, and the stack will not synthesize without it. Keep every key from the template, even the ones that are unused.

**Needed for the stack to deploy**
* `auth_client_secret_arn` - The **complete** ARN of the Secrets Manager secret, including the random suffix. See `auth_client_secret_name` for the secret's contents.

**Deploys with an empty value, but the API breaks at runtime if you leave these blank**

| Key | Purpose |
|---|---|
| `auth_oidc_uri` | Base URL of the auth provider (i.e. `https://fence.url/user`). The authorizer fetches `<auth_oidc_uri>/.well-known/jwks` to validate tokens, and the backend uses it for token exchange. |
| `auth_client_id` | Client ID of the portal's Fence client, which must have been created with the `authorization_code` and `refresh_token` grant types (not `client_credentials`). See [Registering the Fence client](../docs/frontend/developer-frontend.md#registering-the-fence-client). |
| `auth_redirect_uri` | The redirect URL registered on that client, **exactly and with no trailing slash**: `https://<portal-domain>/login/callback`. It must be identical to the Fence client's URL and to the frontend's `NEXT_PUBLIC_OIDC_REDIRECT_URI`, because the backend repeats it when it exchanges the login code with Fence. |
| `allowed_client_id_audience` | A `\|` separated string of client IDs that are valid API audiences. Include the portal's own `auth_client_id`, plus the client IDs of any applications that call the API with client_credentials tokens (each of those is a separate Fence client created with the `client_credentials` grant), for example `portal-client-id\|app-client-id`. Treat it as required: the authorizer's fallback to `auth_client_id` never applies, because the stack always sets the variable, and an empty value makes the authorizer fail. |
| `auth_client_secret_name` | Name of the same secret. The backend lambda uses the client secret to communicate with Fence. The secret value must be **JSON with the key `fence_client_secret`**. This works with default encryption. If a CMK is used to encrypt the secret, add it to the CDK application so that the Lambda can be granted permission to use the key. |
| `cross_account_role_name` | Name of the role the provisioning workflow assumes in each workspace account. It must exist there already (see `misc_templates/cross-account-role.yml`). |
| `email_domain` | Domain for auto-generated root account emails (`root_<uuid>@<email_domain>`) and the from address for outgoing mail. It must be one of `planx-pla.net`, `brh-portal.org` or `healportal.org`. Other domains make the site lookup return nothing, and SNS subjects will read "[None]". |
| `occ_email_domain` | Domain for auto-generated root emails for Direct Pay requests. The code reads it for every workspace type, so set it even if you don't use Direct Pay. |
| `strides_credits_request_email` | Email to send requests to when a STRIDES Credits account is requested. |
| `strides_grant_request_email` | Email to send requests to when a STRIDES Grant account is requested. |
| `user_services_email` | Subscribed to each workspace's SNS topic, which carries total-usage and limit notifications. `POST .../provision` is expected to fail when subscribing the email endpoint if this is empty. |

**Present in the template but not used**
* `account_creation_lambda_arn` - Left over from the OCC/DDI lambda. Nothing reads it.
* `account_creation_asset_bucket_name` - The key must exist, but its value only fills a payload field that no step consumes. Leave it empty.
* `admin_vm_instance_id_param_name` - Unused. The AdminVM construct in the stack is commented out.

**Defaults you normally leave alone**
The SSM parameter names (`dynamodb_table_param_name`, `dynamodb_index_param_name`, `api_url_param_name`, `api_usage_id_param_name`, `brh-workspace-assets-bucket`). The lambdas can only read parameters under the `/bmh/` prefix, so any new name must keep it.

### 2. Deploy

```bash
$ cd bmh_admin_portal_backend

# Create virtual environment
$ python -m venv .venv
$ source .venv/bin/activate

# Install the python dependencies (cdk reads pyproject.toml and poetry.lock).
$ pip install poetry
$ poetry install -vv

$ cdk ls
bmh-admin-portal-backend

# Bootstrap (first time only)
$ cdk bootstrap

# Deploy the backend.
$ cdk deploy
```

`requirements.txt` only contains `-e .` and does not install the dev dependencies, so use poetry.

## Post Deployment

### Collect the values the frontend needs
* **API URL:** `aws ssm get-parameter --name /bmh/workspaces-api/url --query Parameter.Value --output text`. The value ends in `/api/`, so strip the trailing slash for `NEXT_PUBLIC_API_GW_ENDPOINT`.
* **API key:** the stack creates a key in the default usage plan, with the description "API Key which can be used for initial testing." The key's name is auto-generated, so find it by description. In the API Gateway console, open API Keys and click Show on that key, or run:
  ```bash
  aws apigateway get-api-keys --include-values \
    --query "items[?description=='API Key which can be used for initial testing.'].[id,value]" \
    --output text
  ```
  The value (not the ID) becomes `NEXT_PUBLIC_API_KEY`.

### SNS topics and subscriptions
This stack does **not** create a topic for the provisioning workflow. SNS topics are created per workspace, named `bmh-workspace-topic-<workspace id>`, when an administrator calls `POST /workspaces/{id}/provision`. Each one is subscribed with `user_services_email` and with the usage-trigger lambda. AWS sends a confirmation email to `user_services_email` for each topic, and the subscription is inactive until someone clicks the link. If you want more people to receive these notifications, subscribe them in the [SNS console](https://console.aws.amazon.com/sns/v3/home?region=us-east-1#/dashboard).

### Workspace accounts
Every workspace account the portal provisions into needs the cross-account role from `misc_templates/cross-account-role.yml`, with the role name from `cross_account_role_name`.

## Troubleshooting

### `brh-workspace-assets-deployment` fails with "CloudFormation did not receive a response from your Custom Resource"
This resource uses CDK's helper Lambda to copy the workspace baseline files into the assets bucket, including a ~43 MB layer zip (`awswrangler-layer-2.4.0-py3.8.zip`). Older versions of the stack left that Lambda at the default 128 MB, and it ran out of memory. To check, open the log group of the `CustomCDKBucketDeployment…` function in CloudWatch, filter for the request ID from the error, and read the final `REPORT` line:
* `Status: error` with `Error Type: Runtime.OutOfMemory` and `Max Memory Used` close to `Memory Size` is the out-of-memory case. The stack now sets `memory_limit=1024` on the `BucketDeployment` for this reason. If you still see it, raise that value.
* `Task timed out` points to something else, such as the sync hanging.
* A Python traceback is a real error, such as `AccessDenied`.

A failed first deploy rolls the stack back. If it is left in `ROLLBACK_COMPLETE` and `cdk deploy` does not clean it up itself, delete the stack in the CloudFormation console before deploying again. The rolled-back attempt also leaves its assets bucket behind (buckets are retained on delete), and you can delete that bucket by hand.

### Login redirects to "The page /login/callback/ could not be found."
The redirect URL has a trailing slash somewhere. It must be `https://<portal-domain>/login/callback` in the Fence client, in `auth_redirect_uri` here, and in the frontend's `NEXT_PUBLIC_OIDC_REDIRECT_URI`. See [Registering the Fence client](../docs/frontend/developer-frontend.md#registering-the-fence-client).

## Developer Documentation
For additional description of backend components, see:
* [BRH Admin Portal Developer Documentation](../docs/README.md)
* [BRH Admin Portal Backend Documentation](../docs/backend/developer-backend.md)
