# Testing Report

## Executed checks — member and administrator support tickets (2026-12-21)

- Backend: all 154 tests passed, including support-ticket ownership, staff access, details, status and priority updates, rate limiting, and audit behavior.
- Playwright: all 84 E2E tests passed, including member ticket creation/filter/replies, staff ticket assignment/internal notes, email OTP, admin controls, and Back/Forward navigation.
- Frontend TypeScript check and both public/admin production builds passed.
- `node --check admin/admin.js` passed.
- Warnings were limited to a FastAPI/OpenTelemetry deprecation and Node's `NO_COLOR`/`FORCE_COLOR` notice.

## Earlier checks — email verification, administrator OTP, and navigation update

- Backend: 153 tests passed, including ownership-grant, admin email-OTP, replay/expiry/attempt, legacy-session, directory privacy, and SQLite migration preservation cases.
- Playwright: all 82 E2E tests passed, including React routes and standalone hash navigation with Back/Forward, mobile viewport history, contact/membership OTP forms, and admin email verification controls.
- `node --check admin/admin.js` and `node --check js/app.js` passed; `pip check` reported no broken requirements; `git diff --check` reported no whitespace errors.
- Fresh and existing-data SQLite migrations applied through `0029_member_email_verification`; prior user/member values were preserved and old sessions defaulted to unverified.
- Live Chromium smoke test with a 390×844 Android 15/Chrome 131 user-agent opened Events, Back returned to `/`, and Forward restored `/events`. The emulation reported `isMobile=false` and `hasTouch=false`; this is not physical Android testing.

## Earlier release checks

- Earlier `npm audit`, `pip-audit`, Bandit, and Docker Compose configuration checks were recorded as passing in the previous release report; they were not rerun for this update.

## Environment limitations

- Docker image/build and live PostgreSQL/Redis container runtime could not execute because the Docker Desktop Linux engine was unavailable.
- Live SMTP delivery could not be verified without credentials; email delivery was mocked in automated tests and production remains fail-closed when SMTP is unavailable.
- Mobile Firefox, Desktop Edge, and a physical Android device were not available; only Chromium/Playwright plus narrow-screen Android user-agent emulation were tested.
- Trusted public HTTPS certificates and DNS could not be verified without infrastructure.
- PostgreSQL backup restore could not be executed against Docker in this environment.

These are external deployment checks, not assertions that the unavailable systems passed.

## Current working-tree follow-up — 2026-12-22

- Backend suite: `169 passed` in 183 seconds; one upstream OpenTelemetry deprecation warning. The run includes expired/fresh worker-heartbeat readiness behavior and a unit test for the worker's 30-second heartbeat write.
- The worker-health regression failed before the implementation (`/api/v1/health/ready` incorrectly returned `200` with no heartbeat) and passed after the fix (`503` in production). Development behavior and a fresh heartbeat are also covered.
- No frontend code changed in this follow-up; the previously recorded Playwright result remains `84 passed`, but it is not a live frontend-to-backend integration test.
- No Docker image build, hosted Redis/worker, live PostgreSQL, SMTP delivery, TLS endpoint, or restore drill was verified. Staff TOTP remains absent from current source and is a production acceptance blocker.
- The refreshed 201-entry production ZIP passed CRC validation and SHA-256 comparisons for all 12 changed entries; checked local database/secret/archive/cache exclusions were absent. The original backup archive was not changed.

## Current website-management follow-up — 2026-12-22

- Backend: all `165` tests passed, including User ID-only staff login, rejection of staff recovery-email login, retained legacy sessions, event categories, scheduled visibility/approval, dashboard counters, and the additive migration to `0031`.
- Playwright: all `85` tests passed, including Super Admin dashboard navigation, error/retry rendering, mobile sidebar, and upcoming/ongoing/past event views. Browser API routes are mostly stubbed; Vite reported refused requests to `127.0.0.1:8000`, so no live browser-to-backend integration was verified.
- `npm run build`, `node --check admin/admin.js`, `node --check js/app.js`, and targeted whitespace checks passed. Docker, live PostgreSQL/Redis/SMTP, TLS, deployment, and restore were not run.
- The source release archive contained 205 entries at that earlier follow-up; see the current authentication-flow removal section below for the refreshed archive.
- This follow-up adds the CCRC dashboard and additive event migration; it does not claim production readiness.

## Current authentication-flow removal — 2026-12-22

- Backend: all `166` tests passed; the only warning was the existing FastAPI/OpenTelemetry deprecation.
- Playwright: all `85` tests passed. The API proxy emitted expected connection-refused warnings because no backend server was started for the browser suite.
- Public/admin TypeScript and Vite production builds, JavaScript syntax checks, Compose configuration, Alembic head (`0033_staff_session_mfa`), and `git diff --check` passed.
- Refreshed `deliverables/CCRC-EBS-production-ready-2026-12-22.zip` to 203 entries; archive CRC and duplicate-path checks passed, removed source/test files are absent, and the preserved migration is included.
- `npm audit` reported zero vulnerabilities. `pip-audit` was not rerun in this removal pass; the prior audit report records `Pillow 13.0.0` / `CVE-2026-137940` as unresolved.
- Live PostgreSQL/Redis/SMTP, hosted HTTPS, Docker image build, external backup restoration, and production login were not tested. Historical applied migration files and database data remain unchanged.
