# Vercel frontend deployment

This configuration publishes the standalone root `index.html` website, including its local `css/`, `js/`, and public `assets/`. The FastAPI application, PostgreSQL, Redis, persistent media, and polling worker remain on compatible backend infrastructure (the repository currently prepares Render). Vercel provides managed HTTPS for its assigned `vercel.app` URL.

## Before the first deploy

1. Push the repository to a Git provider connected to Vercel.
2. In Render, open the deployed `ccrc-ebs` service and copy its actual public hostname. The current `vercel.json` uses the Blueprint-derived expected hostname `ccrc-ebs.onrender.com`; this is not evidence that the service exists or that the hostname is available. If Render assigned another hostname, replace every `https://ccrc-ebs.onrender.com` destination in `vercel.json` with the exact verified origin before deploying.
3. Create a Vercel project with the repository root as its Root Directory. Keep the included build command (`node scripts/build-static-site.mjs`) and output directory (`frontend/dist/site`); no package installation is required. Do not set `frontend` as the root directory because the build script and root-level rewrites must remain available.
4. Deploy a preview first. Confirm the Vercel URL, then set the Render web service's `PUBLIC_BASE_URL` to that exact `https://<project>.vercel.app` URL. Set `ALLOWED_HOSTS` to the actual Render service hostname and the exact Vercel hostname if the provider proxy forwards the browser host. Keep `COOKIE_SECURE=true`; no wildcard hosts are allowed.
5. Redeploy the backend and Vercel frontend. Configure SMTP, managed PostgreSQL runtime/migration roles, Redis, the worker, persistent media, and provider backups as described in `RENDER_DEPLOYMENT.md` before accepting real traffic.

The static website continues to call relative `/api/...` URLs. Vercel external rewrites proxy API, media, admin, short-link, robots, and sitemap paths to the backend under the browser-visible Vercel origin; CSS, JavaScript, and public images are served from the static bundle. This avoids exposing API secrets in the bundle and preserves same-origin cookie and CSRF checks; do not replace these rewrites with browser-side cross-origin API calls unless CORS, cookies, and CSRF are separately reviewed.

The API rewrite has Vercel's `x-vercel-enable-rewrite-caching: 0` setting to prevent the CDN from caching upstream API responses, plus a `Cache-Control: no-store` response header. Keep both; Vercel's external rewrite caching behavior is enabled by default for newer projects.

## Backend/runtime decision

Vercel's current Python runtime supports FastAPI, and its Functions can support WebSockets subject to function-duration limits. This repository does **not** configure the FastAPI app as a Vercel Function: the existing chat broadcast/presence registry is process-local, the worker is an endless database-polling process, and the default media backend uses persistent filesystem storage. A serverless deployment would therefore change existing behavior or lose media/jobs unless shared pub/sub, a durable external worker, and S3-compatible media storage were first provisioned and tested. Keep the existing backend/worker on Render or another suitable host for this release; do not deploy the Compose worker as a request handler.

## Verify and roll back

Use the deployment verification script after setting the actual URLs:

```powershell
.\scripts\verify-hosted-deployment.ps1 -FrontendUrl 'https://<project>.vercel.app' -BackendUrl 'https://<service>.onrender.com'
```

Verify direct refresh of `/events`, `/join`, and `/technology`, `/admin/`, local image and backend media loads, password login, logout cookies, member email-link delivery, API readiness through both the Vercel proxy and direct backend URL, and the WebSocket chat route. Vercel proxy behavior for upgrades and provider headers must be confirmed in the live account; this repository has not run that test. If proxy/auth checks fail, roll back the Vercel deployment and keep the verified single-origin Render site active.

No live Vercel deployment, project authorization, API proxy, public URL, or TLS endpoint has been verified from this repository environment.

Platform references: [Vercel FastAPI runtime](https://vercel.com/docs/frameworks/backend/fastapi), [Vercel WebSockets and function-duration behavior](https://vercel.com/docs/functions/websockets), and [external rewrite caching](https://vercel.com/docs/routing/rewrites#caching-rewrites-to-external-origins).