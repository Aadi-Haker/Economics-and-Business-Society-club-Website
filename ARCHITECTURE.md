# Architecture

## Request flow

The React/TypeScript single-page application is built by Vite into `frontend/dist`. In local development Vite proxies same-origin `/api`, `/assets`, `/media`, and `/admin` routes to FastAPI. FastAPI serves the standalone repository `index.html` at `/` and the compiled React pages on their named routes when present. In Compose, Nginx serves the compiled React site and proxies API and media requests to the private FastAPI service. Both public frontends read the same allowlisted site settings from the API, with static defaults as an outage fallback.

FastAPI validates request data with Pydantic and persists records with SQLAlchemy. Alembic owns schema changes. SQLite is supported for local development/tests; PostgreSQL is the intended deployment database. Optional SMTP runs after successful storage, and delivery attempts are recorded without exposing secrets. Redis is used for atomic shared rate limits when `REDIS_URL` is configured; local development can use the in-process limiter.

Staff routes require password authentication, server-side sessions, role checks, and CSRF tokens for mutations. Administrator login uses the alphanumeric User ID and password without an email challenge. Historical OTP tables and session columns remain for migration compatibility and are unused by current login. Users can inspect and revoke their own sessions through Sessions & security. Gallery uploads are decoded and re-encoded before storage.

## Main components

- `frontend/src/`: React pages, API helpers, reusable components, styles, and technology directory.
- `frontend/src/admin-analytics.tsx`: Recharts dashboard visualization bundle used by the existing admin interface.
- `backend/app/main.py`: API routes, authentication/authorization, rate limits, health checks, metrics endpoint, and static integration.
- `backend/app/observability.py`: per-process request counters, in-flight gauge, and latency histograms using registered route templates.
- `backend/app/models.py`: SQLAlchemy entities.
- `backend/app/reporting.py`: database-backed PDF/XLSX reports.
- `backend/app/email_service.py`: optional SMTP delivery.
- `backend/migrations/`: Alembic configuration and schema revisions.
- `admin/`: authenticated management UI.
- `infrastructure/nginx/` and `docker-compose.yml`: deployment routing and services.

## Data and authorization

The schema includes users and verified-email timestamps, sessions, roles, permissions, members with directory-privacy status, applications/history, categorized and schedulable events/registrations, gallery/categories, announcements, support tickets, messages, notifications, activity logs, settings, and password reset tokens. Historical numeric-code/MFA tables and session columns remain in migration-managed databases but are not mapped or used by the current application. Authorization reads the seeded role/permission tables and applies backend permission checks.

## Runtime controls and capacity boundaries

PostgreSQL pool defaults are five persistent connections plus five overflow connections per API process; all settings have validated environment overrides. Budget the database connection ceiling as `API replicas × worker processes × (pool size + max overflow) + other clients`, leaving capacity for administration and failover. `/api/v1/health/live` is independent of dependencies, while `/api/v1/health/ready` checks PostgreSQL and the configured Redis rate-limit service. `/metrics` exposes in-memory Prometheus text metrics and is intentionally not proxied by Nginx; scrape the private API network only. Each process maintains its own counters, so a monitoring system must scrape every process or replica.

Nginx keeps upstream connections alive and bounds connect/read/send timeouts, but its Compose upstream still names one API service and does not provide a redundant production load balancer. Redis is currently used for shared rate limiting, not general response caching or background jobs. The current topology has no CDN, worker queue, WebSocket service, autoscaling rules, or monitoring dashboard; see `SCALABILITY.md` for the provisional workload model and acceptance gates.

## Remaining scope

External object storage, attendance workflows, a full user-facing support-ticket center, HTTPS certificate automation, and production infrastructure review remain unfinished. The support-ticket API is implemented. SMTP needs credentials, and Docker/PostgreSQL/Redis production behavior must be verified in a deployment environment. The available controls and local smoke test do not establish support for 100,000–200,000 concurrent users; that requires the staged capacity and failover tests described in `SCALABILITY.md`.
