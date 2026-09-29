<#
.SYNOPSIS
    One-command launcher for the Smart Home AI Energy Grid Optimizer.

.DESCRIPTION
    Prepares and starts both halves of the project:
      1. backend/  - creates .venv, installs requirements.txt, starts uvicorn
                     on http://localhost:8000 (waits for /api/capstone/health)
      2. frontend  - npm install if needed, then vite dev on :5173

    The backend seeds/refreshes the demo home on startup, so the dashboard is
    populated as soon as the page loads.

.PARAMETER Check
    Validate prerequisites and print the commands that would run, without
    starting anything.

.PARAMETER SkipInstall
    Assume .venv and node_modules are already provisioned.

.PARAMETER ApiPort
    Backend port (default 8000).

.PARAMETER WebPort
    Frontend port (default 5173).

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\start.ps1

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\start.ps1 -Check
#>
[CmdletBinding()]
param(
    [switch]$Check,
    [switch]$SkipInstall,
    [int]$ApiPort = 8000,
    [int]$WebPort = 5173
)

$ErrorActionPreference = 'Stop'
$root    = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $root 'backend'
$venvPy  = Join-Path $backend '.venv\Scripts\python.exe'

Write-Host "Smart Home AI Energy Grid Optimizer" -ForegroundColor Cyan
Write-Host "  root: $root"

# ---------------------------------------------------------------- prerequisites
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python -and -not (Test-Path $venvPy)) {
    throw "Python 3.10+ is required: install it and make sure 'python' is on PATH."
}
$npm = Get-Command npm -ErrorAction SilentlyContinue
if (-not $npm) { throw "Node.js + npm are required (vite frontend)." }
Write-Host "  python: $(if ($python) { $python.Source } else { $venvPy })" -ForegroundColor DarkGray
Write-Host "  npm   : $($npm.Source)" -ForegroundColor DarkGray

$apiUrl = "http://127.0.0.1:$ApiPort"
$webUrl = "http://localhost:$WebPort"

if ($Check) {
    Write-Host "`n[check] planned actions:" -ForegroundColor Yellow
    if (Test-Path $venvPy) {
        Write-Host "  - reuse existing venv      ($venvPy)"
    } else {
        Write-Host "  - python -m venv backend\.venv"
    }
    if (-not $SkipInstall) {
        Write-Host "  - pip install -r backend\requirements.txt"
    }
    Write-Host "  - start uvicorn: main:app --host 127.0.0.1 --port $ApiPort"
    Write-Host "  - npm install (frontend dependencies)"
    Write-Host "  - npm run dev -- --port $WebPort"
    Write-Host "`n[check] URLs after start:" -ForegroundColor Yellow
    Write-Host "  API   $apiUrl/docs"
    Write-Host "  App   $webUrl/capstone   (capstone dashboard)"
    Write-Host "  App   $webUrl/           (legacy whole-home dashboard)"
    exit 0
}

# ---------------------------------------------------------------------- backend
if (-not (Test-Path $venvPy)) {
    Write-Host "`n[1/4] creating virtual environment..." -ForegroundColor Green
    & python -m venv (Join-Path $backend '.venv')
}

if (-not $SkipInstall) {
    Write-Host "[1/4] installing backend requirements..." -ForegroundColor Green
    & $venvPy -m pip install --quiet --disable-pip-version-check -r (Join-Path $backend 'requirements.txt')
}

$listening = Get-NetTCPConnection -LocalPort $ApiPort -State Listen -ErrorAction SilentlyContinue
if ($listening) {
    Write-Host "[2/4] port $ApiPort already in use - reusing the running backend" -ForegroundColor Yellow
} else {
    Write-Host "[2/4] starting backend on $apiUrl ..." -ForegroundColor Green
    Start-Process -FilePath $venvPy `
        -ArgumentList '-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', "$ApiPort" `
        -WorkingDirectory $backend `
        -RedirectStandardOutput (Join-Path $backend 'uvicorn.log') `
        -RedirectStandardError  (Join-Path $backend 'uvicorn.err') | Out-Null

    $ready = $false
    foreach ($attempt in 1..45) {
        Start-Sleep -Milliseconds 700
        try {
            $health = Invoke-RestMethod -Uri "$apiUrl/api/capstone/health" -TimeoutSec 3
            $ready = $true
            Write-Host "      backend ready (v$($health.version), $($health.collections.appliance_readings) meter readings)" -ForegroundColor DarkGray
            break
        } catch { }
    }
    if (-not $ready) {
        Write-Warning "backend did not answer /api/capstone/health in time - check backend\uvicorn.err"
    }
}

# --------------------------------------------------------------------- frontend
if (-not $SkipInstall) {
    Write-Host "[3/4] installing frontend dependencies..." -ForegroundColor Green
    Push-Location $root
    & npm install --no-fund --no-audit
    Pop-Location
}

Write-Host "[4/4] starting frontend on $webUrl ..." -ForegroundColor Green
Write-Host "`n  Capstone dashboard : $webUrl/capstone" -ForegroundColor Cyan
Write-Host "  Legacy dashboard   : $webUrl/" -ForegroundColor Cyan
Write-Host "  API docs           : $apiUrl/docs" -ForegroundColor Cyan
Write-Host "  Demo login         : user@demo.com / demo123`n" -ForegroundColor Cyan

Push-Location $root
try {
    & npm run dev -- --port $WebPort
} finally {
    Pop-Location
}
