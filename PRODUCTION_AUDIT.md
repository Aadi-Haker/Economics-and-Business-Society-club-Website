# Production-hardening audit

**Review date:** 2026-12-19  
**Scope:** React/Vite frontend, legacy static site, FastAPI API, PostgreSQL/Redis configuration, Compose, Nginx, CI, and deployment/security documentation.

This is a repository-level review, not a penetration test or a certification. Runtime behavior that requires Docker, production credentials, DNS, a TLS endpoint, or live services must still be verified in staging.

## Findings by severity

### Critical

- No critical code finding was confirmed in the reviewed paths. This does not establish that the site is safe from unknown vulnerabilities or replace an independent security review.

### High

- **Fixed — unbounded media requests.** `backend/app/main.py` streamed gallery bodies to disk without a byte ceiling, while `infrastructure/nginx/default.conf` allowed unlimited request bodies and one-hour proxy/body waits. Added streamed and `Content-Length` checks (20 MiB images, 250 MiB videos), Nginx route-specific limits, bounded timeouts, and regression coverage for declared-length and streamed over-limit uploads.
- **Fixed — forwarded-header trust was unrestricted.** `backend/Dockerfile` started Uvicorn with `--forwarded-allow-ips='*'`; the API uses proxy headers to determine scheme/client data, and Nginx forwards the incoming scheme header. Compose now gives Nginx a fixed private-network IP and configures Uvicorn to trust only that IP. `COMPOSE_NETWORK_SUBNET` and `NGINX_PROXY_IP` are configurable together; do not broaden trust to `*`.
- **Fixed — production could start without email delivery.** Compose defaults SMTP values to empty, but verification/recovery flows depend on email. `backend/app/main.py` now rejects missing/placeholder production SMTP host/sender values, invalid ports, and partial SMTP credentials at startup; startup tests cover the missing-mail case.
- **Fixed — vulnerable pinned Python dependencies.** The initial `pip-audit` scan reported 60 advisories across `dnspython`, Pillow, pytest, and Starlette. `backend/requirements.txt` and the hash-generated `backend/requirements.lock` now use patched `dnspython 2.9.2`, Pillow 13.0.0, pytest 9.0.3, FastAPI 0.165.1, and Starlette 1.11.1; the rescan reports no known vulnerabilities. Pillow 13 requires Python 3.11+, so installation docs and CI were aligned with the actual supported runtime.
- **Fixed — end-of-life Nginx image.** `frontend/Dockerfile` used `nginx:1.27-alpine`, an unsupported branch as of the review date. It now uses the verified supported stable `nginx:1.30.9-alpine` image tag.
- **Deployment gate — public TLS is not provided in this repository.** `infrastructure/nginx/default.conf` listens on HTTP, and Compose binds it to loopback by default. Put it behind a trusted certificate-backed TLS proxy, restrict direct access, and ensure that proxy overwrites `X-Forwarded-Proto`; otherwise production HTTPS assumptions are not established. Add HSTS at the public TLS edge after confirming the domain and HTTPS coverage.

### Medium

- **Fixed — no structured request logs/correlation IDs.** `backend/app/observability.py` tracked metrics but emitted no request records. It now emits JSON records with generated request IDs, route templates, status and duration, and returns the request ID header; it deliberately omits query strings and request bodies.
- **Fixed — password-policy data loss on downgrade.** `backend/migrations/versions/0019_must_change_password.py` conditionally adds the column, but its original downgrade removed it even when the column already existed before the migration. Downgrade now intentionally preserves the additive column, with a regression test that verifies an existing `must_change_password` value survives.
- **Fixed at the application layer — aggregate media uploads were unbounded.** `backend/app/main.py` now enforces `MEDIA_MAX_STORAGE_BYTES` (10 GiB by default) across persisted and in-progress files, with a cross-process lock for services sharing the media directory. This is not a filesystem-enforced quota; configure an independent volume quota, disk alerts, retention, and tested media backups. There is still no upload-rate or per-gallery item-count cap.
- **Operational gate — backup/restore is not automated or verified.** `BACKUP_RESTORE.md` documents manual database/media backup and restoration, but no scheduled encrypted/off-site backup or restore test is configured. Select the destination, encryption key custody, retention policy, and run a restore drill before public deployment.
- **Open — administrator MFA is not implemented.** Password/session/CSRF/RBAC controls exist, but `SECURITY.md` correctly lists MFA as a pre-deploy improvement. Add a second factor or enforce identity-provider MFA before granting internet-facing administrator access.
- **Open — trust at the external edge depends on deployment configuration.** The app cannot verify DNS, certificate renewal, TLS policy, proxy source allowlists, or the upstream's forwarded-header overwrite behavior from this repository. Verify these in staging and production infrastructure.

### Low

- **Fixed — dependency audits were absent from CI.** `.github/workflows/frontend-ci.yml` now runs `npm audit`; `.github/workflows/backend-ci.yml` audits the fully pinned Python requirements with `pip-audit`.
- **Partially fixed — container supply-chain checks.** `.github/workflows/container-security.yml` scans all four Compose images for fixable high/critical OS and library vulnerabilities on pushes, pull requests, and weekly. Digest pinning and automated refreshes remain release-operation follow-ups.
- **Known upstream warning — FastAPI telemetry.** The full test run emits a `DeprecationWarning` from `fastapi.telemetry._api` because FastAPI 0.165.1 imports OpenTelemetry's deprecated `_logs` compatibility module. Tests pass; update FastAPI when upstream removes that import rather than suppressing the warning locally.

## Implemented changes

