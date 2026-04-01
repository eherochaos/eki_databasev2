$ErrorActionPreference = "Stop"

$scriptPath = $PSCommandPath
if (-not $scriptPath) {
    $scriptPath = $MyInvocation.MyCommand.Path
}
if (-not $scriptPath) {
    throw "Cannot resolve start-dev.ps1 path."
}

$scriptDir = Split-Path -Parent $scriptPath
$repoRoot = Split-Path -Parent $scriptDir
$webRoot = Join-Path $repoRoot "apps\web"
$requirementsPath = Join-Path $repoRoot "apps\api\requirements.txt"
$logDir = Join-Path $repoRoot "data\logs"
$apiLogPath = Join-Path $logDir "api-dev.log"
$webLogPath = Join-Path $logDir "web-dev.log"
$webUrl = "http://127.0.0.1:5173"
$apiHealthUrl = "http://127.0.0.1:8000/api/healthz"
$startedProcesses = New-Object System.Collections.Generic.List[System.Diagnostics.Process]

function Test-PortListening {
    param(
        [Parameter(Mandatory = $true)]
        [int]$Port
    )

    $listeningConnection = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    return $null -ne $listeningConnection
}

function Test-PythonModule {
    param(
        [Parameter(Mandatory = $true)]
        [string]$ModuleName
    )

    python -c "import $ModuleName" *> $null
    return $LASTEXITCODE -eq 0
}

function Ensure-BackendRequirements {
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
}

function Ensure-FrontendDependencies {
    $nodeModulesPath = Join-Path $webRoot "node_modules"
    if (-not (Test-Path $nodeModulesPath)) {
        Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
        Set-Location $webRoot
        npm install
        Set-Location $repoRoot
    }
}

function Wait-UrlReady {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Url,
        [Parameter(Mandatory = $true)]
        [int]$TimeoutSeconds
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 | Out-Null
            return $true
        }
        catch {
            Start-Sleep -Milliseconds 800
        }
    }

    return $false
}

function Get-ProcessTreeIds {
    param(
        [Parameter(Mandatory = $true)]
        [int]$RootId
    )

    $ids = New-Object System.Collections.Generic.List[int]
    $ids.Add($RootId) | Out-Null

    $children = Get-CimInstance Win32_Process -Filter "ParentProcessId = $RootId" -ErrorAction SilentlyContinue
    foreach ($child in $children) {
        foreach ($childId in (Get-ProcessTreeIds -RootId $child.ProcessId)) {
            $ids.Add($childId) | Out-Null
        }
    }

    return $ids
}

function Stop-ProcessTree {
    param(
        [Parameter(Mandatory = $true)]
        [System.Diagnostics.Process]$Process
    )

    if ($Process.HasExited) {
        return
    }

    $processIds = Get-ProcessTreeIds -RootId $Process.Id | Sort-Object -Descending -Unique
    foreach ($processId in $processIds) {
        Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
    }
}

function Start-HiddenPowerShell {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Command
    )

    return Start-Process powershell -ArgumentList @(
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-Command", $Command
    ) -WindowStyle Hidden -WorkingDirectory $repoRoot -PassThru
}

function Show-LogTail {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Label,
        [Parameter(Mandatory = $true)]
        [string]$Path
    )

    if (-not (Test-Path $Path)) {
        return
    }

    Write-Host ""
    Write-Host "$Label log tail:" -ForegroundColor Yellow
    Get-Content -Path $Path -Tail 40
}

try {
    Set-Location $repoRoot
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    if (-not (Test-Path $apiLogPath)) {
        New-Item -ItemType File -Path $apiLogPath -Force | Out-Null
    }
    if (-not (Test-Path $webLogPath)) {
        New-Item -ItemType File -Path $webLogPath -Force | Out-Null
    }

    Ensure-BackendRequirements
    Ensure-FrontendDependencies

    if (-not (Test-PortListening -Port 8000)) {
        Clear-Content -Path $apiLogPath -ErrorAction SilentlyContinue
        $apiCommand = "& { Set-Location '$repoRoot'; python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 *> '$apiLogPath' }"
        $apiProcess = Start-HiddenPowerShell -Command $apiCommand
        $startedProcesses.Add($apiProcess) | Out-Null
        Write-Host "Starting API..." -ForegroundColor Green
    }
    else {
        Write-Host "API already running on 8000." -ForegroundColor Yellow
    }

    if (-not (Wait-UrlReady -Url $apiHealthUrl -TimeoutSeconds 20)) {
        Show-LogTail -Label "API" -Path $apiLogPath
        throw "API did not become ready on 127.0.0.1:8000."
    }
    Write-Host "API ready: $apiHealthUrl" -ForegroundColor Green

    if (-not (Test-PortListening -Port 5173)) {
        Clear-Content -Path $webLogPath -ErrorAction SilentlyContinue
        $webCommand = "& { Set-Location '$webRoot'; npm run dev -- --host 127.0.0.1 *> '$webLogPath' }"
        $webProcess = Start-HiddenPowerShell -Command $webCommand
        $startedProcesses.Add($webProcess) | Out-Null
        Write-Host "Starting web app..." -ForegroundColor Green
    }
    else {
        Write-Host "Web app already running on 5173." -ForegroundColor Yellow
    }

    if (-not (Wait-UrlReady -Url $webUrl -TimeoutSeconds 30)) {
        Show-LogTail -Label "Web" -Path $webLogPath
        throw "Web app did not become ready on 127.0.0.1:5173."
    }
    Write-Host "Web ready: $webUrl" -ForegroundColor Green

    if ($env:EKI_SKIP_BROWSER -ne "1") {
        Start-Process $webUrl
        Write-Host "Opened browser: $webUrl" -ForegroundColor Cyan
    }

    $holdSeconds = 0
    if ([int]::TryParse($env:EKI_HOLD_SECONDS, [ref]$holdSeconds) -and $holdSeconds -gt 0) {
        Write-Host "Auto stop after $holdSeconds second(s)." -ForegroundColor Cyan
        Start-Sleep -Seconds $holdSeconds
    }
    else {
        Write-Host ""
        Read-Host "Press Enter to stop services and close this window"
    }
}
catch {
    Write-Host ""
    Write-Host "Single-window startup failed." -ForegroundColor Red
    Write-Host $_ -ForegroundColor Red

    Show-LogTail -Label "API" -Path $apiLogPath
    Show-LogTail -Label "Web" -Path $webLogPath
}
finally {
    for ($index = $startedProcesses.Count - 1; $index -ge 0; $index--) {
        Stop-ProcessTree -Process $startedProcesses[$index]
    }
}
