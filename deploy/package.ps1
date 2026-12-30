param([Parameter(Mandatory)][ValidatePattern('^[a-z0-9][a-z0-9.-]{0,60}$')][string]$Tag)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $out = "artifacts/station-$Tag"
    if (Test-Path $out) { throw "Choose a fresh tag to avoid stale files" }
    dotnet publish Web/Web.csproj -c Release -r linux-x64 --self-contained false -p:UseAppHost=false -o $out
    $runtime = (Get-Content docker/Dockerfile -Raw) -replace '(?s)^.*?(?=FROM mcr.microsoft.com/dotnet/aspnet:)', ''
    if (-not $runtime.StartsWith('FROM mcr.microsoft.com/dotnet/aspnet:') -or -not $runtime.Contains('COPY --from=build /out/ ./')) { throw 'Check Dockerfile runtime stage' }
    $runtime.Replace('COPY --from=build /out/ ./','COPY . ./') | docker build --platform linux/amd64 -t "verdure-maker-station:$Tag" -f - $out
    docker save -o "$out.tar" "verdure-maker-station:$Tag"
    Get-FileHash "$out.tar" | Format-List
} finally { Pop-Location }
