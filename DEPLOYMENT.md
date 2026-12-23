# Deployment

## Split frontend/backend deployment

Deploy the Vite app to Vercel and FastAPI to Render, Railway, or Docker. For Vercel, set **Framework Preset** to Vite, **Root Directory** to `frontend`, **Node.js Version** to `24.x`, and enable **Include source files outside of the Root Directory** (the frontend imports shared assets from the repository root). Set **Install Command** to `npm ci`, **Build Command** to `npm run build`, and **Output Directory** to `dist`. The `frontend/vercel.json` SPA fallback serves refreshed client-side routes, including `/admin/*`; that route forwards to the configured API host. Use the single npm lockfile in `frontend/`; do not add another package manager lockfile. Running `npm ci` from the repository root fails because no root-level package manifest or lockfile exists; the Vercel root must be `frontend`.

Set Vercel's `VITE_API_URL` to the backend origin, for example `https://api.example.com` (origin only, without `/api` or a trailing slash). It is embedded at build time. On the backend set `CORS_ORIGINS` to the exact Vercel/custom frontend origin(s), `ALLOWED_HOSTS` to the API host, `PUBLIC_BASE_URL` to its HTTPS URL, and `COOKIE_SECURE=true`. Use `COOKIE_SAMESITE=none` for a cross-site frontend/API pair and `strict` for same-site deployments; `none` requires secure cookies. Custom frontend and API hostnames under the same registrable domain are recommended for reliable browser cookie behavior.

For Render, use the existing `render.yaml` Blueprint or Docker image (`backend/Dockerfile`, repository root as Docker context); configure the secrets marked `sync: false`, PostgreSQL runtime and migration-role URLs, Redis, SMTP, and `CORS_ORIGINS`. For Railway, deploy the same backend Dockerfile with repository root as build context and provide the same backend environment variables plus persistent media storage or S3-compatible storage. For self-hosting, use the included `docker-compose.yml` with a production env file, persistent PostgreSQL/media volumes, Redis, and a trusted TLS-terminating reverse proxy. Copy `frontend/.env.example` and `backend/.env.example` for local/service-specific settings; never commit populated env files.

Before release, run migrations, create the initial administrator interactively, and verify registration, event forms, login, refresh/logout, and all four dashboard roles in staging. Do not rely on ephemeral local disk for production media.

## Compose topology

Compose defines PostgreSQL, Redis, FastAPI, and Nginx. PostgreSQL and media use named persistent volumes. The API waits for healthy dependencies, applies Alembic migrations with the dedicated migration URL, then serves requests with the restricted runtime database role; it is not published directly. Nginx serves the Vite build and proxies API/media requests. The published HTTP port binds to loopback by default. The included Nginx configuration is HTTP-only and is not a public TLS endpoint.

The API container uses bounded per-process PostgreSQL pools (`DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=5` by default), a five-second connect timeout, and graceful Uvicorn shutdown. Budget the maximum database connections as `replicas × worker processes × (pool size + overflow) + other database clients`; the single Compose API process defaults to at most ten checked-out connections. `/api/v1/health/live` is a liveness probe; `/api/v1/health/ready` checks PostgreSQL and configured Redis. `/metrics` exposes per-process Prometheus text metrics and is intentionally not exposed through Nginx; scrape it only on a private network and protect any direct API access.

The `api_backend` Nginx upstream currently contains only the Compose `api` service. Keepalive and proxy timeouts improve connection reuse and bound waits, but this is not multi-instance load balancing or failover. Compose also has single PostgreSQL/Redis instances and no configured autoscaler, CDN, queue, Prometheus/Grafana, or automatic backup service. See `SCALABILITY.md` for the provisional load model and outstanding production requirements.

## Large gallery media transfers

Gallery uploads stream raw request bodies to a temporary file; the dashboard sends multiple selected files sequentially and reports each file's progress. Application limits are 20 MiB per image and 250 MiB per video, with image dimensions separately capped. There is no hourly upload-rate cap or per-gallery/per-event item-count cap. Public galleries paginate indefinitely, and `/media/{filename}` supports HTTP byte ranges for video playback. Upload retries restart the file; resumable/multipart uploads to object storage are not implemented.

The included Nginx config limits ordinary API bodies to 1 MiB, homepage images to 20 MiB, and gallery media routes to 256 MiB; the application enforces the lower image/video limits and a shared aggregate upload ceiling of 10 GiB by default. Set `MEDIA_MAX_STORAGE_BYTES` to a positive byte count appropriate for the deployment. The API serializes quota checks across processes sharing the media directory and counts stored files and in-progress uploads. This protects application upload paths but is not a filesystem-enforced volume quota; monitor volume use and configure a hard quota/alerting and backup rotation before production use. Nginx uses 120-second request/response idle timeouts, disables request buffering for API uploads, and disables response buffering for `/media/`. For any upstream Nginx/Ingress/TLS proxy/CDN/API gateway, configure compatible body limits and timeouts; a CDN or serverless host may impose a non-overridable hard cap, in which case upload directly to object storage using signed multipart/resumable transfers. Available disk, backups, network bandwidth, and service/database availability remain finite constraints.

