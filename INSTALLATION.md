# Installation and local development

## Requirements

- Python 3.12 or newer (the dependency lock, production container, and CI use Python 3.12).
- Node.js 24 and npm only for admin analytics builds and browser tests.
- PostgreSQL and Redis for production; SQLite is supported for local development and tests.
- Docker Compose v2 for the container stack.

## Local development (Windows PowerShell)

From the repository root, create a Python 3.12 environment and install dependencies for the normal standalone website. On Windows, `py -3.12` selects Python 3.12 explicitly; `python -m venv --upgrade` only uses the current `python` on `PATH` and will not upgrade a Python 3.10 environment to 3.12. If reusing an existing Python 3.12 virtual environment that has no `pip`, bootstrap it with `ensurepip` first:

```powershell
py -3.12 -m venv .venv312
.\.venv312\Scripts\python.exe -m ensurepip --upgrade
.\.venv312\Scripts\python.exe -m pip install -r backend\requirements.lock
```

Only when building admin analytics or running frontend tests, install the frontend tooling packages:

```powershell
cd frontend
npm ci
```

In one terminal, configure SQLite development settings, migrate, and start FastAPI:

```powershell
cd ..
$env:DATABASE_URL = 'sqlite:///./ccrc_ebs.db'
$env:SECRET_KEY = 'local-development-secret-change-before-deployment'
$env:ENVIRONMENT = 'development'
$env:COOKIE_SECURE = 'false'
$env:ALLOWED_HOSTS = 'localhost,127.0.0.1,testserver'
.\.venv312\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
.\.venv312\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000` for the website's standalone `index.html` homepage. This is the normal local site; Vite is not needed to view it. If Windows reports `[WinError 10013]` when Uvicorn binds to port 8000, or if that port is already occupied, retry with a free port such as 8001 by changing `--port 8000` to `--port 8001`; then open `http://127.0.0.1:8001` and its API docs at `http://127.0.0.1:8001/docs`. Do not stop an existing process unless you know it is the server you started.

To preview the root `index.html` website through Vite in another terminal:

```powershell
cd frontend
npm run dev
```

The preview runs at `http://127.0.0.1:5173` and serves the same root `index.html` as FastAPI, with local CSS, JavaScript, and image assets. API-backed content uses the API proxy when FastAPI is running; static fallbacks remain available without it. The React public page is retained only for the legacy browser-test harness (`npm run dev:react`).

Create the first super-administrator after migrations, in a third terminal from the repository root. Set the same `DATABASE_URL` and `SECRET_KEY` values there:

```powershell
.\.venv312\Scripts\python.exe -m backend.app.create_admin
```

The setup command prompts for an email and a hidden password. There is no default administrator account.

SQLite is the local fallback. Local gallery uploads stream to a persistent directory outside the source tree; set `MEDIA_DIRECTORY` to select another persistent, non-executable location. Images are limited to 20 MiB, videos to 250 MiB, and combined media to the configurable 10 GiB aggregate ceiling by default; upload-rate and per-gallery item-count limits are not configured. Available storage, filesystem, network, and external proxy limits still apply. Local rate limits use in-memory storage when Redis is not configured; configure `REDIS_URL` to exercise shared limits.

## Docker Compose

Copy `.env.local.example` to `.env.local`, replace `POSTGRES_PASSWORD` and `SECRET_KEY` with unique random values, and run:

```powershell
docker compose --env-file .env.local up --build
```

Compose serves the root static website, builds the admin analytics bundle, and starts PostgreSQL, Redis, FastAPI, and Nginx. The API applies migrations before it starts. Open `http://localhost:8080`, then create the first super-administrator with:

```powershell
docker compose --env-file .env.local exec api python -m backend.app.create_admin
```

PostgreSQL and uploaded media use named volumes. Redis stores ephemeral rate-limit counters and does not need a data volume. Avoid `docker compose down -v` unless you intend to delete the database and media volumes.

## Production configuration

Production requires PostgreSQL, Redis, a unique `SECRET_KEY` (at least 32 characters), `COOKIE_SECURE=true`, explicit `ALLOWED_HOSTS`, and an HTTPS `PUBLIC_BASE_URL` whose hostname is allowed. Configure SMTP for verification links/codes, notifications, and designated-administrator login. Keep SMTP records and exports private. Back up `SECRET_KEY` separately from the database and keep it stable across database restores. See [DEPLOYMENT.md](DEPLOYMENT.md) and [SECURITY.md](SECURITY.md) before deployment.

The supplied Nginx service listens on HTTP inside the Compose network and is bound to loopback by default. Place it behind a trusted TLS-terminating proxy for public use; configure forwarded headers only for trusted proxy addresses. Cloud object storage is not currently wired in; uploaded media uses persistent local/container-volume storage.
