# Testing

## Backend tests

Install the pinned dependencies and run from the project root:

```powershell
.\.venv312\Scripts\python.exe -m pytest backend\tests -q
```

The API suite uses an isolated in-memory SQLite database. It covers application/contact persistence and validation, reference IDs and status tracking, User ID authentication, malformed Argon2 hashes, session ownership and revocation, CSRF, role restrictions, Super Administrator account creation/password management/auditing, disabled public signup and lower-role password changes, member/event/gallery/announcement/site-content operations, event registration capacity and duplicates, file-upload validation, PDF/XLSX reports, dashboard metrics, sitemap/robots, and database readiness. Fresh and legacy Alembic tests check schema upgrades and seeded RBAC records.

## Frontend build and browser tests

From `frontend/`:

```powershell
npm ci
npm run build
npm run test:e2e
```

`npm run build` runs TypeScript checking and builds the public React site plus the Recharts admin dashboard widget. Playwright starts Vite automatically and covers public navigation, the 50-entry technology directory, membership and contact confirmation, event registration confirmation, mobile navigation, admin inbox/account/content workflows, User ID account creation and password changes, dashboard metrics, session revocation, and role-scoped workflows. Browser tests stub API responses; backend tests separately verify database writes and validation.

## Latest local validation

- Python API suite: **117 passed**; one upstream FastAPI/OpenTelemetry deprecation warning remains.
- React TypeScript/production build passed for both public and admin bundles; Playwright: **71 passed**.
- Migration tests verified fresh and legacy databases upgrade through `0023_superadmin_managed_accounts`.
- Python compilation, `pip check`, and Docker Compose configuration validation passed. `npm audit` and `pip-audit` reported no known vulnerabilities.

## Not yet verified

Docker image builds and PostgreSQL/Redis/Nginx runtime behavior, live SMTP delivery, HTTPS deployment, penetration testing, Lighthouse, the k6 smoke scenario, and a complete live-browser admin workflow against production services remain unverified. Do not treat a passing local test suite as production deployment approval.
