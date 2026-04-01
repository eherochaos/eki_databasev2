$ErrorActionPreference = "Stop"

$scriptPath = $PSCommandPath
if (-not $scriptPath) {
    $scriptPath = $MyInvocation.MyCommand.Path
}
if (-not $scriptPath) {
    throw "Cannot resolve start-api.ps1 path."
}

$scriptDir = Split-Path -Parent $scriptPath
$repoRoot = Split-Path -Parent $scriptDir
$requirementsPath = Join-Path $repoRoot "apps\api\requirements.txt"

function Test-PythonModule {
    param(
        [Parameter(Mandatory = $true)]
        [string]$ModuleName
    )

    python -c "import $ModuleName" *> $null
    return $LASTEXITCODE -eq 0
}

try {
    Set-Location $repoRoot

    $missingModules = @()
    foreach ($moduleName in @("fastapi", "uvicorn", "json5")) {
        if (-not (Test-PythonModule -ModuleName $moduleName)) {
            $missingModules += $moduleName
        }
    }

    if ($missingModules.Count -gt 0) {
        Write-Host "Installing backend requirements..." -ForegroundColor Cyan
        python -m pip install -r $requirementsPath
    }

    Write-Host "Starting API on http://127.0.0.1:8000" -ForegroundColor Green
    python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
}
catch {
    Write-Host ""
    Write-Host "API startup failed. Please send this error back to Codex." -ForegroundColor Red
    Write-Host $_ -ForegroundColor Red
}
finally {
    Write-Host ""
    Read-Host "Press Enter to close the API window"
}
