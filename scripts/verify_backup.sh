#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

if [[ $# -ne 1 ]]; then
    printf 'Usage: AGE_IDENTITY_FILE=/protected/path/identity.txt bash scripts/verify_backup.sh <archive.dump.age>\n' >&2
    exit 2
fi
: "${AGE_IDENTITY_FILE:?Set AGE_IDENTITY_FILE to the protected age identity file}"
archive_path="$1"
[[ -f "$archive_path" ]] || { printf 'Backup archive does not exist\n' >&2; exit 1; }
[[ -r "$AGE_IDENTITY_FILE" ]] || { printf 'AGE_IDENTITY_FILE is not readable\n' >&2; exit 1; }
for command_name in age pg_restore sha256sum awk; do
    command -v "$command_name" >/dev/null 2>&1 || {
        printf 'Required command is unavailable: %s\n' "$command_name" >&2
        exit 1
    }
done

archive_name="$(basename -- "$archive_path")"
checksum_file="$archive_path.sha256"
[[ -f "$checksum_file" ]] || { printf 'Backup checksum sidecar is missing\n' >&2; exit 1; }
expected_hash="$(awk 'NR == 1 {print $1}' "$checksum_file")"
actual_hash="$(sha256sum -- "$archive_path" | awk '{print $1}')"
[[ "$expected_hash" =~ ^[[:xdigit:]]{64}$ && "$expected_hash" == "$actual_hash" ]] || {
    printf 'Backup checksum verification failed\n' >&2
    exit 1
}

work_dir="$(mktemp -d "${TMPDIR:-/tmp}/ccrc-ebs-verify.XXXXXX")"
trap 'rm -rf -- "$work_dir"' EXIT
plain_dump="$work_dir/$(basename -- "$archive_name" .age)"
age --decrypt --identity "$AGE_IDENTITY_FILE" --output "$plain_dump" "$archive_path"
pg_restore --list "$plain_dump" >/dev/null
printf 'Checksum, decryption, and PostgreSQL archive structure verified: %s\n' "$archive_name"