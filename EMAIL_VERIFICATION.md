# Email verification links

Email verification uses one-use links for the separate member identity flow. Numeric email-code challenges are not used by the public forms or Admin dashboard.

## Member account verification

1. `POST /api/v1/identity/register` and `POST /api/v1/identity/verification/resend` send account-verification links through the configured SMTP service.
2. A link expires after 24 hours and must be explicitly confirmed; opening it alone does not consume it, protecting against mail-scanner prefetch.
3. Verified member accounts may sign in to the member identity API. `User.email_verified_at` remains the account-verification status used by that flow.
4. Public member self-registration at `POST /api/v1/auth/register` remains disabled. A Super Administrator creates managed accounts with a User ID and password; any optional account email is stored without a code and is not a login identifier.

Membership applications, public event registrations, support-ticket submissions, Admin account creation, directory email changes, and public-contact settings accept valid email fields without numeric-code challenges. Existing contact anti-abuse controls and rate limits remain active. Public directory responses continue to hide email addresses unless the existing `Member.email_verified_at` privacy condition is satisfied; a changed unverified address remains hidden.

Administrator login uses only the Super Administrator-provided User ID and password and does not depend on email or SMTP. Password-reset links and ordinary notification emails continue to use SMTP.

## Configuration and database compatibility

Configure `SMTP_HOST`, `SMTP_PORT` (587 with STARTTLS or 465 with implicit TLS), `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL` for member verification links, password recovery, and notifications. `EMAIL_FROM` remains a compatibility fallback. Keep credentials out of source control and configure `PUBLIC_BASE_URL` to the HTTPS site origin in production.

Historical Alembic revisions and already-deployed `email_verifications` / `admin_email_otp_challenges` tables and `admin_sessions.email_otp_verified` column are preserved. Current ORM models and routes no longer use these records; no destructive database migration is included.

Run the backend tests with `python -m pytest backend/tests -q` and the frontend build with `npm run build` from `frontend/`. Live SMTP delivery requires configured credentials and a test mailbox.
