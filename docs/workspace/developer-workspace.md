# BRH Workspace Infrastructure

## Overview
The infrastructure deployed to each individual workspace performs the following 2 tasks:
1. Calculate total usage (using AWS Cost and Usage Reports)
2. Update total usage via the BRH Admin Portal REST API

## AWS Cost and Usage Reports
* To calculate total usage for an individual account, we are making use of AWS Cost and Usage Reports ([documentation](https://docs.aws.amazon.com/cur/latest/userguide/what-is-cur.html)).
* This AWS service creates a monthly report definition (with the `OVERWRITE_REPORT` setting) and writes the reports to S3. Each time a report object is written, a lambda function is triggered (on any `*.parquet` write), which parses the data and updates the new information via the BRH Admin Portal REST API. AWS refreshes the report a few times a day, so the trigger fires repeatedly.
* The reports are written in Parquet format and parsed using AWS Data Wrangler library (packaged in this Github repository).
* Each workspace is assigned an API Key when it is provisioned (which is what's used to authenticate an individual account for the BMH Admin Portal REST API).

## Deployment
There is nothing to deploy by hand. The backend CDK application takes care of it:
1. While the CDK app is being built (`cdk ls`, `cdk synth` and `cdk deploy` all trigger it), it runs `bmh_workspace/build.sh`, which:
   1. Creates a zip file for the custom CloudFormation resource (CUR) Lambda Function.
   2. Creates a zip file for the lambda function which parses the Cost and Usage Reports in Parquet formats.
   3. Copies these archives (as well as the CloudFormation template and AWS Data Wrangler lambda layer) into the build directory.
2. During `cdk deploy`, the build directory is uploaded to the stack's S3 assets bucket under `artifacts/`.
3. When an administrator provisions a workspace, the Step Functions workflow deploys `bmh_workspace/templates/BMHAccountBaseline.yml` into the workspace account (as stack `brh-infrastructure-cur`) from those artifacts, through the cross account role named by `cross_account_role_name`. The workflow also adds a statement for that account to the assets bucket's policy.

Because of the `build.sh` step, `cdk` must be run from the `bmh_admin_portal_backend/` directory, on a machine with `bash` and `zip`.

### Baseline template parameters
The workflow supplies these parameters to `BMHAccountBaseline.yml`:

| Parameter | Meaning |
|---|---|
| `ArtifactBucket` | Assets bucket holding the deployment artifacts. |
| `ArtifactPrefix` | Prefix in that bucket (`artifacts`). |
| `BRHWorkspaceId` | Internal workspace ID. |
| `BRHPortalAPIURI` | Base URI of the portal REST API. |
| `APIKey` | The workspace account's own API key. |

The template also writes three SSM parameters into the workspace account: `/brh/portal_uri-<stack>`, `/brh/portal_api_key-<stack>` and `/brh/workspace_id-<stack>`.

### Runtime note
The baseline's Lambda functions use the `python3.8` runtime, together with an `awswrangler` 2.4.0 layer built for Python 3.8. Python 3.8 is long past end of life on AWS Lambda, and this has not been re-tested recently. If the baseline stack fails to create in a new account, check this first.
