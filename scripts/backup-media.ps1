param(
    [string]$OutputDirectory = "./backups",
    [int]$RetentionDays = 30
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force $OutputDirectory | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$archive = Join-Path $OutputDirectory "ccrc-media-$stamp.tar.gz"
docker compose exec -T api tar -C /var/lib/ccrc-media -czf - . > $archive
if ($LASTEXITCODE -ne 0) { throw "Media backup failed" }
Get-ChildItem $OutputDirectory -Filter "ccrc-media-*.tar.gz" |
    Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$RetentionDays) } |
    Remove-Item -Force
Get-FileHash $archive -Algorithm SHA256 | Out-File "$archive.sha256"
Write-Output $archive
