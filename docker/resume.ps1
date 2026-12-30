# Use the original local credentials, named volumes and images after a directory move.
[CmdletBinding()]
param([switch]$CheckOnly)

$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    foreach ($file in '.env', 'compose.yaml', 'docker/realm.json') {
        if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Restore the original $file before resuming." }
    }
    foreach ($key in 'PG_PASSWORD','KC_DB_PASSWORD','STATION_SECRET','STATION_PASSWORD','MEMBER_PASSWORD') {
        if (!(Select-String -LiteralPath .env -Pattern "^$key=\S+" -Quiet)) { throw "Missing $key in the original .env" }
        if (Test-Path -LiteralPath "Env:$key") { throw "Unset the shell override for $key before resuming." }
    }
    $compose = @('compose', '-p', 'verdure-station', '-f', 'compose.yaml', '--env-file', '.env')
    docker @compose config --quiet
    if ($LASTEXITCODE) { throw 'Check compose.yaml and .env.' }
    $volumes = docker volume ls --format '{{.Name}}'
    if ($LASTEXITCODE) { throw 'Check the Docker engine and context.' }
    foreach ($name in 'verdure-station_pg','verdure-station_authpg','verdure-station_media') {
        if ($name -notin $volumes) { throw "Missing $name. Check the original Docker context before starting." }
    }
    $images = docker @compose config --images
    if ($LASTEXITCODE) { throw 'Cannot determine the required images.' }
    foreach ($image in $images) {
        docker image inspect --format '{{.Id}}' $image | Out-Null
        if ($LASTEXITCODE) { throw "Missing $image. Verify the Docker context or rebuild the local image." }
    }
    Write-Host 'Local Compose configuration, three volume names and images found.'
    if ($CheckOnly) { return }
    docker @compose up -d --no-build --pull never
    if ($LASTEXITCODE) { throw 'Failed to resume the local stack.' }
    docker @compose ps
} finally { Pop-Location }
