# Workspace Account Management Portal Frontend Infrastructure

## Overview
The Workspace Account Management Portal (formerly known as the BMH Admin Portal) FrontEnd component is a [Next.js](https://nextjs.org) 16 application (App Router, React 19, Mantine 8, Tailwind 4, TanStack Table). It is built as a static export (`output: 'export'`, written to `out/`), then deployed using S3 hosting with a CloudFront distribution for a CDN. For instructions on deploying the frontend, see [Frontend Deployment Instructions](../../workspace_account_manager_ui/README_DEPLOYMENT.md)

Every `NEXT_PUBLIC_*` environment variable is inlined into the JavaScript at build time, including the API key, so a configuration change needs a rebuild and a re-upload.

## Authentication (Fence)
Authentication is performed by using [Fence](https://github.com/uc-cdis/fence). The site was tested using Google and RAS logins. The identity provider is chosen with `NEXT_PUBLIC_AUTH_SERVICE` in `workspace_account_manager_ui/.env`, and the UI passes it to Fence as the `idp` query parameter. It must be the ID of a login option your Fence has enabled. In recent Fence versions `https://<fence-host>/user/login` lists the options with an `idp` field, and they come from `LOGIN_OPTIONS` in the Fence config. Use the value exactly as listed, for example `google`.

The login flow:
1. The user is redirected to Fence (`NEXT_PUBLIC_OIDC_AUTH_URI`) with `response_type=code`, `scope=openid user` and the chosen `idp`. A `state` and `nonce` are kept in local storage.
2. Fence redirects back to `/login/callback`. The page checks the `state` and calls the backend's `GET /auth/get-tokens?code=...` (with the API key header) to exchange the code.
3. The `nonce` in the returned ID token is checked, and the `id_token`, `access_token` and `refresh_token` are stored in local storage. The token calls go through `src/lib/auth/oidc.ts`, which `src/hooks/use-auth.ts` wraps.
4. If an API call returns 401, or the Arborist call fails, the UI calls `PUT /auth/refresh-tokens` once. If that fails the user is logged out.

### Registering the Fence client
Create the portal's client with `fence-create`, run from a shell in your Fence pod or container. Run `fence-create client-create --help` to confirm the options on your Fence version.

```bash
fence-create client-create --client <NAME> \
  --urls https://<portal-domain>/login/callback \
  --username <owner-username> \
  --grant-types authorization_code refresh_token \
  --allowed-scopes openid user
```

Fence prints the client ID and client secret **once**. Save them: the ID goes into the backend config (`auth_client_id`) and the frontend `.env` (`NEXT_PUBLIC_OIDC_CLIENT_ID`), and the secret goes into the Secrets Manager secret the backend reads.

Settings that are easy to get wrong:
* **The redirect URL must not have a trailing slash.** Use `https://<portal-domain>/login/callback`, never `.../login/callback/`. The exact same value must be used in three places: the Fence client's URL, the backend's `auth_redirect_uri`, and the frontend's `NEXT_PUBLIC_OIDC_REDIRECT_URI`. The backend repeats it when it exchanges the login code with Fence, so they have to match. With a trailing slash, Fence sends the browser back to `/login/callback/?code=...`. That path does not exist in the static export, and the app's route list only matches `/login/callback`, so after logging in you get **"The page /login/callback/ could not be found."**
* **The grant types must be `authorization_code` and `refresh_token`.** This is also the `client-create` default. The portal uses the authorization code flow, and the backend refreshes tokens with the refresh token. Do **not** create the portal's client with `client_credentials`. `client-modify` cannot change grant types, so if they are wrong, delete the client (`fence-create client-delete --client <NAME>`) and create it again, then update the new client ID and secret everywhere listed above.
* **`--username` and `--urls` are required** for the `authorization_code` grant. The username is the Fence user that owns the client.
* **Scopes:** the UI requests `openid user`, and the client's allowed scopes must include both. If you leave out `--allowed-scopes`, Fence's default allowed scopes are used.
* Add `--auto-approve` if you want to skip the consent screen.
* `--urls` accepts several URLs. For local development, also include `http://localhost:3000/login/callback` (again with no trailing slash).

To change the redirect URL of an existing client, run `fence-create client-modify --client <NAME> --urls https://<portal-domain>/login/callback`. That replaces the list, and `--append` adds to it instead.

Applications that call the API with client_credentials tokens need their **own** client, created with `--grant-types client_credentials --expires-in <days>`. Fence warns if a `client_credentials` client has no expiry or one longer than 12 months. Add that client's ID to `allowed_client_id_audience` in the backend config.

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
