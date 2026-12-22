# Backup and Restore

## PostgreSQL backup

```powershell
.\scripts\backup-postgres.ps1 -OutputDirectory .\backups -RetentionDays 30
```

The PowerShell script creates a gzip SQL archive and SHA-256 checksum for local Compose use. Use `-EncryptionRecipient <GPG-ID>` to create a GPG-encrypted archive when GPG is available. For managed PostgreSQL with required off-site encryption, use the Bash workflow below; neither workflow has been run against production data.

## PostgreSQL restore

Stop application writes, restore only to a non-production copy first, then run:

```powershell
.\scripts\restore-postgres.ps1 -Archive .\backups\ccrc-ebs-YYYYMMDD-HHmmss.sql.gz
docker compose exec api python -m alembic -c backend/alembic.ini upgrade head
```

For encrypted archives, add `-Decrypt`.

Verify record counts and audit-chain integrity after restoration.

## Encrypted media backup and restore

The media workflow requires the same private S3-compatible destination and age key custody as the database workflow, plus Python 3.12 or newer for safe archive validation/extraction. Pause application media writes or take a consistent provider/filesystem snapshot before running it; the tar archive excludes the runtime `.media-storage.lock` file. Restore always targets a separately confirmed empty directory, rejects symlinks/special files/duplicate or unsafe archive paths, and never overwrites the configured live media directory.

```sh
export MEDIA_DIRECTORY='/var/lib/ccrc-media'
bash scripts/backup_media.sh
export AGE_IDENTITY_FILE='/run/secrets/age-identity'
bash scripts/verify_media_backup.sh '/var/backups/ccrc-ebs/<archive>.tar.gz.age'
export MEDIA_RESTORE_TARGET='/var/lib/ccrc-media-restore-test'
export MEDIA_RESTORE_CONFIRM_TARGET='/var/lib/ccrc-media-restore-test'
bash scripts/restore_media.sh '/var/backups/ccrc-ebs/<archive>.tar.gz.age'
```

Review restored files, ownership and checksums, then point a staging application at the restored directory and test representative gallery URLs before any production switch. No live media snapshot/restore was executed here.

## Encrypted off-site PostgreSQL backup (Linux worker host)

The PowerShell scripts above are for local Docker Compose. For a managed PostgreSQL service, the Bash backup scripts use PostgreSQL's standard `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, and protected `PGPASSFILE` settings; the password is not passed as a command-line argument. Install PostgreSQL client tools, `age`, AWS CLI, GNU coreutils, and GNU find. Configure a dedicated private S3-compatible bucket, server-side retention/lifecycle policy, AWS credentials using the provider's secret manager/instance role, `AGE_RECIPIENT` (public key only), and `OFFSITE_S3_URI` (bucket/prefix only). The script requires the off-site destination, encrypts the custom-format dump before writing it to `BACKUP_DIR`, checks the remote object exists, and applies local retention only after successful upload.

```sh
export PGHOST='managed-postgres-host'
export PGPORT='5432'
export PGDATABASE='ccrc_ebs'
export PGUSER='restricted-backup-role'
export PGPASSFILE='/run/secrets/pgpass'
export AGE_RECIPIENT='age1...public-recipient'
export OFFSITE_S3_URI='s3://private-backups/ccrc-ebs'
export BACKUP_DIR='/var/backups/ccrc-ebs'
bash scripts/backup_database.sh
```

Store the age private identity separately (not in the repository or same bucket), then verify the archive and restore it only into a separately provisioned, empty test database:

```sh
export AGE_IDENTITY_FILE='/run/secrets/age-identity'
export PGDATABASE='ccrc_ebs'
bash scripts/verify_backup.sh '/var/backups/ccrc-ebs/<archive>.dump.age'
export RESTORE_TARGET_DATABASE='ccrc_ebs_restore_test'
export RESTORE_CONFIRM_DATABASE='ccrc_ebs_restore_test'
bash scripts/restore_database.sh '/var/backups/ccrc-ebs/<archive>.dump.age'
```

Schedule `backup_database.sh` from a managed scheduler or systemd timer with credentials mounted as restricted secret files/environment. Alert on non-zero exit, missing expected daily objects, checksum/decryption failures, storage exhaustion, and failed test restores. Configure S3 lifecycle/immutability and bucket access separately; upload success alone is not proof of disaster recovery. No database service was available here, so backup creation, off-site upload, decryption, and restore remain unexecuted. Media backups still require a tested provider snapshot/object-storage procedure and are not included in the database archive.
