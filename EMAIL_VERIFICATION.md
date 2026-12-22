# Email validation and ownership verification

This site uses FastAPI, SQLAlchemy, Alembic, and React. Email verification extends the existing API and forms rather than changing the site architecture.

## Flow and protections

1. The backend trims and normalizes addresses, validates syntax, blocks known disposable domains, and checks for MX or implicit-MX A/AAAA mail routing before issuing a code. DNS confirms domain routing only; it never proves that an individual mailbox exists.
2. A six-digit code is sent by the existing SMTP email service. Its Argon2 hash, attempt count, timestamps, and email are stored in `email_verifications`.
3. `POST /api/v1/auth/email-otp/verify` validates the code and returns a random grant. The code is erased on success; only an HMAC hash of the grant is stored, with a ten-minute expiry.
4. `POST /api/v1/events/{slug}/register` requires an unexpired grant bound to the exact normalized email. Membership applications and contact messages do not require an email code. Support-ticket emails are checked when supplied; directory email changes and public contact-email changes also require a grant. Grants are consumed atomically and cannot be replayed or used for another address.
5. Public member self-registration at `POST /api/v1/auth/register` remains disabled. Member accounts and private profiles are created by a Super Administrator using a permanent password and unique User ID; an optional account email can be saved without a code and remains unverified until separately confirmed.
6. Administrator login uses only the Super Administrator-provided User ID and password; it does not depend on an email address or SMTP. Public directory emails from legacy rows or CSV imports remain stored but are not displayed as verified until individually confirmed.
7. Changing the public contact email requires a grant. The existing configured/default address is retained for compatibility and is not automatically given a verification timestamp; an administrator can verify that same address from Site settings by requesting and entering a new code.

Codes expire in five minutes, can be resent after 60 seconds, and allow at most five incorrect attempts. Verification requests and submissions are rate limited by IP/email; IP and email rate limits use Redis in production. Login and password-reset endpoints retain generic responses to reduce account enumeration. Only successful code entry demonstrates inbox access; syntax, DNS, and MX records alone are never treated as proof.

## Setup and migration

Install the updated backend dependencies and apply the Alembic migration:

```powershell
python -m pip install -r backend/requirements.lock
python -m alembic -c backend/alembic.ini upgrade head
```

For the existing Docker Compose deployment, copy `.env.example` to the ignored production env file, set the SMTP values, and redeploy with `docker compose --env-file .env.production up --build -d`. The API container runs `alembic upgrade head` before starting.

Set `SMTP_HOST`, `SMTP_PORT` (587 with STARTTLS or 465 with implicit TLS), `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL` in the server environment. `EMAIL_FROM` is retained as a compatibility fallback. SMTP is required for public email verification but not administrator login; missing delivery fails verification closed and never returns a test code. Keep credentials out of source control. Configure a real HTTPS public URL and production Redis settings; production startup requires Redis for distributed rate limits and HTTPS-secure cookies.

## Validation

Run the backend suite with `python -m pytest backend/tests -q` and build the frontend with `npm run build` from `frontend/`. OTP request tests should mock DNS and SMTP; an end-to-end staging check needs a real test mailbox and the deployed SMTP service.

## Files

- `backend/app/email_validation.py`: syntax, DNS, and disposable-domain validation.
- `backend/app/models.py`, `backend/migrations/versions/0011_email_otp_verification.py`: persistent verification records and indexes.
- `backend/app/main.py`, `backend/app/schemas.py`: verification API and registration enforcement.
- `backend/app/email_service.py`: OTP email delivery through configured SMTP.
- `frontend/src/App.tsx`, `index.html`, `js/app.js`: event registration email-code controls; membership applications and contact forms do not use email codes.
- `admin/index.html`, `admin/admin.js`: password-only staff login; directory email and public contact-email changes retain verification controls, while optional account emails do not require a code.
- `backend/migrations/versions/0027_admin_email_otp.py`, `backend/migrations/versions/0028_admin_session_email_otp.py`, `backend/migrations/versions/0029_member_email_verification.py`: account email status, OTP challenges, per-session email-verification marker, and directory email ownership status.
- `backend/requirements.txt`, `backend/requirements.lock`, `.env.example`, `.env.local.example`: dependencies and SMTP configuration examples.
- `backend/tests/test_api.py`: registration, OTP, domain validation, and migration coverage.
