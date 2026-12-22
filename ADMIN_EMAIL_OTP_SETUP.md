# Administrator Sign-in and Email Configuration

Administrator sign-in uses the Super Administrator-provided alphanumeric User ID and password. It does not send an email code and does not require a Gmail or other email address. A recovery email is optional and is not used as the login identifier.

SMTP is still used for member account-verification links, password-reset links, and website notifications. Configure these values only when those email features are needed:

- `SMTP_HOST=<SMTP server hostname>`
- `SMTP_PORT=587` or `465`
- `SMTP_USERNAME=<SMTP login>`
- `SMTP_PASSWORD=<SMTP password>`
- `SMTP_FROM_EMAIL=<verified sender address>`

If Gmail is your SMTP provider, use its current SMTP credential requirements; do not use a normal account password where an app password is required. Store SMTP credentials only in `.env.local` or the deployment secret manager.

Example local startup:

```powershell
.\.venv312\Scripts\python.exe -m uvicorn backend.app.main:app --env-file .env.local --host 127.0.0.1 --port 8000
```

All administrator accounts, including Super Administrators, receive a server-side session after successful password verification. The existing session expiry, CSRF, account-status checks, permissions, and audit behavior remain active. Historical administrator email-code records and session fields are retained for database compatibility but are not used by the current application. Configure and test SMTP separately if member verification links, password recovery, or notifications are required.
