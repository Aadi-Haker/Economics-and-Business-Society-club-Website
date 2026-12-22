# Security notes

## Implemented safeguards

- Pydantic server-side validation and SQLAlchemy parameterized queries.
- Email inputs are normalized, syntax/domain-checked, screened against a disposable-domain list, and checked for MX or implicit-MX A/AAAA routing where a code or ownership link is used. Event registration and supplied support-ticket emails retain their verification requirements; membership applications and contact messages do not require an email code. Codes and one-use grants are stored only as hashes and are rate-limited. DNS checks do not prove that an individual mailbox exists.
- Argon2id password hashes; no seeded/default administrator or hardcoded production password.
- The first Super Administrator is created only through the preserved bootstrap command. Super Administrators create Admin, BOD Member, and Member accounts with unique alphanumeric User IDs, optional recovery email, and a permanent password meeting length and character-class requirements. Passwords are Argon2id-hashed; plaintext passwords and reset tokens are never audited.
- Public self-registration is disabled. Member accounts and their private profiles are created by a Super Administrator and remain separate from the public committee directory.
- Random server-side session and CSRF tokens stored as HMAC hashes; HttpOnly, SameSite=Strict cookies, configurable Secure flag, and server-side expiration. Every protected request rechecks that its account still exists, is active, and is not soft-deleted.
- Authenticated accounts can list their own active sessions, revoke one owned session, or revoke all other sessions. The API returns no session token material; mutation requires CSRF and writes an audit event.
- All non-member administrator accounts sign in with User ID and password only; recovery email is optional and is not an authentication identifier. Legacy MFA/email-OTP tables and session fields remain for migration compatibility but are unused by current login. Existing active sessions remain subject to normal expiry, account-status checks, CSRF, permissions, and revocation. Preserve `SECRET_KEY` across database restore/rotation.
- Password reset tokens are single-use, expiring, and stored only as HMAC hashes. Recovery links are issued only for Super Administrator accounts; lower roles cannot change or reset credentials themselves. Generic responses reduce account enumeration.
- Central backend permission checks use the normalized role/permission tables; event assignment checks scope Executive access to assigned events and tasks. Dashboard visibility is not the security boundary. Mutating requests require a CSRF header. Only Super Administrators can create accounts or change another user's password; account password changes can revoke all target sessions. Super Administrator account deletion immediately removes the account, its sessions and reset links, invalidating previously issued cookies on the next request.
- Super Administrators can manage custom staff roles through the dashboard. Backend validation rejects reserved permissions and immutable built-in roles; every protected endpoint checks grants in the database. Role grant changes revoke sessions for users on that role, and role changes are audited. A custom role cannot grant account, role, global settings, self-profile, public registration, or assignment-scoped capabilities.
- Events and announcements requested for publication remain private until approved by an authorized BOD member or Super Administrator. Approval decisions use pending-state checks and write history/audit records.
- Account creation, password/role/status changes, Executive assignment changes, approvals, exports, task updates, and deletions are audited with actor and target identity snapshots; passwords, reset tokens, and other credentials are excluded.
- Only Super Administrators can permanently delete managed Admin, BOD, Executive, or Member accounts; self-deletion is blocked, historical audit/workflow rows are preserved with references cleared where needed, and deletion audits record actor, target account ID/role, and time. Event tasks assigned to the deleted account are removed with its assignments.
- Gallery images are restricted to JPEG/PNG/WebP, capped at 20 MiB and 20 million pixels, decoded/re-encoded, assigned random names, and stored outside application source. MP4/WebM/Ogg uploads are capped at 250 MiB and streamed to disk. A cross-process storage lock enforces a configurable aggregate app-upload limit (`MEDIA_MAX_STORAGE_BYTES`, default 10 GiB); operators still need a separate filesystem quota and disk alerts.
- Safe text rendering, input bounds, secure headers, rate limits, and JSON request logs with generated request IDs; logs use route templates and omit query strings, request bodies, passwords, and tokens.
- The admin portal sends a restrictive Content Security Policy (self-hosted scripts, no objects/framing, same-origin form/API actions).
- Production startup validates signing secrets, PostgreSQL URL, explicit allowed hosts, HTTPS public URL, secure cookies, session lifetime, SMTP port, and a real SMTP host/sender. Missing SMTP does not block administrator password login; email-dependent public verification and notifications fail closed. Non-health API requests require a trusted HTTPS scheme.
- Uvicorn trusts forwarded headers only from the fixed Nginx container IP on the private Compose network; the upstream TLS proxy must overwrite the forwarded scheme.
- API remains private behind Nginx in Compose. SMTP delivery failure does not roll back contact messages. Email-code delivery remains required for event submissions, supplied account/directory email ownership, and public contact-email changes; membership applications and contact-message submissions do not require a code. Administrator sign-in does not use email codes.
- Redis-backed atomic rate limiting is used when configured. Production mode requires Redis; local development may use the process-local fallback.
- Swagger, ReDoc, and the OpenAPI schema are available only in development; production startup disables these routes.
- CI runs `npm audit` and `pip-audit` against the pinned Python requirements.

## Before public deployment

- Set unique secrets and strong database credentials, real `ALLOWED_HOSTS`, and a matching HTTPS `PUBLIC_BASE_URL`.
- Configure a certificate-backed HTTPS endpoint. The TLS load balancer must overwrite `X-Forwarded-Proto`, and network policy must prevent untrusted clients from reaching Nginx directly; Nginx forwards the scheme to FastAPI. Configure trusted proxy IPs before using client addresses for rate limiting. The included Nginx configuration does not terminate TLS.
- Configure SMTP and test all notification flows. Back up both database and media storage; set retention/privacy policies and operational monitoring.
- Configure external object storage if required, incident response, and independent security review.
- Verify Redis, PostgreSQL, Compose health checks, backups, restoration, and multi-instance behavior in staging.

This project has not undergone a penetration test or independent production infrastructure review. No production security certification is claimed.
