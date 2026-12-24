# Disaster Recovery

## Targets

- RPO: 24 hours by default; configure a shorter schedule for active operations.
- RTO: 4 hours for a documented, staffed recovery using available infrastructure.

These targets are deployment objectives, not measured production guarantees until a live restore is executed.

## Recovery sequence

1. Stop application writes and preserve evidence.
2. Restore PostgreSQL from a checksum-verified gzip/GPG archive or age-encrypted custom-format dump into a reviewed target.
3. Restore the `media_data` volume or `MEDIA_DIRECTORY`.
4. Run `alembic upgrade head` and verify `alembic current`.
5. Verify health endpoints, User ID/password login, public content, uploads, notifications, tickets, and audit-chain verification.
6. Resume traffic only after record counts and checksums are reviewed.

## Corruption

Use a copy of the corrupted database and a recent backup for diagnosis. Never restore directly over a primary until a non-production copy passes integrity checks.

## Backup verification

- Verify SHA-256 after PostgreSQL and media backup creation.
- Test gzip integrity with `gzip -t` or use `scripts/verify_backup.sh` for age-encrypted custom-format dumps.
- Restore monthly to an isolated database.
- Store encryption keys outside the repository and backups.
- For a production database, schedule `scripts/backup_database.sh` with a restricted read-only PostgreSQL backup role, `age` encryption, and private off-site S3-compatible storage; run `scripts/verify_backup.sh` and `scripts/restore_database.sh` against a disposable database during recovery drills.
- Back up persistent media independently from PostgreSQL with `scripts/backup_media.sh`; the database backup does not contain uploads. Verify sample media checksums and URLs after restoring to an empty staging directory with `scripts/restore_media.sh`.

The Bash database/media tools are provided but have not been exercised against a real PostgreSQL server, media volume, or external object store. The stated 24-hour RPO and 4-hour RTO are objectives only; do not advertise them as achieved until scheduled backups, alerting, full media restoration, and timed recovery have been tested.
