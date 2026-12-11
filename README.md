# BMH-admin-portal
Shared Codebase for the Biomedical Research Hub Initiative. This repository contains information related to the Workspace Account Management Portal (formerly known as BMH Admin Portal).

# Developer Documentation
An overview of the application and infrastructure (including architecture diagram) can be found:
* [Developer Documentation](./docs/README.md)

# Deployment Instructions

The portal has three deployable pieces:

| Directory | What it is |
|---|---|
| `bmh_admin_portal_backend/` | AWS CDK app (Python): DynamoDB, API Gateway, Lambdas, Step Functions, SNS, and an S3 assets bucket. |
| `workspace_account_manager_ui/` | Next.js static-export frontend, served from S3 behind CloudFront. |
| `bmh_workspace/` | CloudFormation baseline deployed into each workspace account during provisioning. The CDK app packages and uploads it; it is not deployed by hand. |

## Prerequisites

Tooling on the machine doing the deployment:
* Python >= 3.13 and [poetry](https://python-poetry.org/)
* AWS CDK CLI (v2, recent) and AWS CLI, with credentials for the target account and region. The code falls back to `us-east-1`.
* Docker, running. It is expected to be needed because the CDK `PythonFunction` construct bundles the Lambda authorizer in a container.
* `bash` and `zip`. The CDK app runs `bmh_workspace/build.sh` while synthesizing (this includes `cdk ls`), so `cdk` must be run from inside `bmh_admin_portal_backend/`.
* Node.js 24 and npm (see `workspace_account_manager_ui/.nvmrc`).

Things that must exist before you deploy:
* An OIDC auth provider, [Fence](https://github.com/uc-cdis/fence), with a client registered for the portal, and [Arborist](https://github.com/uc-cdis/arborist) for access policies.
* An AWS Secrets Manager secret holding the Fence client secret (details in the [backend README](bmh_admin_portal_backend/README.md)).
* Amazon SES set up to send from your `email_domain` (see [SES notes](docs/backend/developer-backend.md#misc)).
* For the frontend: an S3 bucket for the website files, and an ACM certificate in `us-east-1` that is already validated.

## OCC/DDI account creation lambda: no longer used
Earlier versions of this guide started by deploying the OCC/DDI `AccountCreationLambda` from the [occ-data repo](https://github.com/occ-data/ddi-pay-per-compute/tree/main/account_creation_automation/backend). The Step Functions workflow no longer calls it, so you do **not** need to deploy it. The `account_creation_lambda_arn` config key is unused. Workspace AWS accounts are created outside this system, and an administrator supplies the `account_id` when approving a request (`POST /workspaces/{id}/provision`). Each of those accounts must already contain the cross-account role described below.

## Deployment order

1. **Register a Fence client** for the portal. The full command and notes are in [Registering the Fence client](docs/frontend/developer-frontend.md#registering-the-fence-client). Two settings are easy to get wrong:
   * The redirect URL is `https://<portal-domain>/login/callback` with **no trailing slash**. The exact same value goes in the Fence client, the backend's `auth_redirect_uri` and the frontend's `NEXT_PUBLIC_OIDC_REDIRECT_URI`. You only know it once you have chosen the frontend domain, so plan the domain first.
   * Create the client with `--grant-types authorization_code refresh_token`. Do **not** use `client_credentials` for the portal's client. `fence-create client-modify` cannot change grant types afterwards, so a wrong client has to be deleted and created again.

   Fence prints the client ID and secret once when the client is created, so save both.
2. **Store the client secret in Secrets Manager.** The secret value is JSON with the key `fence_client_secret`. Note its complete ARN, including the random suffix.

   ```bash
   aws secretsmanager create-secret --name <secret-name> \
     --secret-string '{"fence_client_secret":"<CLIENT_SECRET>"}'
   ```
3. **Configure and deploy the backend** following the [backend README](bmh_admin_portal_backend/README.md) (`cdk bootstrap` once, then `cdk deploy`).
4. **Collect two values from the backend deploy** for the frontend:
   * The API Gateway URL, which is stored in SSM parameter `/bmh/workspaces-api/url`.
   * An API key from the default usage plan. The stack creates one whose description is "API Key which can be used for initial testing."
5. **Deploy the CloudFront distribution, then build and upload the UI** following the [frontend deployment guide](workspace_account_manager_ui/README_DEPLOYMENT.md).
6. **Create the Arborist resources** the UI checks, and grant users access (see the [frontend docs](docs/frontend/developer-frontend.md#authorization-arborist)).
7. **Post-deployment steps:**
   * Subscribe to and confirm the SNS email subscription (the backend README explains which topics exist).
   * In every workspace account, deploy [`misc_templates/cross-account-role.yml`](misc_templates/cross-account-role.yml). Its role name (default `BRHAccountAccessRole-Admin`) must equal `cross_account_role_name` in the backend config, and `SourceAccountId` is the account the portal backend runs in.

# Platform notes

## Letting the payment portal VM assume `csoc_adminvm` in another account

The payment portal VM runs as the EC2 instance role `brh_datacommons_role`. To work in another AWS account, it assumes that account's `csoc_adminvm` role. The VM role can only assume roles it has been explicitly allowed to. That allow-list lives in the role's inline policy `brh_datacommons_user_policy`. It is a single `sts:AssumeRole` statement whose `Resource` is a list of `csoc_adminvm` role ARNs. This policy is edited by hand in the IAM console and is not defined anywhere in this repository.

The other permissions on the role are unrelated to this change. It also carries `AmazonSSMManagedInstanceCore`, a KMS read policy for the payment portal key, and a CloudWatch Logs policy.

### Changes required for each new account

1. **In the VM's account, add the new role to the allow-list.** In the IAM console, open Roles, then `brh_datacommons_role`, then Permissions, then the inline policy `brh_datacommons_user_policy`. Add the new account's role ARN to `Resource`:

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": "sts:AssumeRole",
         "Resource": [
           "arn:aws:iam::<EXISTING_ACCOUNT_ID>:role/csoc_adminvm",
           "arn:aws:iam::<TARGET_ACCOUNT_ID>:role/csoc_adminvm"
         ]
       }
     ]
   }
   ```

2. **In the target account, make sure `csoc_adminvm` trusts the VM role.** The role's trust policy has to allow `brh_datacommons_role` from the VM's account to assume it. This repository doesn't verify that side. Compare with the trust policy of an account that already works and copy it.

### Assuming the role from the VM

One-off, using the returned temporary credentials:

```bash
aws sts assume-role \
  --role-arn arn:aws:iam::<TARGET_ACCOUNT_ID>:role/csoc_adminvm \
  --role-session-name paymentportal

# Export the values from the response, then confirm who you are:
export AWS_ACCESS_KEY_ID=<AccessKeyId>
export AWS_SECRET_ACCESS_KEY=<SecretAccessKey>
export AWS_SESSION_TOKEN=<SessionToken>
aws sts get-caller-identity
```

Or as a named profile in `~/.aws/config` on the VM, which fetches and refreshes the credentials for you:

```ini
[profile target-account]
role_arn = arn:aws:iam::<TARGET_ACCOUNT_ID>:role/csoc_adminvm
credential_source = Ec2InstanceMetadata
```

```bash
aws --profile target-account sts get-caller-identity
```

### Not to be confused with `cross_account_role_name`

The portal backend has its own, separate cross-account role: `cross_account_role_name` in the backend config (default `BRHAccountAccessRole-Admin`, created from `misc_templates/cross-account-role.yml`). The provisioning workflow in Step Functions assumes that one. The `csoc_adminvm` setup above is for the payment portal VM and is independent of it.