- `backend/app/main.py`: bounded image/video streaming uploads and production SMTP configuration validation.
- `backend/app/main.py`, `docker-compose.yml`, `.env.example`: cross-process aggregate media upload cap controlled by `MEDIA_MAX_STORAGE_BYTES`.
- `backend/migrations/versions/0019_must_change_password.py`: preserves existing password-policy data when rolling back the compatibility migration.
- `backend/app/observability.py`: JSON request logs, generated correlation IDs, and response `X-Request-ID`.
- `backend/Dockerfile`, `docker-compose.yml`, `.env.example`: proxy trust restricted to the assigned Nginx container IP on a configurable private bridge.
- `infrastructure/nginx/default.conf`: bounded request sizes and proxy/client timeouts with explicit exceptions for upload routes.
- `frontend/Dockerfile`: supported Nginx stable image.
- `.github/workflows/backend-ci.yml`, `.github/workflows/frontend-ci.yml`: Python and npm dependency audit gates.
- `.github/workflows/container-security.yml`: pinned Trivy action and scanner version for the API, frontend, PostgreSQL, and Redis images.
- `backend/tests/test_api.py`, `backend/tests/test_observability.py`: regression tests for per-file and aggregate upload caps, migration downgrade data preservation, SMTP startup, proxy trust configuration, structured logs, and correlation headers.
- `DEPLOYMENT.md`, `SECURITY.md`: updated limits, proxy prerequisites, and production checklist.

## Verification results

- Backend: `compileall` passed and all 114 tests passed on Python 3.12; one upstream FastAPI/OpenTelemetry deprecation warning remains.
- Frontend production build passed; all 58 Playwright E2E tests passed. Current `npm audit` reports zero vulnerabilities. The E2E Vite server logged expected API proxy connection refusals because the backend API was not running for those UI-mocked tests.
- `docker compose --env-file .env.example config --quiet` passed. Current `pip-audit --no-deps --disable-pip -r backend/requirements.lock` reports no known vulnerabilities (the scanner prints its standard warning recommending full dependency hashing; the lock contains hashes).

## Verification commands

Run the local checks from the repository root in PowerShell:

```powershell
& '.\.venv312\Scripts\python.exe' '-m' 'compileall' '-q' 'backend'
& '.\.venv312\Scripts\python.exe' '-m' 'pytest' 'backend\tests' '-q'
Push-Location 'frontend'; npm 'ci'; $result = $LASTEXITCODE; Pop-Location; exit $result
Push-Location 'frontend'; npm 'run' 'build'; $result = $LASTEXITCODE; Pop-Location; exit $result
Push-Location 'frontend'; npm 'run' 'test:e2e' '--' '--reporter=line'; $result = $LASTEXITCODE; Pop-Location; exit $result
Push-Location 'frontend'; npm 'audit'; $result = $LASTEXITCODE; Pop-Location; exit $result
& '.\.venv312\Scripts\python.exe' '-m' 'pip' 'install' 'pip-audit==2.10.1'
& '.\.venv312\Scripts\python.exe' '-m' 'pip_audit' '--no-deps' '--disable-pip' '-r' 'backend\requirements.lock'
docker 'compose' '--env-file' '.env.production' 'config' '--quiet'
docker 'compose' '--env-file' '.env.production' 'build'
docker 'compose' '--env-file' '.env.production' 'up' '-d'
docker 'compose' '--env-file' '.env.production' 'exec' 'api' 'python' '-m' 'alembic' '-c' 'backend/alembic.ini' 'current'
Invoke-WebRequest -Uri 'https://your-real-domain/api/v1/health/ready'
```

Replace the example host in the final request with the configured production domain. Successful local commands do not replace staging checks against the real TLS proxy, SMTP service, PostgreSQL, Redis, and persistent media volume.

## Pre-deploy verification checklist

- [ ] Populate a protected production env file with unique secrets, PostgreSQL credentials, real allowed hosts, HTTPS `PUBLIC_BASE_URL`, secure cookies, a real SMTP server/sender, and SMTP credentials where required. Never commit the file.
- [ ] Ensure `COMPOSE_NETWORK_SUBNET` does not overlap host/VPN/Docker networks and `NGINX_PROXY_IP` is an available address inside it; confirm the proxy address is identical in Compose and Uvicorn configuration.
- [ ] Set `MEDIA_MAX_STORAGE_BYTES` to a safe app upload budget, and separately configure a hard media-volume quota and alerts; the app ceiling does not limit non-application writes.
- [ ] Run `docker compose --env-file .env.production config`; build and start the stack in staging, validate database migrations and health/readiness endpoints, and confirm Nginx can reach the API.
- [ ] Verify public DNS A/AAAA records, certificate chain/renewal, HTTPS redirects, HSTS at the edge, allowed hosts, and that the TLS proxy overwrites forwarded scheme/client headers and is the only permitted public route to Nginx.
- [ ] Exercise sign-in/out, CSRF failures, role/permission denial, member email verification, event registration, contact, password reset, admin uploads at/beyond limits, and video byte-range playback.
- [ ] Run the backend test suite, frontend production build/E2E suite, `npm audit`, and `pip-audit`; verify CI passes against the locked dependency versions.
- [ ] Require the container image workflow to pass; separately pin and refresh base/service image digests.
- [ ] Confirm backup/restore for PostgreSQL and media, disk quotas/alerts, SMTP delivery monitoring, log/metrics collection, incident response, and an application/database rollback plan.
- [ ] Complete an independent penetration test and enable MFA for administrator accounts before declaring internet production readiness.

## Verification limits

The current environment has no reachable Docker daemon (`docker info` could not connect), so container image builds/scans, Compose network assignment, Nginx syntax validation, migrations against PostgreSQL, TLS, SMTP delivery, hard filesystem quotas, backups, and live health checks were not verified here. A clean static/repository test run does not replace those deployment checks or a penetration test.