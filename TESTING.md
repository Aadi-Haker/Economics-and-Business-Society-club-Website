# Testing

## Backend tests

Install the pinned dependencies and run from the project root:

```powershell
.\.venv312\Scripts\python.exe -m pytest backend\tests -q
```

The API suite uses an isolated in-memory SQLite database. It covers application/contact persistence and validation, reference IDs and status tracking, User ID/password plus TOTP staff authentication, RFC TOTP vectors and replay rejection, single-use recovery codes, challenge attempt limits, Super Administrator MFA reset/session revocation, malformed Argon2 hashes, session ownership and revocation, CSRF, role restrictions, account creation/password management/auditing, disabled public signup and lower-role password changes, member/event/gallery/announcement/site-content operations, scheduled publication and event categorization, registration capacity and duplicates, file-upload validation, PDF/XLSX reports, real dashboard metrics, sitemap/robots, worker/database readiness, and migration behavior. Regression tests verify email-code endpoints and submission grants remain removed, reject recovery-email login for staff, and preserve the separate member email-verification-link flow.

## Frontend build and browser tests

From `frontend/`:

Before `npm run test:e2e`, start the migrated API on `127.0.0.1:8000` with SQLite in a separate terminal using the local development instructions in `README.md`; Playwright starts Vite but does not start the backend API.

```powershell
npm ci
npm run build
npm run test:e2e
```

`npm run build` runs TypeScript checking and builds the public React site plus the Recharts admin dashboard. Playwright starts Vite automatically and covers public navigation, the 50-entry technology directory, membership/contact submission, code-free event registration, mobile navigation, TOTP enrollment and recovery-code presentation, MFA reset confirmation, admin inbox/account/content workflows, User ID account creation and password changes, the database-backed Super Admin overview, session revocation, retry behavior, and role-scoped workflows. Browser tests stub most API responses; backend tests separately verify TOTP cryptography, challenge handling, database writes, and authorization. Numeric email-code flows remain removed; staff TOTP is separate from those flows.

## Historical local validation

- Python API suite: **136 passed**; one upstream FastAPI/OpenTelemetry deprecation warning remains.
- React TypeScript/production build passed for both public and admin bundles; Playwright: **77 passed**, including both MFA browser flows.
- Alembic upgraded a fresh isolated SQLite database through `0025_administrator_mfa`; existing migration regression tests also passed.
- `pip check`, `node --check admin/admin.js`, and `docker compose --env-file .env.local.example config` passed. Docker image build was attempted but could not connect to the unavailable Docker Desktop Linux engine.

## Not yet verified

Docker image builds and PostgreSQL/Redis/Nginx runtime behavior, live SMTP delivery, HTTPS deployment, dependency security scans, penetration testing, Lighthouse, the k6 smoke scenario, backups/restoration, and production service behavior remain unverified. Do not treat a passing local test suite as production deployment approval.

## Earlier working-tree verification — 2026-12-22 worker update

- Backend at that time: all `169` tests passed, including fresh/expired worker-heartbeat readiness checks and the worker heartbeat TTL test. One upstream OpenTelemetry deprecation warning remains.
- The full backend run also verified the six corrected `complete_login` test call sites; these were test-helper argument mismatches and did not require changing login behavior.
- The worker heartbeat behavior was tested with a fake Redis client; no live Redis server, Render worker, PostgreSQL service, SMTP provider, HTTPS endpoint, or backup restoration was available for integration verification.
- Staff TOTP and recovery codes are not implemented in the current source; do not infer those controls from the retained migration tables or historical test reports.
- That production ZIP contained 201 entries and passed CRC validation at the time; the later website-management update requires a refreshed package.

## Current website-management verification — 2026-12-22

- Backend: all `165` tests passed, including event scheduling/category migration and staff ID-only login regressions. One upstream OpenTelemetry deprecation warning remains.
- Playwright: all `85` E2E tests passed, including the CCRC Super Admin dashboard, database-backed counter display, navigation handoff, retry state, ongoing-event display, and mobile sidebar. API responses were stubbed in browser tests; Vite logged refused proxy requests to `127.0.0.1:8000`, so live API connectivity was not verified.
- TypeScript/public/admin production builds, `node --check admin/admin.js`, `node --check js/app.js`, and targeted `git diff --check` passed.
- Alembic now reaches `0031_event_categories_and_scheduling`; it adds fields only and does not drop existing event rows or historical migration tables.
- Live PostgreSQL/Redis/SMTP, hosted worker, TLS, Docker image build, external restore, and production deployment were not exercised. Staff TOTP remains outside this update.
