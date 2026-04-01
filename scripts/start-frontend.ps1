$ErrorActionPreference = "Stop"

$scriptPath = $PSCommandPath
if (-not $scriptPath) {
    $scriptPath = $MyInvocation.MyCommand.Path
}
if (-not $scriptPath) {
    throw "Cannot resolve start-frontend.ps1 path."
}

$scriptDir = Split-Path -Parent $scriptPath
$repoRoot = Split-Path -Parent $scriptDir
$webRoot = Join-Path $repoRoot "apps\web"
$nodeModulesPath = Join-Path $webRoot "node_modules"

try {
    Set-Location $webRoot

    if (-not (Test-Path $nodeModulesPath)) {
        Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
        npm install
    }

    Write-Host "Starting web app on http://127.0.0.1:5173" -ForegroundColor Green
    npm run dev -- --host 127.0.0.1
}
catch {
    Write-Host ""
    Write-Host "Frontend startup failed. Please send this error back to Codex." -ForegroundColor Red
    Write-Host $_ -ForegroundColor Red
}
finally {
    Write-Host ""
    Read-Host "Press Enter to close the web window"
}
