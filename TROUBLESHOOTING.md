# Troubleshooting

## API does not start

Verify `.env` placeholders are replaced, `ALLOWED_HOSTS` includes the host/IP, and `SECRET_KEY` is at least 32 characters.

## Port 8000 or 8080 is occupied

Set `HTTP_PORT` in `.env`, or start Uvicorn on another local port. Do not reuse an unknown occupied process.

## Migration fails

Stop writes and restore a copy of the database before retrying. Run `alembic current` and `alembic history`, then upgrade one revision at a time. Migration `0026_security_modules` is forward-safe and preserves existing data.

## Docker Desktop unavailable

The stack cannot be built or started until Docker Desktop/Linux engine or a Docker-compatible runtime is available.