## Local Compose

Copy `.env.local.example` to `.env.local`, replace example secrets, and run commands with `docker compose --env-file .env.local ...`. Keep development mode and loopback binding. The local API can use in-process rate limits; Redis is available in Compose.

Compose uses separate `ccrc_app` (runtime DML only) and `ccrc_migrator` (schema owner) roles. The initialization script creates these roles automatically for a new PostgreSQL volume. Generate three distinct random passwords for `POSTGRES_PASSWORD`, `APP_DB_PASSWORD`, and `MIGRATION_DB_PASSWORD`; the role passwords should be URL-safe hex strings. Existing volumes are not recreated or modified automatically. Back up the database first, then provision the roles without deleting the volume:

```powershell
docker compose --env-file .env.local up -d database
docker compose --env-file .env.local exec -T database sh /docker-entrypoint-initdb.d/10-application-roles.sh
docker compose --env-file .env.local up --build -d
```

The role script changes schema/table/sequence ownership and grants runtime DML privileges; it does not drop tables or rows. For managed PostgreSQL (including Render), provision the same separate roles using the database provider's administrative connection, set `DATABASE_URL` to the restricted `ccrc_app` URL and `MIGRATION_DATABASE_URL` to the schema-owner URL, and set the worker's `DATABASE_URL` to the restricted role. The Render Blueprint injects the provider connection only as `MIGRATION_DATABASE_URL`; its `DATABASE_URL` entries require manual restricted-role URLs.

## Production preparation

### Domain-free and IP-based access

A purchased domain or DNS record is not required for local development or private-LAN use: use the documented HTTP loopback setup or the local Compose URL. The application also accepts a configured IP address in `ALLOWED_HOSTS` and in the HTTPS `PUBLIC_BASE_URL`, so a domainless public-IP deployment can work when the host/provider supplies a trusted TLS certificate valid for that IP and a trusted proxy terminates TLS. IP-certificate issuance and renewal support varies by provider. A self-signed certificate is not publicly trusted; do not describe it as trusted HTTPS. Domain-based DNS and automatic certificate renewal are optional future deployment settings.

1. Copy `.env.example` to an ignored production env file. Set a unique `SECRET_KEY` (32+ characters), distinct database owner/runtime/migration credentials, the actual public IP or hostname in `ALLOWED_HOSTS`, HTTPS `PUBLIC_BASE_URL`, exact HTTPS frontend origins in `CORS_ORIGINS`, secure cookies, SMTP host/sender/credentials, and Redis configuration. Startup rejects placeholders and invalid SMTP ports. Production container startup requires a separate `MIGRATION_DATABASE_URL`.
2. Keep the Docker bridge subnet and `NGINX_PROXY_IP` non-overlapping with host/VPN networks and consistent with each other. Uvicorn trusts forwarded headers only from that fixed Nginx container IP; do not change it to `*`.
3. Configure certificate-backed TLS termination at a trusted load balancer. It must overwrite `X-Forwarded-Proto` with the actual client-facing scheme; the included Nginx proxy passes this header to FastAPI. Restrict access to Nginx to that trusted load balancer, and configure Nginx real-IP trust for its exact source addresses before relying on client-IP rate limits. Keep the API private behind the configured proxy.
4. Monitor SMTP delivery and test registration, contact, password reset, and invitation flows.
5. Set `MEDIA_MAX_STORAGE_BYTES` below the available media-volume budget; configure an independent filesystem quota, disk alerts, and tested backup/restore procedures for PostgreSQL and media. Define privacy and retention policy and incident response.
6. Require the `Container image security` CI workflow to pass; it scans all four Compose images for fixable high/critical OS and library vulnerabilities on code changes and weekly.
7. Build and exercise the deployment in staging; run migrations and all available tests before release.

For a low-volume local check only, start the Compose stack and run `k6 run -e BASE_URL=http://127.0.0.1:8080 load-tests/k6-local-smoke.js`. The script rejects non-loopback hosts and is fixed at five VUs for 30 seconds; it does not estimate capacity. Use a separately reviewed, controlled staging plan for any higher-volume test.

Production commands:

```powershell
docker compose --env-file .env.production config
docker compose --env-file .env.production up --build -d
docker compose --env-file .env.production ps
```

Create the initial administrator interactively with `python -m backend.app.create_admin` inside the API environment. Never place its password in source or scripts.

## Verification limits

Docker is unavailable in the current development environment, so Compose image builds and service startup have not been verified here. HTTPS termination, live PostgreSQL/Redis behavior, SMTP delivery, external object storage, deployment automation, load testing, and penetration testing require deployment credentials/infrastructure and remain to be completed.
