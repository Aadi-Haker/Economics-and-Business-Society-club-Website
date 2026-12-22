#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

: "${PGHOST:?Set PGHOST for the PostgreSQL server}"
: "${PGDATABASE:?Set PGDATABASE for the database to back up}"
: "${PGUSER:?Set PGUSER for the restricted backup role}"
: "${PGPASSFILE:?Set PGPASSFILE to a protected PostgreSQL password file}"
: "${AGE_RECIPIENT:?Set AGE_RECIPIENT to the off-site backup encryption recipient}"
: "${OFFSITE_S3_URI:?Set OFFSITE_S3_URI to a private s3://bucket/prefix destination}"

PGPORT="${PGPORT:-5432}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"

for command_name in pg_dump pg_restore age aws sha256sum; do
    command -v "$command_name" >/dev/null 2>&1 || {
        printf 'Required command is unavailable: %s\n' "$command_name" >&2
        exit 1
    }
done
[[ -r "$PGPASSFILE" ]] || { printf 'PGPASSFILE is not readable\n' >&2; exit 1; }
[[ "$RETENTION_DAYS" =~ ^[1-9][0-9]*$ ]] || { printf 'RETENTION_DAYS must be a positive integer\n' >&2; exit 1; }
[[ "$OFFSITE_S3_URI" == s3://* ]] || { printf 'OFFSITE_S3_URI must use the s3:// scheme\n' >&2; exit 1; }
case "$BACKUP_DIR" in
    ""|"/"|"."|"..") printf 'BACKUP_DIR must name a dedicated backup directory\n' >&2; exit 1 ;;
esac
remote_base="${OFFSITE_S3_URI%/}"
s3_path="${remote_base#s3://}"
bucket="${s3_path%%/*}"
key_prefix=""
if [[ "$s3_path" == */* ]]; then key_prefix="${s3_path#*/}"; fi
[[ -n "$bucket" ]] || { printf 'OFFSITE_S3_URI must include a bucket name\n' >&2; exit 1; }

mkdir -p -- "$BACKUP_DIR"
work_dir="$(mktemp -d "${TMPDIR:-/tmp}/ccrc-ebs-backup.XXXXXX")"
trap 'rm -rf -- "$work_dir"' EXIT
stamp="$(date -u +%Y%m%dT%H%M%SZ)-$$"
filename="ccrc-ebs-${stamp}.dump.age"
plain_dump="$work_dir/ccrc-ebs-${stamp}.dump"
encrypted_dump="$work_dir/$filename"
archive_path="$BACKUP_DIR/$filename"

pg_dump --no-password --host="$PGHOST" --port="$PGPORT" --username="$PGUSER" \
    --dbname="$PGDATABASE" --format=custom --compress=9 --no-owner --file="$plain_dump"
pg_restore --list "$plain_dump" >/dev/null
age --recipient "$AGE_RECIPIENT" --output "$encrypted_dump" "$plain_dump"
mv -- "$encrypted_dump" "$archive_path"
(cd -- "$BACKUP_DIR" && sha256sum -- "$filename" > "$filename.sha256")

aws s3 cp --only-show-errors "$archive_path" "$remote_base/$filename"
aws s3 cp --only-show-errors "$archive_path.sha256" "$remote_base/$filename.sha256"

remote_key="${key_prefix:+$key_prefix/}$filename"
aws s3api head-object --bucket "$bucket" --key "$remote_key" >/dev/null

find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type f \
    \( -name 'ccrc-ebs-*.dump.age' -o -name 'ccrc-ebs-*.dump.age.sha256' \) \
    -mtime "+$RETENTION_DAYS" -delete
printf 'Encrypted database backup completed and uploaded: %s\n' "$filename"