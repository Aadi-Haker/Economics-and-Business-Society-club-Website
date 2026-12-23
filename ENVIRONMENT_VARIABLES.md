# Environment Variables

## Required production values

- Compose-only: `POSTGRES_PASSWORD` (database owner), `APP_DB_PASSWORD` (restricted runtime role), and `MIGRATION_DB_PASSWORD` (schema migration role). Keep all three unique; local Compose builds separate runtime and migration URLs from the latter two.
- Managed PostgreSQL: set `DATABASE_URL` to the restricted `ccrc_app` role and `MIGRATION_DATABASE_URL` to the schema-owning `ccrc_migrator` role. Production container startup fails if the migration URL is absent; the migration URL is unset before the API process starts.
- `SECRET_KEY`: application signing secret, at least 32 characters.
- `MFA_ENCRYPTION_KEY`: stable Fernet key used to encrypt staff authenticator secrets; generate with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Store as a backend-only secret in Render or the backend host, or in the protected Compose `.env`; never place it in Vercel/Netlify frontend variables. Preserve the same key across restarts and deployments. Losing or rotating it prevents decryption of enrolled factors; do not rotate without an authenticated migration plan.
- `ALLOWED_HOSTS`: comma-separated trusted host names/IP addresses.
- `PUBLIC_BASE_URL`: externally accessible HTTPS base URL in production; local development may use HTTP.
- `REDIS_URL`: shared production rate-limit backend.
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`: required in production for member account-verification links, account recovery links, and email notifications; missing delivery does not block administrator password login. `EMAIL_FROM` remains a compatibility fallback for the sender.

## Optional values

- `COOKIE_SECURE`, `SESSION_HOURS`, `HTTP_PORT`, `BIND_ADDRESS`
- `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT_SECONDS`
- `DB_POOL_RECYCLE_SECONDS`, `DB_CONNECT_TIMEOUT_SECONDS`
- `EMAIL_FROM` (legacy sender fallback), `ADMIN_EMAIL` (legacy notification setting)
- `MEDIA_MAX_STORAGE_BYTES`
- `COMPOSE_NETWORK_SUBNET`, `NGINX_PROXY_IP`
- `METRICS_TOKEN`: production-only bearer token for `/metrics`; without it, the endpoint returns `404`.

## Vercel/Netlify frontend

The supported hosted frontend uses same-origin proxy rewrites to the separately deployed backend, so the existing React `fetch('/api/...')` calls and secure cookies do not need a browser-visible API base URL. Do not add a secret or backend credential to a `VITE_*` setting; Vite variables are public build-time values. Set the actual frontend URL in backend `PUBLIC_BASE_URL` so verification links and same-origin refresh/logout checks use the public site URL. Configure only exact trusted hostnames in `ALLOWED_HOSTS`; keep the backend's verified host as well as the frontend host if required by the provider's proxy behavior. Replace the expected Render target in `vercel.json` or `netlify.toml` if the deployed service's real hostname differs.

## Backup job environment

The off-site backup scripts use `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, and `PGPASSFILE` for database access; `PGPASSFILE` must point to a protected secret file. They also require `AGE_RECIPIENT` (public encryption recipient), `OFFSITE_S3_URI` (private bucket/prefix only), AWS CLI credentials via a managed identity/credential provider, and `BACKUP_DIR`/`RETENTION_DAYS` for local retention. Verification/restore uses `AGE_IDENTITY_FILE` (private key file held outside the repository), and the restore tools require an explicitly confirmed separate database or empty media target. Media backup additionally uses `MEDIA_DIRECTORY`. These are job-specific settings; do not put backup private keys or database passwords in frontend environment variables.

Never commit `.env`, `.env.production`, `.env.staging`, `.envrc`, SMTP passwords, database passwords, private certificates, or backup encryption material. Use `.env.example` and `.env.local.example` only as placeholder templates.
