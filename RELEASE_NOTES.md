# Release notes — 2026-12-20

## 2026-12-22 Super Admin overview and event lifecycle

- Replaced the active platform demo with a CCRC-branded Super Admin overview that reads actual database counts, six-month activity, permitted audit activity, and live health checks; shortcuts open the existing permission-checked management modules.
- Admin and Super Admin authentication uses User ID and password only. Recovery email is optional and is not accepted as a staff login identifier; historical MFA/email-OTP migration data remains preserved but unused by staff login.
- Added event categories and scheduled publication through additive migration `0031_event_categories_and_scheduling`; publication still requires approval, and public visibility begins only when the configured time arrives. Upcoming, ongoing, and past views are consistent across both public frontends.
- Verification: 165 backend tests, 85 Playwright E2E tests, and public/admin production builds passed. Browser APIs were mostly stubbed; Vite proxy logs showed the API at `127.0.0.1:8000` was not available during those browser tests.
- Arbitrary page creation/layouts, staff TOTP, PostgreSQL/Redis/SMTP hosting, Docker image deployment, and live production checks remain outside this verified update.

## 2026-12-22 deployment and recovery preparation

- Added static React/Vite deployment configurations for Vercel and Netlify, including HTTPS security headers, SPA routing, and same-origin reverse-proxy rules for the separately hosted FastAPI app. The Render origin is derived from the Blueprint service name and must be confirmed/replaced with the actual service URL.
- Documented why a native Vercel FastAPI deployment is not selected for this release: the existing polling worker, process-local chat presence/broadcast, and persistent local media require external/durable infrastructure.
- Added encrypted PostgreSQL/media backup, checksum/decryption verification, safe media extraction, and guarded separate-target restore Bash scripts, plus a hosted HTTPS/readiness verification PowerShell script. External backup/restore and public deployment are not verified.
- Packaged the current 201-file source release as `deliverables/CCRC-EBS-production-ready-2026-12-22.zip`; archive integrity and exclusion checks passed.
- Original input archive and `deliverables/CCRC-EBS-original-backup.zip` have matching SHA-256 hashes; the original backup archive was left untouched.

## Email ownership, administrator OTP, and browser-history update

- Added real address-bound email OTP verification to membership, event, contact, optional account/directory emails, support-ticket addresses, and public-contact email changes; MX routing is not treated as mailbox proof.
- Required a fresh six-digit email OTP for every designated-administrator login and persisted a server-side gate that rejects pre-verification sessions; other staff retain TOTP.
- Added additive migrations `0028_admin_session_email_otp` and `0029_member_email_verification`; existing users, sessions, and directory records are preserved, with legacy emails/sessions remaining unverified.
- Fixed standalone hash-history restoration and added React/standalone Back/Forward tests without redesigning existing pages.

## Verification — this update

- Backend: 153 tests passed; Playwright: all 82 E2E tests passed.
- TypeScript check, public/admin production builds, JavaScript syntax checks, and fresh/existing-data SQLite migration tests passed.
- Live SMTP, PostgreSQL, Firefox, Edge, physical Android, trusted public HTTPS, Docker runtime, and production restore were not verified in this environment.

This is an incremental update to the existing CCRC EBS project, not a certification of the complete production-upgrade scope. See `SECURITY_AUDIT.md` and `TESTING_REPORT.md` for evidence and outstanding deployment checks.

## Previously verified production-release modules — 2026-12-20

### Previous validation snapshot

- Backend: 145 tests passed.
- Playwright: 78 browser tests passed with the API server running.
- Frontend: React and admin production builds passed.
- Dependency check: no broken Python requirements.
- Migration copy: latest SQLite revision applied successfully.
- Docker Compose: final API, worker, Redis, PostgreSQL, and Nginx configuration parsed successfully.
- Python dependency audit: no known vulnerabilities in pinned lock.
- npm production audit: no vulnerabilities.
- Bandit: no medium or high findings.

## Added/verified modules

- Authenticated notification inbox and read-state APIs.
- Support ticket creation, ownership, staff reply, internal-note controls, status, priority, and assignment APIs.
- Database-backed background job records and worker entry point with retries and dead-letter state.
- Audit hash-chain verification and tamper detection.
- PostgreSQL/Media backup and restore scripts.
- Redis persistence configuration and Compose worker service.
- Mandatory email OTP challenge for the designated administrator; other staff use existing TOTP MFA.
- Standalone hash-route history with browser Back/Forward and direct refresh support.
- Account email verification and administrator challenge migrations `0027_admin_email_otp`, `0028_admin_session_email_otp`, and `0029_member_email_verification`.

## External activation still required

- Production PostgreSQL, Redis, SMTP, TLS proxy/certificates, off-host backups, and secrets.
- Docker engine/runtime and staging deployment are required for live container validation.