#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

if [[ $# -ne 1 ]]; then
    printf 'Usage: MEDIA_RESTORE_TARGET=<new-empty-directory> MEDIA_RESTORE_CONFIRM_TARGET=<same-path> AGE_IDENTITY_FILE=<protected-file> bash scripts/restore_media.sh <archive.tar.gz.age>\n' >&2
    exit 2
fi
: "${AGE_IDENTITY_FILE:?Set AGE_IDENTITY_FILE to the protected age identity file}"
: "${MEDIA_RESTORE_TARGET:?Set MEDIA_RESTORE_TARGET to a new empty directory}"
: "${MEDIA_RESTORE_CONFIRM_TARGET:?Set MEDIA_RESTORE_CONFIRM_TARGET to the exact restore target}"
archive_path="$1"
[[ "$MEDIA_RESTORE_TARGET" == "$MEDIA_RESTORE_CONFIRM_TARGET" ]] || {
    printf 'MEDIA_RESTORE_CONFIRM_TARGET must exactly match MEDIA_RESTORE_TARGET\n' >&2
    exit 1
}
case "$MEDIA_RESTORE_TARGET" in
    ""|"/"|"."|"..") printf 'Refusing unsafe media restore target\n' >&2; exit 1 ;;
esac
if [[ -n "${MEDIA_DIRECTORY:-}" && -d "$MEDIA_DIRECTORY" ]]; then
    source_media="$(cd -- "$MEDIA_DIRECTORY" && pwd -P)"
    target_media="$(mkdir -p -- "$MEDIA_RESTORE_TARGET" && cd -- "$MEDIA_RESTORE_TARGET" && pwd -P)"
    [[ "$source_media" != "$target_media" ]] || {
        printf 'Restore target must not be the configured live media directory\n' >&2
        exit 1
    }
else
    mkdir -p -- "$MEDIA_RESTORE_TARGET"
    target_media="$(cd -- "$MEDIA_RESTORE_TARGET" && pwd -P)"
fi
[[ -z "$(find "$target_media" -mindepth 1 -maxdepth 1 -print -quit)" ]] || {
    printf 'Media restore target must be empty; no files were changed\n' >&2
    exit 1
}
[[ -r "$AGE_IDENTITY_FILE" ]] || { printf 'AGE_IDENTITY_FILE is not readable\n' >&2; exit 1; }
[[ -f "$archive_path" ]] || { printf 'Media backup archive does not exist\n' >&2; exit 1; }
command -v age >/dev/null 2>&1 || { printf 'age is required\n' >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { printf 'python3 is required\n' >&2; exit 1; }

bash "$(dirname -- "$0")/verify_media_backup.sh" "$archive_path"
work_dir="$(mktemp -d "${TMPDIR:-/tmp}/ccrc-media-restore.XXXXXX")"
trap 'rm -rf -- "$work_dir"' EXIT
plain_archive="$work_dir/restore.tar.gz"
age --decrypt --identity "$AGE_IDENTITY_FILE" --output "$plain_archive" "$archive_path"
python3 "$(dirname -- "$0")/safe_extract_media.py" "$plain_archive" --extract-to "$target_media"
printf 'Media restore completed to the separate, explicitly confirmed target: %s\n' "$target_media"