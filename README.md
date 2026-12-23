# CCRC Economics and Business Society

CCRC EBS is a public website and club management platform. It preserves the supplied navy-and-gold identity, logos, committee photographs, event content, and club copy. The normal local homepage is the standalone root `index.html`; a separate React, TypeScript, Tailwind CSS, React Router, and Recharts frontend remains available for development and the Docker deployment. The API uses FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, and Redis-backed rate limiting in production.

## Features

- Public pages for the society, committee, approved upcoming events/event registration, gallery, announcements, contact, membership, a Member User ID/profile portal, and a searchable 50-entry technology directory.
- Membership applications, event registrations, support tickets, and optional Admin/member email fields no longer require numeric email codes. Contact messages retain email validation and anti-abuse checks. The separate member account-verification link remains available. Applicants can check application status by reference.
- Committee, events, gallery, and announcements are database-backed. Gallery media and homepage images stream to persistent storage with per-file limits of 20 MiB for images and 250 MiB for videos, plus a configurable 10 GiB aggregate storage ceiling by default; upload-rate and per-gallery item-count limits are not configured.
- `/admin/` provides a database-backed Super Admin overview and role-appropriate tools for operational administration, BOD review/reporting, and assigned-event Executive work. Staff sign in with a unique alphanumeric User ID, password, and authenticator code or one-use recovery code; first sign-in enrolls TOTP. Super Administrators create Admin, BOD Member, and Member accounts with strong permanent passwords; an optional email address is stored without a code and does not authenticate the account.
- Member self-registration and lower-role password changes are disabled; a Super Administrator creates Member accounts and private profiles. BOD approval is required before event/announcement publication, and Executive event/task/registration APIs enforce event assignments.
- Super Administrators and Administrators with `site_content:manage` can manage the fixed homepage sections from **Public Page Manager**: edit plain-text content, supported cards, links, layout, visibility and order; upload validated hero/Patron images; save a private draft; preview it while authenticated; then publish immediately. Both the React deployment and standalone root homepage read the same published content. Public-only logo/brand/navigation/footer settings are managed in **Public website settings**; account, audit-retention, secrets and platform settings remain separately restricted.
- The Super Admin overview shows database-backed member, event lifecycle, administrator, application, content, and media counts; six-month application/registration activity; recent permitted audit activity; and live API/database/cache/worker readiness. Its shortcuts open existing permission-checked management modules. Staff can review/revoke sessions from **Sessions & security**. Server-side role checks, Argon2id password hashing, TOTP MFA, one-time recovery codes, expiring sessions, CSRF tokens, login throttling, and audit records protect administration.
- Super Administrators can create custom staff roles and grant module permissions from **Roles & permissions**. Built-in roles are immutable, account/role/global-settings capabilities remain reserved, and backend endpoints check the same database grants. Changing a custom role revokes its users' active sessions so the next sign-in receives the updated permission set.
- Configure SMTP for member account-verification links, password-recovery links, and website notifications. SMTP is not used for administrator login. Contact replies are sent from the inbox only when SMTP delivery succeeds.
- PostgreSQL and Redis are included in Docker Compose. SQLite remains available for local development.
- Alembic includes normalized roles/permissions, member profiles, event categories and scheduled publication, event assignments/tasks, content approval history, notifications, settings, application history, event registrations, and soft-delete fields.
- Sitemap and robots routes are generated from the configured public base URL.

## Local development

Use Python 3.12 or newer for the normal local website; the dependency lock was generated for Python 3.12, which is also used by the production container and CI. On Windows, `py -3.12` selects that version explicitly. Bare `python -m venv` inherits whichever Python is on `PATH` and does not upgrade a Python 3.10 environment to 3.12. If the Python Launcher is unavailable and `.venv312` already exists, skip the first command below and use its interpreter; otherwise install Python 3.12 and invoke its `python.exe` explicitly. Node.js 24 and npm are only needed for React frontend development and browser tests. From the repository root, create a separate Python 3.12 environment and install the backend dependencies:

```powershell
py -3.12 -m venv .venv312
.\.venv312\Scripts\python.exe -m ensurepip --upgrade
.\.venv312\Scripts\python.exe -m pip install -r backend\requirements.lock
```

Only when working on the separate React/Vite preview or running frontend tests, install its dependencies:

```powershell
Push-Location frontend
npm ci
Pop-Location
```

Generate a Fernet key once and store it securely for reuse across local restarts (do not generate a different key on every start):

```powershell
.\.venv312\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Start the API in a first terminal opened at the repository root. Set `MFA_ENCRYPTION_KEY` to that saved value and keep it consistent across restarts:

```powershell
$env:DATABASE_URL = 'sqlite:///./ccrc_ebs.db'
$env:SECRET_KEY = 'local-development-secret-change-before-deployment'
$env:MFA_ENCRYPTION_KEY = 'paste-your-saved-local-Fernet-key-here'
$env:ENVIRONMENT = 'development'
$env:COOKIE_SECURE = 'false'
$env:ALLOWED_HOSTS = 'localhost,127.0.0.1,testserver'
.\.venv312\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
.\.venv312\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

