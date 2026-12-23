# Render deployment

The included `render.yaml` provisions a single-origin application on Render: the existing FastAPI service serves the website, admin pages, and API; Render terminates HTTPS; PostgreSQL stores application records; Key Value provides Redis-compatible distributed rate limiting; and a separate worker processes queued email jobs. The API container runs Alembic migrations before starting. This keeps the existing Compose/Nginx deployment unchanged while offering Render's provider-managed `onrender.com` URL.

## Production and cost caveat

The blueprint deliberately selects non-free compute and storage plans. Render's free web services sleep, free PostgreSQL expires after 30 days, and free Key Value has no persistence; Render documents these free services as unsuitable for production. The blueprint's paid database, persistent media disk, and cache are required for durable production behavior. Check [Render pricing](https://render.com/pricing), [free service limits](https://render.com/docs/free), and current plan availability before creating resources; prices and plan names can change.

## Deploy

1. Push this repository to a Git provider account that Render can access, then sign in to Render and create a Blueprint from that repository using the root `render.yaml`.
2. Before applying the Blueprint, verify the `ccrc-ebs` service subdomain is available. If Render assigns a different public hostname, set both `ALLOWED_HOSTS` and `PUBLIC_BASE_URL` on the web service to that exact hostname (`https://<service>.onrender.com`) before the first deployment.
3. Before deploying the web service, create the restricted database roles using the provider's administrative database connection. From the repository root, connect with `psql` (do not put the database owner password in shell history), then enter the following in the interactive `psql` session:

   ```text
   \prompt -s 'Runtime role password: ' app_password
   \prompt -s 'Migration role password: ' migration_password
   \i infrastructure/postgres/application-roles.sql
   ```

   Use distinct, URL-safe random hex passwords. The SQL script creates/updates `ccrc_app` and `ccrc_migrator`, assigns schema ownership to the migration role, and grants the runtime role table DML only; it does not delete database rows. In Render, set the web service's `DATABASE_URL` to the internal `ccrc_app` URL and `MIGRATION_DATABASE_URL` to the internal `ccrc_migrator` URL; set the worker's `DATABASE_URL` to the same restricted runtime URL. Do not use the provider owner URL as either application runtime URL. The Blueprint marks these values as manual secrets and production startup refuses to run migrations without the migration URL.
4. Enter a stable generated `MFA_ENCRYPTION_KEY` when Render requests this backend-only secret. Generate it with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and keep it in the organization's secret manager; losing or changing it prevents decrypting enrolled authenticator secrets. Never configure this key in Vercel/Netlify frontend variables.
5. Enter real SMTP values when Render requests the `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL` values if public verification, password recovery, or notifications are required. Staff sign-in requires User ID/password plus authenticator or recovery code, but does not depend on SMTP.
6. Review the generated `SECRET_KEY` and retain it alongside `MFA_ENCRYPTION_KEY` in a secure password manager. Do not regenerate either without coordinating session invalidation or MFA secret re-encryption.
7. Apply the Blueprint. Confirm the web service passes `/api/v1/health/ready`, the worker is running, and the database/cache services are healthy. Create the first administrator through the documented `backend.app.create_admin` command in the web service's Shell, then verify sign-in, authenticator enrollment, saved recovery codes, and re-login with TOTP.
8. Enroll a second Super Administrator and store both accounts' recovery codes separately. The dashboard can reset another enrolled staff account and revoke its sessions; a sole Super Administrator who loses both factors has no in-app self-reset.
9. Upload a small test image and verify it remains present after an application redeploy, then configure and test provider PostgreSQL backups and independent encrypted off-site copies of both the database and media disk. The Blueprint does not claim that off-site backups or a restore drill have been configured.
10. Verify the public `https://<service>.onrender.com` homepage, `/admin/`, `/api/v1/health/live`, and `/api/v1/health/ready`. Test password-plus-MFA login, any configured email delivery, database writes, and media uploads before directing real users to the service.

Render supplies a trusted HTTPS public URL without a purchased domain or DNS setup. `FORWARDED_ALLOW_IPS=*` is set only for this provider deployment so Uvicorn can read Render's edge-proxy HTTPS headers; keep the API behind Render's proxy and do not copy this setting to an independently exposed server. The Compose deployment continues to trust only its configured Nginx proxy address.

## Operational limits and rollback

- The persistent media disk is attached to one web instance, so do not scale this service horizontally without migrating media to shared object storage. The configured disk size and application storage cap are both 10 GiB.
- PostgreSQL/Redis service availability, database-role provisioning, restore procedures, SMTP delivery, and the Render HTTPS edge must be tested in the account after provisioning; this repository cannot verify account-specific resources without Render credentials.
- For an application rollback, use Render's previous successful deploy after checking that its code supports the current Alembic schema. Migrations are forward-only; do not roll back a database migration or restore over live data without a reviewed backup and maintenance window.
- Configure Render's PostgreSQL backup retention and alerting according to the current plan, plus a separate encrypted off-site backup and media backup. The local PowerShell backup scripts are for the existing Docker Compose host and are not an automatic Render backup service.

## Manual secrets still required

Render account/Git authorization, `MFA_ENCRYPTION_KEY`, restricted database URLs, SMTP credentials and sender verification, initial administrator credentials, and backup-storage credentials must be supplied by the deployment owner. No credentials or production data are included in this repository or Blueprint.