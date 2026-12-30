$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    & ./docker/init.ps1
    dotnet publish Web/Web.csproj -c Release -r linux-x64 --self-contained -o artifacts/linux
    if ($LASTEXITCODE) { throw 'Publish failed' }
    docker build -f docker/Packaged.Dockerfile -t verdure-maker-station:local artifacts/linux
    if ($LASTEXITCODE) { throw 'Image build failed' }
    docker compose up -d --no-build
    if ($LASTEXITCODE) { throw 'Compose start failed' }
} finally { Pop-Location }
