# Production Deployment

The Compose stack runs PostgreSQL 16, Redis 7, FastAPI, the root static website through Nginx, and the background worker. React is used only to build the authenticated admin analytics bundle.

## HTTP and IP deployment

Copy `.env.example` to `.env` and replace placeholders. Set `BIND_ADDRESS` to `127.0.0.1` for a local-only proxy or to `0.0.0.0` for LAN/public binding. The default stack publishes HTTP only; place it behind an existing trusted HTTPS reverse proxy, or add a TLS listener to Nginx.

```powershell
docker compose --env-file .env up -d --build
docker compose exec api python -m alembic -c backend/alembic.ini upgrade head
curl.exe http://127.0.0.1:8080/api/v1/health/live
curl.exe http://127.0.0.1:8080/api/v1/health/ready
```

For a future domain, set `ALLOWED_HOSTS` and `PUBLIC_BASE_URL`, enable HTTPS in the proxy/Nginx, set `COOKIE_SECURE=true`, and retain HSTS only after certificates and redirects are verified.

## Updates

```powershell
docker compose build
docker compose up -d --no-deps api worker nginx
docker compose exec api python -m alembic -c backend/alembic.ini upgrade head
```

Back up PostgreSQL and the `media_data` volume before every update. Roll back the application image only after verifying database compatibility; migrations are forward-safe and must not be reversed without explicit data review.
