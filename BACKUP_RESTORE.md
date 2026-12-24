# Database and media backup and restore

The Compose PostgreSQL database stores submissions and administrator records in the `postgres_data` named volume. Uploaded gallery images are stored separately in `media_data`; back up both the database and uploaded files. Volume snapshots are not a substitute for a tested restore.

## Backup (PowerShell)

```powershell
New-Item -ItemType Directory -Force .\backups
docker compose exec -T database pg_dump --format=custom -U ccrc_ebs -d ccrc_ebs -f /tmp/ccrc_ebs.dump
docker compose cp database:/tmp/ccrc_ebs.dump .\backups\ccrc_ebs.dump
docker compose exec -T api tar -C /var/lib -czf /tmp/ccrc-media.tar.gz ccrc-media
docker compose cp api:/tmp/ccrc-media.tar.gz .\backups\ccrc-media.tar.gz
```

Protect the backup as sensitive personal data, encrypt it at rest and in transit, restrict access, and apply an approved retention schedule. Do not commit the backup to source control.

Keep `SECRET_KEY` in a separately protected secrets-manager backup; do not put it inside the database/media archive. Restore the same value with the database because it validates keyed tokens; test secret recovery alongside database/media restore.

## Restore

Restoring replaces existing database content. Confirm the target and obtain approval before proceeding. Keep a separate backup of the current target first.

```powershell
docker compose cp .\backups\ccrc_ebs.dump database:/tmp/ccrc_ebs.dump
docker compose exec -T database pg_restore --clean --if-exists --no-owner -U ccrc_ebs -d ccrc_ebs /tmp/ccrc_ebs.dump
docker compose cp .\backups\ccrc-media.tar.gz api:/tmp/ccrc-media.tar.gz
docker compose exec -T api tar -C /var/lib -xzf /tmp/ccrc-media.tar.gz
```

After restoration, check service health, the Alembic schema revision, application/contact counts, standard staff password login, and existing event/member records in a restricted environment. Historical authentication tables may remain in the database but are not used by current application flows. The project does not automate backups or test restores; configure and verify a scheduled process before deployment.