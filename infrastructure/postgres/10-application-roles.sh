#!/bin/sh
set -eu

: "${APP_DB_PASSWORD:?APP_DB_PASSWORD is required}"
: "${MIGRATION_DB_PASSWORD:?MIGRATION_DB_PASSWORD is required}"

psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set=ON_ERROR_STOP=1 \
    --set=app_password="$APP_DB_PASSWORD" \
    --set=migration_password="$MIGRATION_DB_PASSWORD" \
    --file=/docker-entrypoint-initdb.d/application-roles.sql.template