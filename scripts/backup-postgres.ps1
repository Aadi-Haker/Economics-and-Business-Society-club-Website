param(
    [string]$OutputDirectory = "./backups",
    [int]$RetentionDays = 30,
    [string]$EncryptionRecipient = ""
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force $OutputDirectory | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$file = Join-Path $OutputDirectory "ccrc-ebs-$stamp.sql.gz"
docker compose exec -T database pg_dump -U ccrc_ebs -d ccrc_ebs --format=plain --no-owner | gzip -c > $file
if ($LASTEXITCODE -ne 0) { throw "PostgreSQL dump failed" }
if ($EncryptionRecipient) {
    if (-not (Get-Command gpg -ErrorAction SilentlyContinue)) { throw "GPG is required for encrypted backups" }
    gpg --batch --yes --trust-model always --recipient $EncryptionRecipient --encrypt --output "$file.gpg" $file
    if ($LASTEXITCODE -ne 0) { throw "Backup encryption failed" }
    Remove-Item $file -Force
    $file = "$file.gpg"
}
Get-ChildItem $OutputDirectory -Filter "ccrc-ebs-*.sql.gz" |
    Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$RetentionDays) } |
    Remove-Item -Force
Get-FileHash $file -Algorithm SHA256 | Out-File "$file.sha256"
Write-Output $file
