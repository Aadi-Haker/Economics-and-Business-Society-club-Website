param(
    [Parameter(Mandatory = $true)][string]$Archive,
    [switch]$Decrypt
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $Archive)) { throw "Backup archive not found: $Archive" }
$plainArchive = $Archive
if ($Decrypt) {
    if (-not (Get-Command gpg -ErrorAction SilentlyContinue)) { throw "GPG is required to decrypt backups" }
    $plainArchive = [System.IO.Path]::GetTempFileName()
    gpg --batch --yes --decrypt --output $plainArchive $Archive
    if ($LASTEXITCODE -ne 0) { throw "Backup decryption failed" }
}
gzip -t $plainArchive
if ($LASTEXITCODE -ne 0) { throw "Backup gzip integrity check failed" }
gzip -dc $plainArchive | docker compose exec -T database psql -U ccrc_ebs -d ccrc_ebs
if ($LASTEXITCODE -ne 0) { throw "PostgreSQL restore failed" }
