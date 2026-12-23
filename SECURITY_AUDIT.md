# Security audit addendum

**Date:** 2026-12-20
**Scope:** Incremental FastAPI/admin security review, followed by email ownership verification, designated-administrator email OTP, and browser-navigation follow-up. This is not a full-project penetration test, independent security audit, or production certification.

## Changes and evidence

- Other staff logins require a TOTP factor before issuing a session. The designated administrator's email-OTP flow is documented in the follow-up below. Existing staff sessions without a required factor are rejected.
- TOTP secrets are Fernet-encrypted with `MFA_ENCRYPTION_KEY`, which production startup requires to be explicitly configured and at least 32 characters. Keep this key stable and separately protected; losing it prevents decryption of existing credentials.
- Ten random recovery codes are shown once and stored as hashes. Recovery codes are single-use; TOTP counters are single-use; MFA challenges have five-attempt limits plus IP rate limits. Recovery-code regeneration and MFA disablement require password and factor reauthentication, are audited, and disablement revokes all sessions.
- Added migration `0025_administrator_mfa`, MFA audit events, a restrictive admin-page Content Security Policy that allows `data:` QR images, and enrollment/recovery controls in the preserved admin interface.
- Validation executed: backend tests (**136 passed**), Playwright E2E (**77 passed**), TypeScript/Vite production build, fresh SQLite migration through `0025_administrator_mfa`, `pip check`, `node --check admin/admin.js`, and `docker compose --env-file .env.local.example config`.

## Residual risk and unverified requirements

- Docker image build was attempted but could not connect to the unavailable Docker Desktop Linux engine (`dockerDesktopLinuxEngine` named pipe). PostgreSQL/Redis runtime, live migrations, Nginx behavior, HTTPS certificates, SMTP, backup/restore drills, load tests, and live production deployment were not verified.
- Dependency vulnerability scans and independent penetration testing were not rerun as part of this addendum. No claim is made that no critical/high vulnerabilities exist.
- This change does not implement every item in the original broad upgrade request: a full user-facing support-ticket center, reliable background workers/scheduled reports, immutable external audit storage, automated encrypted off-site backup/restore, object storage, and other listed production operations remain outside the verified scope.
- IP-based public TLS certificates and external TLS-proxy behavior depend on the host/provider; local HTTP remains available without a domain. A self-signed certificate is not publicly trusted.

**Assessment:** MFA behavior is locally tested, but the complete application is **not certified production-ready**. Complete the deployment and operational checks above before public exposure.

## 2026-12-20 security modules addendum

The latest release adds database-backed support tickets, authenticated notification inbox APIs, background job records with retry/dead-letter state, and cryptographic hash chaining for administrative activity records. An authenticated audit-chain verification endpoint recomputes each remaining entry and reports the first invalid record.

The implementation does not claim external append-only audit storage, immutable database behavior, or an operational off-site backup system. PostgreSQL, Redis, production TLS, SMTP, container runtime, external monitoring, and backup restoration remain deployment credentials and staging validations.

## 2026-12-20 email-verification and navigation follow-up

- Public membership, contact, event-registration, supplied support-ticket, admin-account, directory-email, and public-contact email changes now require a server-verified, address-bound OTP grant where an email is claimed; syntax and MX routing do not prove mailbox ownership. Legacy directory emails remain stored but are not exposed as verified.
- Each successful password check for the designated administrator starts a new six-digit OTP sent through configured SMTP. Codes expire in five minutes, permit at most five attempts, and resend only after 60 seconds. SMTP failure never issues a session. An additive session marker rejects old unverified sessions; other staff retain TOTP.
- Added additive migrations `0028_admin_session_email_otp` and `0029_member_email_verification`, plus browser Back/Forward regression coverage for the React routes and standalone hash navigation.
- Verification: 153 backend tests and 82 Playwright E2E tests passed; TypeScript/public/admin builds and JavaScript syntax checks passed. Fresh and legacy SQLite upgrade tests preserve existing data.
- Live SMTP, PostgreSQL, Redis, TLS, physical Android, Firefox, Edge, Docker runtime, independent penetration testing, and backup/restore are still unverified; the application is not certified production-ready.

## 2026-12-22 security hardening review

### Findings and remediations

- Secret exposure: only `.env.example` and `.env.local.example` are present; both contain placeholders. `.gitignore` ignores `.env.*`, direnv files, private-key/certificate files, SQLite/database dumps, and backups while explicitly retaining the two example templates. A signature-pattern scan of the two reachable Git commits found no hits for selected AWS, GitHub, Slack, Stripe, or PEM private-key formats. The 13 tracked ZIP archives (including release and original-backup bundles) contained no exact `.env`/key/database-dump paths and no matches for those token signatures in scanned text members up to 2 MiB. The three workspace `.db` files are ignored by `*.db`, are not tracked, and are not served by the app's static mounts. This targeted scan cannot detect every provider-specific/high-entropy secret or inspect ignored local env files; rotate any credentials ever committed or shared even if subsequently removed.
- Cookie actions: member refresh and logout depended on `SameSite=Strict` without checking request origin. They now require an exact same-origin `Origin` matching `PUBLIC_BASE_URL` (or request origin in local development), with regression coverage for absent and foreign origins.
- Cross-origin surface: the application has no CORS middleware or permissive `Access-Control-Allow-Origin` behavior; the production architecture serves browser pages and API from one origin. OpenAPI, Swagger, and ReDoc are disabled outside development.
- Transport headers: HSTS was missing. Production FastAPI responses and the Nginx response path now add `Strict-Transport-Security: max-age=31536000`; existing CSP, frame, MIME-sniffing, and referrer protections remain.
- Resource abuse: member file upload had no HTTP body limit before multipart parsing and no upload-specific throttle; chat creation/message and public short redirects also lacked dedicated limits. Added an ASGI body cap, a matching Nginx route cap, and Redis-backed production limits (fail-closed) for file uploads, chat writes, and short redirects.
- Database privilege: Compose previously used the PostgreSQL bootstrap superuser as the application connection. Compose now provisions separate `ccrc_app` and `ccrc_migrator` roles; production startup requires the migration URL, applies migrations with it, then unsets it before starting the API under the restricted runtime URL. Render requires separately provisioned app/migration URLs and does not inject the provider owner URL into the API or worker. Existing PostgreSQL volumes require the documented one-time role provisioning step; this preserves data and does not recreate volumes.
- S3 configuration: half-configured static credentials now fail at startup rather than silently relying on an incomplete credential pair.
- Third-party page script: the standalone production homepage loaded Tailwind as executable JavaScript from a public CDN, and its CSP explicitly allowed that host. The remote runtime compiler is replaced with pinned, locally built Tailwind CSS generated from `index.html` and `js/app.js`; production `script-src` is now same-origin only.

