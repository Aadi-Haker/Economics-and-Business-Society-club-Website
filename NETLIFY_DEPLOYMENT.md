# Netlify frontend deployment

This configuration publishes the standalone root `index.html` website, including its local `css/`, `js/`, and public `assets/`. It does not deploy FastAPI, PostgreSQL, Redis, the persistent media disk, or the background worker; those remain on Render or other compatible services.

## Deploy

1. Push the repository to a Git provider connected to Netlify and create a site from that repository.
2. Keep the repository root as the base directory, build command `node scripts/build-static-site.mjs`, and publish directory `frontend/dist/site` from `netlify.toml`. The script copies only the public page and its runtime assets; it does not install Node packages or publish databases, source, or local configuration files.
3. Before deploying, open the Render dashboard and verify the backend's actual public hostname. `netlify.toml` currently uses the Blueprint-derived expected origin `https://ccrc-ebs.onrender.com`; replace that origin in every proxy rule if the actual service URL differs. The expected hostname is not proof of a live Render service.
4. Deploy a preview and confirm the Netlify-provided `https://<site>.netlify.app` URL. Set the Render web service's `PUBLIC_BASE_URL` to that exact frontend URL and `ALLOWED_HOSTS` to the verified backend hostname plus the frontend hostname if it is forwarded to the backend. Keep secure cookies enabled and use exact hostnames only.
5. Provision PostgreSQL roles, Redis, SMTP, worker, persistent media, and provider backups as described by `RENDER_DEPLOYMENT.md` before production use.

The website retains relative API calls. Netlify's status-200 proxy rewrites keep requests under the Netlify origin and forward API, media, admin, short-link, robots, and sitemap routes to the backend. CSS, JavaScript, and public images are served from the static bundle, not proxied. The same-origin API rewrites avoid cross-origin browser credentials/CORS and retain cookie and CSRF behavior. Do not put database, SMTP, JWT, or storage credentials in Netlify frontend environment variables.

Netlify falls back to the root `index.html` for the website's section URLs; the page selects its matching section on load. The site uses platform-managed HTTPS and security headers for static responses. Netlify's proxy rules do not rewrite response headers, so authenticated/API cache behavior depends on FastAPI response headers; verify sensitive responses remain `Cache-Control: no-store`. External proxy behavior for WebSocket upgrades is not established by this configuration; verify chat WebSockets after deployment and use the backend's secure `wss://` URL directly if the Netlify proxy does not support upgrades. Do not treat static deployment success as backend or worker verification.

## Verification and rollback

Run the same endpoint, route-refresh, cookie, media, email, and WebSocket checks in `VERCEL_DEPLOYMENT.md`, using the actual Netlify URL and backend URL. The reusable script is:

```powershell
.\scripts\verify-hosted-deployment.ps1 -FrontendUrl 'https://<site>.netlify.app' -BackendUrl 'https://<service>.onrender.com'
```

If the proxy, login, or API checks fail, restore the previous Netlify deploy and keep the existing Render same-origin site available. No live Netlify deployment, account authorization, external proxy, or certificate has been verified here.

Platform reference: [Netlify proxy rewrites](https://docs.netlify.com/manage/routing/redirects/rewrites-proxies/).