# Workspace Account Management Portal Frontend Infrastructure

## Overview
The Workspace Account Management Portal (formerly known as the BMH Admin Portal) FrontEnd component is a [Next.js](https://nextjs.org) 16 application (App Router, React 19, Mantine 8, Tailwind 4, TanStack Table). It is built as a static export (`output: 'export'`, written to `out/`), then deployed using S3 hosting with a CloudFront distribution for a CDN. For instructions on deploying the frontend, see [Frontend Deployment Instructions](../../workspace_account_manager_ui/README_DEPLOYMENT.md)

Every `NEXT_PUBLIC_*` environment variable is inlined into the JavaScript at build time, including the API key, so a configuration change needs a rebuild and a re-upload.

## Authentication (Fence)
Authentication is performed by using [Fence](https://github.com/uc-cdis/fence). The site was tested using Google and RAS logins (the identity provider is chosen with `NEXT_PUBLIC_AUTH_SERVICE` in `workspace_account_manager_ui/.env`).

The login flow:
1. The user is redirected to Fence (`NEXT_PUBLIC_OIDC_AUTH_URI`) with `response_type=code`, `scope=openid user` and the chosen `idp`. A `state` and `nonce` are kept in local storage.
2. Fence redirects back to `/login/callback`. The page checks the `state` and calls the backend's `GET /auth/get-tokens?code=...` (with the API key header) to exchange the code.
3. The `nonce` in the returned ID token is checked, and the `id_token`, `access_token` and `refresh_token` are stored in local storage. The token calls go through `src/lib/auth/oidc.ts`, which `src/hooks/use-auth.ts` wraps.
4. If an API call returns 401, or the Arborist call fails, the UI calls `PUT /auth/refresh-tokens` once. If that fails the user is logged out.

The Fence client's redirect URI must be `https://<portal-domain>/login/callback`, and the same value goes in the backend's `auth_redirect_uri`. For local development also register `http://localhost:3000/login/callback`.

## Authorization (Arborist)
Authorization is performed by using [Arborist](https://github.com/uc-cdis/arborist). The resources the UI looks for are listed in `workspace_account_manager_ui/config.json`:

1. /workspace_stride_credits (service: workspace_stride_credits)
2. /workspace_stride_grants (service: workspace_stride_grants)
3. /workspace_stride_admin (service: workspace_stride_admin)

The UI reads the user's grants from `NEXT_PUBLIC_ARBORIST_URI` (usually `https://<fence>/authz/mapping`) with the user's token. A grant counts only when its method is `access` and its service matches. The Fence/Arborist side must allow CORS from the portal's origin, because the browser makes this call directly.

What each resource controls:
* **Logging in** needs only a valid Fence login. No Arborist grant is required to reach the site.
* **`/workspace_stride_admin`** is required for the `/admin` page and the "Administrate Workspace Accounts" button on the workspaces page.
* **`/workspace_stride_credits`** controls the STRIDES Credits form: users without it do not see that form or tab.
* **`/workspace_stride_grants`** is defined, and a check for it exists in the code (`authorizeGrants()`), but nothing calls it. The STRIDES Grant form is shown to every logged-in user.

These checks only hide parts of the UI. Nothing in this repository enforces them on the backend, and the API authorizer only validates the JWT (see the [backend docs](../backend/developer-backend.md#authorizer-jwt)).

`config.json` also contains an `authentication` key. Nothing reads it, and the identity provider comes from `NEXT_PUBLIC_AUTH_SERVICE`. Jest uses a separate copy at `src/lib/auth/__mocks__/config.json`, which has to be kept in sync by hand.

## Pages
| Route | What it does |
|---|---|
| `/` | Two tables of the user's workspaces: STRIDES (Credits and Grant) and OCC Direct Pay. |
| `/request-workspace` | Forms for requesting a new workspace (see below). |
| `/admin` | For administrators only. Lists every workspace and approves a request by entering the AWS account ID to provision into. |
| `/login` | "Sign in with SSO" button. |
| `/login/callback` | Completes the code exchange (see Authentication). |

### Workspaces page
The workspace page shows a list of requested workspaces and their statuses (Pending, Provisioning, Active, etc.). For the STRIDES table it also allows the user to set the soft and hard limits for the usage of the account. The Direct Pay table is read-only.

### Request Workspace Page
This page implements forms which are used to request a new workspace: **STRIDES Grant** (shown as "STRIDES Grant/Award Funded"), **STRIDES Credits** and **Direct Pay** (shown as "OCC Direct Pay"). The STRIDES forms are sent to the emails configured in the backend (`strides_credits_request_email` and `strides_grant_request_email` in the backend's `bmh_admin_portal_config.py` file). The Direct Pay form talks to an OCC endpoint set by `NEXT_PUBLIC_OCC_HELPER_URL`, which is provided outside this repository.

Individual forms can be hidden with `NEXT_PUBLIC_DISABLED_FORMS`, a JSON array of any of `stridesGrant`, `stridesCredits` and `directPay`.

### Deep links and the 404 page
Because the site is a static export, a request for `/login/callback` or `/admin` is served from S3 objects like `login/callback.html`. The CloudFront distribution maps 403 and 404 responses to `/404.html`, and the 404 page (`src/app/not-found.tsx`) then sends the browser on to the requested route if it is on the allow-list in `src/lib/utils/routes.ts`. If you add a page, add it to that list, or visiting it directly will show "Page Not Found" and post-login redirects to it will be refused.

## Running Front End Unit Tests
```bash
cd workspace_account_manager_ui
npm ci
npm run build --if-present
npm test .
```
