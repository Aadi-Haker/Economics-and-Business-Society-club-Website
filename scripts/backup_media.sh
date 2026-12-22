#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

: "${MEDIA_DIRECTORY:?Set MEDIA_DIRECTORY to the persistent uploads directory}"
: "${AGE_RECIPIENT:?Set AGE_RECIPIENT to the off-site backup encryption recipient}"
: "${OFFSITE_S3_URI:?Set OFFSITE_S3_URI to a private s3://bucket/prefix destination}"

BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
[[ -d "$MEDIA_DIRECTORY" ]] || { printf 'MEDIA_DIRECTORY does not exist\n' >&2; exit 1; }
[[ "$OFFSITE_S3_URI" == s3://* ]] || { printf 'OFFSITE_S3_URI must use the s3:// scheme\n' >&2; exit 1; }
[[ "$RETENTION_DAYS" =~ ^[1-9][0-9]*$ ]] || { printf 'RETENTION_DAYS must be a positive integer\n' >&2; exit 1; }
for command_name in tar age aws sha256sum python3; do
    command -v "$command_name" >/dev/null 2>&1 || {
        printf 'Required command is unavailable: %s\n' "$command_name" >&2
        exit 1
    }
done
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
work_dir="$(mktemp -d "${TMPDIR:-/tmp}/ccrc-media-backup.XXXXXX")"
trap 'rm -rf -- "$work_dir"' EXIT
stamp="$(date -u +%Y%m%dT%H%M%SZ)-$$"
filename="ccrc-media-${stamp}.tar.gz.age"
plain_archive="$work_dir/ccrc-media-${stamp}.tar.gz"
encrypted_archive="$work_dir/$filename"
archive_path="$BACKUP_DIR/$filename"

tar --create --gzip --file="$plain_archive" --directory="$MEDIA_DIRECTORY" \
    --exclude='./.media-storage.lock' .
python3 "$(dirname -- "$0")/safe_extract_media.py" "$plain_archive"
age --recipient "$AGE_RECIPIENT" --output "$encrypted_archive" "$plain_archive"
mv -- "$encrypted_archive" "$archive_path"
(cd -- "$BACKUP_DIR" && sha256sum -- "$filename" > "$filename.sha256")

aws s3 cp --only-show-errors "$archive_path" "$remote_base/$filename"
aws s3 cp --only-show-errors "$archive_path.sha256" "$remote_base/$filename.sha256"
remote_key="${key_prefix:+$key_prefix/}$filename"
aws s3api head-object --bucket "$bucket" --key "$remote_key" >/dev/null

find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type f \
    \( -name 'ccrc-media-*.tar.gz.age' -o -name 'ccrc-media-*.tar.gz.age.sha256' \) \
    -mtime "+$RETENTION_DAYS" -delete
printf 'Encrypted media backup completed and uploaded: %s\n' "$filename"