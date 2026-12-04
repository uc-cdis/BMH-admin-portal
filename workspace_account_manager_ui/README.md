# Workspace Account Management Portal UI

The frontend for the Workspace Account Management Portal (formerly BMH Admin Portal). It is a [Next.js](https://nextjs.org) 16 app (App Router, React 19, Mantine 8, Tailwind 4) that is built as a **static export** into `out/` and served from S3 behind CloudFront.

See [docs/frontend/developer-frontend.md](../docs/frontend/developer-frontend.md) for how login, authorization and the pages work, and [README_DEPLOYMENT.md](README_DEPLOYMENT.md) for deploying it.

## Getting Started

Requirements: Node.js 24 (see `.nvmrc`) and npm. The build downloads Google Fonts, so it needs outbound internet access.

```bash
npm ci
```

Create a `.env` file in this directory. The full list of `NEXT_PUBLIC_*` variables, and which are required, is in [README_DEPLOYMENT.md](README_DEPLOYMENT.md#create-env). There is no `.env.example`, and `.env*` is gitignored. For local development, add `http://localhost:3000/login/callback` as an extra redirect URL on your Fence client (no trailing slash, see [Registering the Fence client](../docs/frontend/developer-frontend.md#registering-the-fence-client)) and set `NEXT_PUBLIC_OIDC_REDIRECT_URI` to match.

```bash
npm run dev     # dev server on http://localhost:3000
npm test        # jest
npm run build   # static export into ./out
```

`npm run s3upload` builds and then syncs `./out` to a bucket that is hardcoded in `package.json`. Edit it before use (see [README_DEPLOYMENT.md](README_DEPLOYMENT.md)).

Jest uses its own copy of `config.json` at `src/lib/auth/__mocks__/config.json`. If you change `config.json`, change the mock too.