Public email verification and password-recovery links need working SMTP settings (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL`). Staff login does not use email delivery. There is no console or static-code fallback; without SMTP, affected email flows fail closed. Automated tests use mocked delivery.

Open `http://127.0.0.1:8000` for the website's standalone `index.html` homepage. This is the normal local site; no Vite server is needed to view it. If Windows reports `[WinError 10013]` when Uvicorn binds to port 8000, or if that port is already occupied, retry with a free port such as 8001 by changing `--port 8000` to `--port 8001`; then open `http://127.0.0.1:8001` and its API docs at `http://127.0.0.1:8001/docs`. Do not stop an existing process unless you know it is the server you started.

For React frontend development only, start the optional Vite preview in a second terminal:

```powershell
Push-Location frontend
npm run dev
```

That preview is at `http://127.0.0.1:5173` and intentionally has a different homepage; use the API port you started (8000 by default) for the normal site.

To create the first administrator, use a third terminal opened at the repository root and set the same database and secret values before running the setup command:

```powershell
$env:DATABASE_URL = 'sqlite:///./ccrc_ebs.db'
$env:SECRET_KEY = 'local-development-secret-change-before-deployment'
.\.venv312\Scripts\python.exe -m backend.app.create_admin
```

The command prompts for the initial Super Administrator's name, User ID, optional recovery email, and password. No default administrator credentials are included. Enroll a second Super Administrator and save both sets of TOTP recovery codes securely; the app does not provide in-app self-reset if the only Super Administrator loses both factors. To stop the local servers, press `Ctrl+C` in each server terminal.

## Docker Compose

With Docker Compose v2 installed, run these commands from the repository root. First copy the sample configuration:

```powershell
Copy-Item .env.local.example .env.local
```

Edit `.env.local` and replace `POSTGRES_PASSWORD`, `SECRET_KEY`, and `MFA_ENCRYPTION_KEY` with unique local values (generate the MFA key with the command in `.env.local.example`), then start the stack:

```powershell
docker compose --env-file .env.local up --build
```

The stack builds the React site, runs Alembic migrations, and starts PostgreSQL, Redis, FastAPI, and Nginx. Open `http://localhost:8080`. In another terminal at the repository root, create the first administrator with:

```powershell
docker compose --env-file .env.local exec api python -m backend.app.create_admin
```

The command prompts for the initial Super Administrator's name, User ID, optional recovery email, and password. The database and uploaded media use named volumes. Stop the stack with `docker compose --env-file .env.local down`; only run `docker compose --env-file .env.local down -v` if you intend to permanently delete the database and media volumes.

## Verification

Run the backend tests from the repository root. Install the Playwright Chromium browser once before running the frontend end-to-end tests:

For `npm run test:e2e`, first start the migrated SQLite API on `127.0.0.1:8000` in a separate terminal following the local development instructions; Playwright starts Vite automatically but does not start FastAPI.

```powershell
.\.venv312\Scripts\python.exe -m pytest backend\tests -q
Push-Location frontend
npm run build
npx playwright install chromium
npm run test:e2e
Pop-Location
```

The Playwright suite covers public navigation and forms, responsive layouts and mobile menus, managed Member profile flows, role-specific admin views, TOTP enrollment and recovery-code presentation, User ID account creation and password changes, BOD review, Executive event isolation, public settings, and the admin inbox. Form API responses are stubbed in browser tests; backend tests exercise TOTP verification/replay protection, recovery-code use, storage, delivery behavior, migrations, and authorization separately.

## Configuration and deployment

See [PROJECT_GAP_ANALYSIS.md](PROJECT_GAP_ANALYSIS.md), [ADMIN_GUIDE.md](ADMIN_GUIDE.md), [INSTALLATION.md](INSTALLATION.md), [EMAIL_VERIFICATION.md](EMAIL_VERIFICATION.md), [ARCHITECTURE.md](ARCHITECTURE.md), [API_DOCUMENTATION.md](API_DOCUMENTATION.md), [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md), [SECURITY.md](SECURITY.md), [SECURITY_AUDIT.md](SECURITY_AUDIT.md), [DEPLOYMENT.md](DEPLOYMENT.md), [PRODUCTION_DEPLOYMENT.md](PRODUCTION_DEPLOYMENT.md), [PRODUCTION_READINESS_REPORT.md](PRODUCTION_READINESS_REPORT.md), [RENDER_DEPLOYMENT.md](RENDER_DEPLOYMENT.md), [VERCEL_DEPLOYMENT.md](VERCEL_DEPLOYMENT.md), [NETLIFY_DEPLOYMENT.md](NETLIFY_DEPLOYMENT.md), [TESTING.md](TESTING.md), [RELEASE_NOTES.md](RELEASE_NOTES.md), and [BACKUP_AND_RESTORE.md](BACKUP_AND_RESTORE.md). Local/private-LAN operation does not require a domain. Public production requires configured `PUBLIC_BASE_URL`, SMTP, PostgreSQL, Redis, an HTTPS-terminating proxy, and production secrets; a public IP can be used if the host supports a trusted IP certificate.

## Remaining production work

The Render Blueprint prepares a domain-free hosted topology but has not been deployed; live service health, SMTP, HTTPS edge behavior, and a verified encrypted off-site backup/restore process still require account setup and testing. Vercel and Netlify configurations deploy only the Vite frontend and proxy to the separately hosted backend; verify/replace the Blueprint-derived backend hostname before deployment. Vercel's native FastAPI runtime is not selected because the existing worker, local media, and process-local WebSocket broadcast need durable/shared infrastructure. Staff TOTP now uses the preserved MFA migration tables; production requires the owner to provision and securely retain `MFA_ENCRYPTION_KEY`, and no live login/deployment was verified. Cloud object storage and resumable uploads are not wired in; media uses persistent local, Docker, or configured Render disk storage, so a separate filesystem quota and external proxy/CDN/serverless request caps also apply. Dependency audits and container-image scanning are configured in CI; production staging and security reviews remain outstanding. Finance, minutes/resolutions/proposals, committee/project subsystems, and scheduled reports are outside the current release.
