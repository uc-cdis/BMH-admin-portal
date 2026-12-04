# Workspace Account Management Portal (formerly known as BMH Admin Portal) CloudFront Distribution and Next.js Application

## Introduction

This document contains the instructions for deploying the CloudFormation template that creates the Workspace Account Management Portal CloudFront distribution in front of an S3 bucket, and for building and uploading the static files of the Next.js application to that bucket.

## Pre-Requisites

Deploy the backend first (see the [backend README](../bmh_admin_portal_backend/README.md)). You need its API Gateway URL and an API key for the frontend build.

You also need:

* The AWS CLI, with credentials for the account you are deploying into.
* **An S3 bucket for the website files.** The CloudFormation stack does **not** create it. It only attaches a bucket policy to a bucket that already exists, so create the bucket first.
* **An S3 bucket for CloudFormation packaging artifacts** (the script's `DeploymentBucket`).
* **A validated ACM certificate in `us-east-1`** for the portal's domain name. The stack does not create or validate it. Request it in ACM, complete the DNS validation, and keep its ARN for the script.
* A way to create a DNS record for the portal's domain name pointing at the CloudFront distribution, which you do by hand after the stack is created.
* Node.js 24 (see `.nvmrc`) and npm, with outbound internet access during the build (the Geist font is downloaded from Google Fonts).
* A Fence client whose redirect URL is `https://<domain>/login/callback` (**no trailing slash**) and whose grant types are `authorization_code refresh_token`, not `client_credentials` (see [Registering the Fence client](../docs/frontend/developer-frontend.md#registering-the-fence-client)), and the Arborist resources described in the [frontend docs](../docs/frontend/developer-frontend.md#authorization-arborist). Fence and Arborist must allow CORS from the portal's origin.

## Launching the CloudFormation template

Navigate to the following directory:

```sh
cd workspace_account_manager_ui/cloud-formation/cfn-template-cloudfront/
```

In that directory, you will find the **cfn-deploy.sh** script. This script packages and deploys the CloudFormation stack (named `BRHStack`). This is also where you will enter the parameters specific to your AWS account environment. The values committed in the script belong to the original deployment (including an AWS account ID inside the certificate ARN, bucket names and a test domain), so replace every one of them:

```sh
#Deployment bucket
DeploymentBucket="<your-cfn-packaging-bucket>"

#Parameters
AcmCertificate="arn:aws:acm:us-east-1:<ACCOUNT_ID>:certificate/<CERTIFICATE_ID>"
WebsiteBucketName="<your-website-bucket>"
DomainName="portal.example.com"
DefaultTTL="0"
MaxTTL="0"
MinTTL="0"
PriceClass="PriceClass_All"
```

What each value does:

| Variable | Notes |
|---|---|
| `DeploymentBucket` | Where `aws cloudformation package` uploads artifacts. |
| `AcmCertificate` | Required. ARN of the validated `us-east-1` certificate. |
| `WebsiteBucketName` | The existing bucket holding the site. It must be the **same bucket** you upload to with `s3upload` (see below). |
| `DomainName` | The single alias (CNAME) the distribution serves. |
| `DefaultTTL`, `MaxTTL`, `MinTTL` | CloudFront cache TTLs. At 0, caching is effectively off, so uploaded changes are visible without an invalidation. If you raise them, invalidate the distribution after each upload. |
| `PriceClass` | CloudFront price class. |

The script also sets `AlternateDomainName`, `Compress` and `TTL`. They have no effect: `AlternateDomainName` is declared by the template but only used in a commented-out Route 53 section, and `Compress` and `TTL` are not template parameters at all (the deploy command ignores overrides the template doesn't declare). The distribution has compression on regardless.

Once you have filled out the appropriate values, run the shell script:

```sh
sh cfn-deploy.sh
```

Running it rewrites `packaged.yaml`, which is tracked in git, so expect that file to show as modified.

The stack creates only the bucket policy, an origin access identity and the CloudFront distribution. **It does not create the S3 bucket, the ACM certificate or any Route 53 records.** When the deployment is complete, create a DNS record for `DomainName` pointing at the distribution's domain (`*.cloudfront.net`), then use your AWS console to verify that the distribution exists and that the bucket policy was added to the website bucket.

### How routing works
The pages are exported as flat files (`login.html`, `login/callback.html`, `admin.html`, ...). CloudFront has no rewrite rules. Instead, it maps 403 and 404 errors to `/404.html` with a 200 status, and the app's 404 page navigates to the correct route in the browser. This means `404.html` must be in the bucket, and a new page must be added to the route list in `src/lib/utils/routes.ts`. See the [frontend docs](../docs/frontend/developer-frontend.md#deep-links-and-the-404-page).

## Preparing the Next.js app static files for deployment

### Create .env
The application expects certain environment variables to be present during the build step. Add these values to a file named `.env` in the top-level UI directory (`workspace_account_manager_ui/`). There is no example file in the repository, and `.env` is gitignored. All of them are inlined into the built JavaScript, so a change needs a rebuild and a new upload. Treat every value as public: they all end up in the JavaScript served to browsers, including the API key below.

**Required**

* NEXT_PUBLIC_OIDC_AUTH_URI: E.g. https://fence.planx-pla.net/user/oauth2/authorize. The host is also used to build the "Workspaces Link" on the workspaces page (`https://<host>/workspace`).
* NEXT_PUBLIC_AUTH_SERVICE: The `idp` ID of the login provider in Fence, e.g. google. It must be one of the login options your Fence has enabled, and `https://<fence-host>/user/login` lists them in recent Fence versions. Use the value exactly as listed.
* NEXT_PUBLIC_OIDC_CLIENT_ID: Fence client ID
* NEXT_PUBLIC_OIDC_REDIRECT_URI: https://www.brh_domain.com/login/callback. **No trailing slash.** It must match the Fence client's redirect URL and the backend `auth_redirect_uri` exactly.
* NEXT_PUBLIC_API_GW_ENDPOINT: API Gateway Endpoint deployed in backend, **without a trailing slash** (e.g. https://b6ojr32w.execute-api.us-east-1.amazonaws.com/api)
* NEXT_PUBLIC_API_KEY: An API key from the backend's usage plan (see the backend README, "Post Deployment")
* NEXT_PUBLIC_ARBORIST_URI: https://fence.planx-pla.net/authz/mapping

**Needed for one feature**

* NEXT_PUBLIC_ROOT_EMAIL_DOMAIN: Prefills the point-of-contact email in the STRIDES forms as `accounts@<value>`. If unset, the field is prefilled with `accounts@undefined`.
* NEXT_PUBLIC_OCC_HELPER_URL: The OCC endpoint used by the Direct Pay form. It is provided outside this repository. If unset, the Direct Pay form breaks, so also disable it with `NEXT_PUBLIC_DISABLED_FORMS`.

**Optional**

* NEXT_PUBLIC_DISPLAY_NAME: E.g. "BMH TEST Portal". Defaults to "Workspace Admin Portal" on most pages.
* NEXT_PUBLIC_DISPLAY_NAME_ABBREVIATION: E.g. "BMH". Defaults to empty. It is inserted into text without a space after it, so include a trailing space in the value if you set it, for example `"BMH "`.
* NEXT_PUBLIC_DISABLED_FORMS: A JSON array of form names to hide. Valid names are `stridesGrant`, `stridesCredits` and `directPay` (e.g. `["stridesCredits", "directPay"]`). Unknown names are ignored, and invalid JSON shows every form.

### Build and deploy static files

Navigate to the following directory:

```sh
cd workspace_account_manager_ui
```

Open the **package.json** file in a text editor. Under the **scripts** section of the file, you will need to update the **s3upload** script, which has a bucket name hardcoded in it from the original deployment. Replace it with the name of the s3 bucket that holds your website files, which is the `WebsiteBucketName` you used above. In the example below, the name of the s3 bucket is **bmh-admin-portal-bucket**.

```sh
  "scripts": {
    "dev": "next dev",
    "build": "next build",
    "start": "next start",
    "lint": "eslint",
    "test": "jest",
    "s3upload": "npm run build && aws s3 sync ./out s3://bmh-admin-portal-bucket --sse AES256 --delete"
  }
```

Once the edit is complete you will need to install the npm packages needed by the app. Use `npm ci` so the versions in `package-lock.json` are installed exactly:

```sh
npm ci
```

Once the packages are installed, you can run the **s3upload** script. It builds the app (so you don't need to run `npm run build` first) and syncs the resulting `out/` directory to the bucket. Note that `--delete` removes anything else in the bucket.

```sh
npm run s3upload
```

Before trusting a new build, check that `out/` contains `index.html`, `404.html`, `login.html`, `login/callback.html`, `admin.html` and `request-workspace.html`. A past minor Next.js upgrade silently stopped producing some of these files (see commit `0446770`), which breaks deep links and the Fence callback.

Once the script completes execution, open your web browser and navigate to your `DomainName` (the value you used for the stack) to verify that the site deployed correctly.

## Troubleshooting

### After logging in: "The page /login/callback/ could not be found."
The redirect URL has a trailing slash. Fence sends the browser back to exactly the redirect URL it was given, and the exported site only has `login/callback.html` and a route list that matches `/login/callback`. Use `https://<domain>/login/callback` with no trailing slash in all three places: the Fence client (`fence-create client-modify --client <NAME> --urls https://<domain>/login/callback`), the backend's `auth_redirect_uri` (then `cdk deploy`), and `NEXT_PUBLIC_OIDC_REDIRECT_URI` here (then rebuild and re-upload). See [Registering the Fence client](../docs/frontend/developer-frontend.md#registering-the-fence-client).

### Fence rejects the login, or sends you to the wrong provider
Check `NEXT_PUBLIC_AUTH_SERVICE`. It must be an `idp` ID that your Fence offers (see the env var list above), and the client must have been created with the `authorization_code` and `refresh_token` grant types.
