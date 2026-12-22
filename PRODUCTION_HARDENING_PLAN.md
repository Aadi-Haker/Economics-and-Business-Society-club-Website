## Production hardening implementation plan

### Audited project baseline

- Frontend: legacy public site at `index.html`, `css/`, and `js/app.js`; React, TypeScript, and Vite application under `frontend/`; staff portal at `admin/`.
- Backend: FastAPI entry point `backend.app.main:app`, feature router `backend/app/feature_api.py`, SQLAlchemy models, and Alembic migrations. Current working-tree event-registration changes include additive migration `0032_event_registration` and remain preserved.
- Infrastructure: PostgreSQL and Redis in Compose; Render web, worker, cache, and database configuration; Vercel and Netlify static frontend deployments proxying to a separately hosted API.
- Existing controls include Argon2 password hashes, server-side hashed sessions and CSRF tokens, database-backed permissions, Redis-backed production rate limits, secure cookie settings, upload restrictions, security headers, audit records, backup/restore scripts, and migration history.
- A pre-change archive of tracked and non-ignored project files was created at `deliverables/pre-hardening-backup-2026-12-22.zip` (214 entries). No Git commit/checkpoint was created; existing working-tree changes are retained.

### Work sequence

1. **Authentication and authorization:** Restore administrator/staff TOTP using the already-preserved MFA tables; keep member sign-in, passwords, sessions, CSRF, and permission checks intact. Add a production-only required, stable encryption key; avoid schema drops; rate-limit and test enrollment, challenge verification, replay rejection, and single-use recovery codes. Require confirmation of existing key custody before using any previous encrypted enrollment data in production.
2. **Runtime and network:** Review trusted-host, HTTPS, cookies, forwarded headers, CORS, error handling, health/readiness, and production startup. Correct configuration only where the provider's proxy boundary is known; do not guess dynamic proxy IP ranges or break HTTPS detection.
3. **Data and operations:** Preserve PostgreSQL migrations/data; review connection pooling, Redis failure behavior, media persistence, backups, restore guards, and worker health. Use local disposable SQLite tests only; external PostgreSQL, Redis, SMTP, S3, and restore drills require real services and credentials.
4. **Frontend and deployment:** Keep React/Vite and existing pages. Validate Vercel/Netlify root/build/output/routing and same-origin API proxy assumptions, and review browser build/type/E2E checks without substituting mocks for real-integration evidence.
5. **Supply chain and CI:** Run current npm and Python audits; resolve only confirmed, compatible issues. Keep unresolved scanner findings explicit and preserve lockfile integrity.
6. **Verification and delivery:** Run focused regressions first, then backend tests, frontend build, JavaScript checks, relevant E2E tests, Compose/config checks, and diff checks. Refresh the readiness/security/testing reports and the production ZIP only after validating their contents; list all unavailable external checks as blockers rather than passed.

### Initial findings and acceptance gates

- The TOTP tables from migration `0025_administrator_mfa` remain in migration history, but current ORM mappings and application flows are absent. Reuse those tables without rewriting applied revisions or deleting data.
- Render currently configures Uvicorn to trust forwarded headers from `*`. Render does not publish a stable ingress proxy IP range; changing this to an invented address would break or falsely secure the deployment. Keep the issue documented until proxy isolation/trust can be verified against the actual hosting account.
- Current local audits report no npm advisories and one unresolved Python finding, `Pillow 13.0.0` / `CVE-2026-137940`; the current project does not invoke the advisory's vulnerable `ImageMath` operation and restricts uploaded gallery images, but the dependency remains subject to rechecking for a fixed release.
- No production credentials, public deployment endpoint, managed database/cache, SMTP provider, object storage, or Docker daemon are available here. Production readiness cannot be certified without those external acceptance tests.
- Do not overwrite or discard the existing uncommitted event-registration work. Do not edit historical migrations or local database files. Do not include local databases, secrets, or nested archives in the release ZIP.