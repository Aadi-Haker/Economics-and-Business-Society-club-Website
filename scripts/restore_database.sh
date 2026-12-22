#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

if [[ $# -ne 1 ]]; then
    printf 'Usage: RESTORE_TARGET_DATABASE=<empty-db> RESTORE_CONFIRM_DATABASE=<same-name> AGE_IDENTITY_FILE=<protected-file> bash scripts/restore_database.sh <archive.dump.age>\n' >&2
    exit 2
fi
: "${PGHOST:?Set PGHOST for the PostgreSQL server}"
: "${PGDATABASE:?Set PGDATABASE to the source database name so restore can refuse the source}"
: "${PGUSER:?Set PGUSER for the restricted restore role}"
: "${PGPASSFILE:?Set PGPASSFILE to a protected PostgreSQL password file}"
: "${RESTORE_TARGET_DATABASE:?Set RESTORE_TARGET_DATABASE to an empty disposable database}"
: "${RESTORE_CONFIRM_DATABASE:?Set RESTORE_CONFIRM_DATABASE to the exact target database name}"
: "${AGE_IDENTITY_FILE:?Set AGE_IDENTITY_FILE to the protected age identity file}"
PGPORT="${PGPORT:-5432}"
archive_path="$1"

[[ "$RESTORE_TARGET_DATABASE" == "$RESTORE_CONFIRM_DATABASE" ]] || {
    printf 'RESTORE_CONFIRM_DATABASE must exactly match RESTORE_TARGET_DATABASE\n' >&2
    exit 1
}
if [[ "$RESTORE_TARGET_DATABASE" == "$PGDATABASE" ]]; then
    printf 'Refusing to restore into PGDATABASE; choose a separate disposable target\n' >&2
    exit 1
fi
[[ -r "$PGPASSFILE" ]] || { printf 'PGPASSFILE is not readable\n' >&2; exit 1; }
[[ -r "$AGE_IDENTITY_FILE" ]] || { printf 'AGE_IDENTITY_FILE is not readable\n' >&2; exit 1; }
[[ -f "$archive_path" ]] || { printf 'Backup archive does not exist\n' >&2; exit 1; }
command -v pg_restore >/dev/null 2>&1 || { printf 'pg_restore is required\n' >&2; exit 1; }
command -v age >/dev/null 2>&1 || { printf 'age is required\n' >&2; exit 1; }

bash "$(dirname -- "$0")/verify_backup.sh" "$archive_path"
work_dir="$(mktemp -d "${TMPDIR:-/tmp}/ccrc-ebs-restore.XXXXXX")"
trap 'rm -rf -- "$work_dir"' EXIT
plain_dump="$work_dir/restore.dump"
age --decrypt --identity "$AGE_IDENTITY_FILE" --output "$plain_dump" "$archive_path"
pg_restore --no-password --host="$PGHOST" --port="$PGPORT" --username="$PGUSER" \
    --dbname="$RESTORE_TARGET_DATABASE" --no-owner --exit-on-error --single-transaction "$plain_dump"
printf 'Database restore completed to the explicitly confirmed target: %s\n' "$RESTORE_TARGET_DATABASE"