# Event registration email verification

This site uses FastAPI, SQLAlchemy, Alembic, and React. Event registration verification is implemented in those existing components; it does not use Django.

## Flow and protections

1. `POST /api/v1/auth/email-otp/request` trims and lowercases the address, validates syntax, checks a maintained disposable-domain list, and looks up DNS MX records (with the standard A/AAAA implicit-MX fallback). The OTP flow is used for event registration, not account signup. DNS confirms domain mail routing only; it does not claim that a particular mailbox exists.
2. A six-digit code is sent by the existing SMTP email service. Its Argon2 hash, attempt count, timestamps, and email are stored in `email_verifications`.
3. `POST /api/v1/auth/email-otp/verify` validates the code and returns a random grant. The code is erased on success; only an HMAC hash of the grant is stored, with a ten-minute expiry.
4. Public member self-registration at `POST /api/v1/auth/register` is disabled. Member accounts and private profiles are created by a Super Administrator using a permanent password and unique User ID.
5. `POST /api/v1/events/{slug}/register` requires a verified grant for the same email and consumes it on successful submission. Membership applications do not require email-code verification and are submitted directly with server-side email syntax validation and rate limiting. Contact messages also do not require OTP verification.

Codes expire in five minutes, can be resent after 60 seconds, and allow five incorrect attempts. Verification requests and submissions are rate limited by IP/email; IP and email rate limits use Redis in production. Login and password-reset endpoints retain generic responses to prevent account enumeration. Only successful code delivery and entry demonstrate inbox access; membership applications do not assert mailbox ownership.

## Setup and migration

Install the updated backend dependencies and apply the Alembic migration:

```powershell
python -m pip install -r backend/requirements.lock
python -m alembic -c backend/alembic.ini upgrade head
```

For the existing Docker Compose deployment, copy `.env.example` to the ignored production env file, set the SMTP values, and redeploy with `docker compose --env-file .env.production up --build -d`. The API container runs `alembic upgrade head` before starting.

Set `SMTP_HOST`, `SMTP_PORT` (587 with STARTTLS or 465 with implicit TLS), `SMTP_USERNAME`, `SMTP_PASSWORD`, and `EMAIL_FROM` in the server environment. SMTP is required for event-registration verification, optional Super Administrator recovery links, and other email notifications. Lower-role accounts cannot self-request a reset or change their password. Keep credentials out of source control. Configure a real HTTPS public URL and the existing production Redis settings; production startup already requires Redis for distributed rate limits and HTTPS-secure cookies.

## Validation

Run the backend suite with `python -m pytest backend/tests -q` and build the frontend with `npm run build` from `frontend/`. OTP request tests should mock DNS and SMTP; an end-to-end staging check needs a real test mailbox and the deployed SMTP service.

## Files

- `backend/app/email_validation.py`: syntax, DNS, and disposable-domain validation.
- `backend/app/models.py`, `backend/migrations/versions/0011_email_otp_verification.py`: persistent verification records and indexes.
- `backend/app/main.py`, `backend/app/schemas.py`: verification API and registration enforcement.
- `backend/app/email_service.py`: OTP email delivery through configured SMTP.
- `frontend/src/App.tsx`: event registration code controls and the Super Administrator-managed Member sign-in/profile portal.
- `backend/requirements.txt`, `backend/requirements.lock`, `.env.example`, `.env.local.example`: dependencies and SMTP configuration examples.
- `backend/tests/test_api.py`: registration, OTP, domain validation, and migration coverage.
