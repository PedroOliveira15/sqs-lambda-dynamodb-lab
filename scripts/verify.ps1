#Requires -Version 7.4
param([switch]$PackageOnly)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$project = 'ingest-lab-' + [guid]::NewGuid().ToString('N')
$compose = @('compose', '--project-name', $project, '--file', 'compose.yaml')
$started = $false
try {
    docker build --target artifact --output type=local,dest=build .
    if (-not (Test-Path -LiteralPath 'build/ingest.zip' -PathType Leaf)) { throw 'Missing Lambda archive.' }
    Write-Host 'Lambda ZIP SHA-256' (Get-FileHash -LiteralPath 'build/ingest.zip').Hash
    if (-not $PackageOnly) {
        docker @compose config --quiet
        $started = $true
        docker @compose run --rm -T ingest-check
    }
} finally {
    try {
        if ($started) { docker @compose down --volumes --timeout 10 }
    } finally {
        Pop-Location
    }
}