### Verification and remaining work

- Dependency audit: full `npm audit` reports zero vulnerabilities. `pip-audit -r backend/requirements.txt` reports one known advisory, [`CVE-2026-137940`](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9), against `Pillow 13.0.0`; no fixed version is listed by `pip-audit`, and the configured index plus official PyPI currently list `13.0.0` as latest. The vulnerable condition requires application code to call `ImageMath` integer divide/modulo on a crafted mode-I TIFF; this codebase does not use `ImageMath`, and gallery uploads are restricted by signature and Pillow format checks to JPEG, PNG, and WebP. This remains a dependency scanner finding; upgrade when a fixed release is actually published. The initial local-environment scan also found old `python-multipart 0.0.20`, but project requirements and lock already pin `0.0.37` (newer than listed fixes); the local test environment was aligned to `0.0.37` and then audited.
- Regression coverage includes same-origin refresh/logout, upload body-size rejection and rate limiting, production HSTS/local CSS, and absence of inline handlers under the strict CSP. Final validation: 171 backend tests and 84 Playwright E2E tests passed; TypeScript/Vite public/admin builds, `node --check js/app.js`, `pip check`, npm audit, Compose/YAML validation, and `git diff --check` passed. The browser test run logged refused Vite-proxy requests to `127.0.0.1:8000`; it did not verify live browser-to-backend connectivity.
- A signature scan does not prove that all historical secrets are absent; it cannot detect every credential format or reliably identify secrets in binary artifacts/ignored local files. Run an organization-approved scanner before making the repository public and rotate any credential ever committed or shared.
- PostgreSQL role bootstrap, migration SQL, Nginx, Docker runtime, external TLS/HSTS, SMTP, S3, and live deployment were not exercised here. Compose is ready to provision split roles; existing volumes require the documented command. Render requires running the shared SQL script once and setting restricted `DATABASE_URL`/`MIGRATION_DATABASE_URL` values before deployment.

## Current working-tree authentication status — 2026-12-22

The December 20 MFA/email-OTP statements and the original website-management report below describe earlier states. Current non-member login verifies User ID/password, then requires TOTP or a one-use recovery code before issuing a session; email/Gmail codes are not used. MFA models reuse the tables from migration `0025_administrator_mfa`; no migration or schema drop was added, and the event-registration work's additive `0032` migration remains untouched.

## 2026-12-22 website-management verification

- The Super Admin overview now reads actual dashboard counters, activity, and readiness data; links open the existing backend permission-checked admin modules. Browser tests verify desktop/mobile navigation and a visible retry state when dashboard data is unavailable.
- Event category and scheduled-publication fields use an additive migration. Public listing, detail, and registration require approval plus a reached schedule time; the public frontends classify upcoming, ongoing, and past events from stored start/end dates.
- Validation passed: 165 backend tests, 85 Playwright E2E tests, and public/admin TypeScript/Vite builds. Browser API routes are mostly mocked and Vite logged refused proxy requests to `127.0.0.1:8000`; live API connectivity, PostgreSQL, Redis, SMTP, Docker runtime, TLS, and hosted scheduling were not verified.

## 2026-12-22 production hardening follow-up

- Staff MFA uses Fernet-encrypted TOTP secrets, five-minute single-use login challenges, a five-invalid-code challenge limit plus IP rate limiting, replay-protected TOTP counters, and ten single-use recovery codes stored as keyed hashes. Initial enrollment returns a QR/setup secret and recovery codes only once; password verification alone does not issue a staff session.
- The Super Admin account table reports MFA enrollment and can reset another enrolled non-member's factor. Reset removes the factor/recovery/challenge state, revokes that account's sessions, and writes an audit event; self-reset is blocked. A second enrolled Super Administrator is required to recover another Super Admin; sole-Super-Admin loss of both factors still needs an operator-assisted recovery procedure.
- Production startup now requires a valid stable `MFA_ENCRYPTION_KEY`; Compose requires it from the protected `.env`, and Render marks it as a manually supplied backend secret. Never set it in Vercel/Netlify frontend variables. Preserve it with the database; no existing encrypted production credentials/key custody were available to test.
- Regression tests and static/build/E2E checks for this follow-up are recorded in `TESTING_REPORT.md` once executed. Live PostgreSQL/Redis, deployment secrets, SMTP, TLS, external backup restoration, Docker runtime, and production login remain unverified; this is not production certification.