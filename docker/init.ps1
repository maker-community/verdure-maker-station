$ErrorActionPreference = 'Stop'
$path = Join-Path $PSScriptRoot '../.env'
$keys = 'PG_PASSWORD','STATION_SECRET','STATION_PASSWORD','MEMBER_PASSWORD','KC_DB_PASSWORD'
$missing = foreach ($name in $keys) {
    if ((Test-Path -LiteralPath $path) -and (Select-String -LiteralPath $path -Pattern "^$name=" -Quiet)) {
        if (!(Select-String -LiteralPath $path -Pattern "^$name=\S+" -Quiet)) {
            throw "Empty value for $name. Check the local .env."
        }
    } else { $name }
}
if ($missing) {
    $volumes = docker volume ls --format '{{.Name}}'
    if ($LASTEXITCODE) { throw 'Check Docker before initializing local credentials.' }
    if ($volumes -match '^verdure-station_(pg|authpg|media)$') {
        throw 'Existing Maker Station volumes detected. Restore the original .env and run docker/resume.ps1.'
    }
}
foreach ($name in $missing) {
    $buf = New-Object byte[] 24
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($buf) } finally { $rng.Dispose() }
    Add-Content -LiteralPath $path -Value ("$name=" + [BitConverter]::ToString($buf).Replace('-','')) -Encoding ascii
}
Write-Host 'Local Keycloak users: maker (STATION_PASSWORD), member (MEMBER_PASSWORD). See MakerStation/.env.'
