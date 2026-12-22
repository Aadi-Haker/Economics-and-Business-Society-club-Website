[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$FrontendUrl,
    [Parameter(Mandatory = $true)][string]$BackendUrl
)

$ErrorActionPreference = 'Stop'

function Get-VerifiedHttpsUri([string]$Value, [string]$Label) {
    $uri = $null
    if (-not [System.Uri]::TryCreate($Value, [System.UriKind]::Absolute, [ref]$uri) -or
        $uri.Scheme -ne 'https' -or -not $uri.Host -or $uri.UserInfo -or
        $uri.AbsolutePath -notin @('', '/') -or $uri.Query -or $uri.Fragment) {
        throw "$Label must be an absolute HTTPS origin without credentials, query, or fragment."
    }
    return $uri.GetLeftPart([System.UriPartial]::Authority).TrimEnd('/')
}

$frontendOrigin = Get-VerifiedHttpsUri $FrontendUrl 'FrontendUrl'
$backendOrigin = Get-VerifiedHttpsUri $BackendUrl 'BackendUrl'

$frontPage = Invoke-WebRequest -Uri "$frontendOrigin/" -MaximumRedirection 5 -TimeoutSec 30
if ($frontPage.StatusCode -ne 200 -or $frontPage.Content -notmatch '<html') {
    throw 'Frontend root did not return an HTML page successfully.'
}
Write-Output 'Frontend HTTPS root: passed'

foreach ($origin in @($backendOrigin, $frontendOrigin)) {
    $healthUri = "$origin/api/v1/health/ready"
    $health = Invoke-RestMethod -Uri $healthUri -Method Get -TimeoutSec 30
    if ($health.data.status -ne 'ok' -or $health.data.database -ne 'ok') {
        throw "Readiness check failed for $origin."
    }
    if ($health.data.cache -ne 'ok') {
        throw "Configured cache readiness was not confirmed for $origin."
    }
    Write-Output "Backend HTTPS readiness via $origin`: passed (database/cache)"
}

Write-Output 'Worker process health, SMTP, authenticated cookie flows, uploads, WebSocket upgrade, backups, and restore require separate authenticated or operational checks.'