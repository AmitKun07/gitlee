[CmdletBinding()]
param(
    [ValidateSet("local", "docker")]
    [string]$Mode = "local"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot

if ($Mode -eq "docker") {
    Write-Host "Starting full Gitlee stack via Docker Compose (base + dev)..." -ForegroundColor Cyan
    Push-Location $RepoRoot
    try {
        & docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
    } finally {
        Pop-Location
    }
    exit $LASTEXITCODE
}

Write-Host "Starting PostgreSQL 17 and Redis 7 containers..." -ForegroundColor Cyan
Push-Location $RepoRoot
try {
    & docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to start postgres and redis containers."
    }
} finally {
    Pop-Location
}

$backendDir = Join-Path $RepoRoot "backend"
$backendPython = Join-Path $backendDir ".venv\Scripts\python.exe"
$frontendDir = Join-Path $RepoRoot "frontend"

if (-not (Test-Path $backendPython)) {
    throw "Backend virtual environment not found. Run .\scripts\setup.ps1 first."
}

Write-Host "Waiting for PostgreSQL readiness..." -ForegroundColor Cyan
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    & docker exec gitlee-postgres pg_isready -U gitlee -d gitlee | Out-Null
    if ($LASTEXITCODE -eq 0) {
        $ready = $true
        break
    }
    Start-Sleep -Seconds 1
}
if (-not $ready) {
    throw "PostgreSQL did not become ready in time."
}

Write-Host "Running Alembic migrations..." -ForegroundColor Cyan
Push-Location $backendDir
try {
    & $backendPython -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) {
        throw "Alembic upgrade failed."
    }
} finally {
    Pop-Location
}

Write-Host "Starting backend API, Celery worker, Celery beat, and frontend dev server..." -ForegroundColor Cyan
$processes = @()
try {
    $processes += Start-Process -FilePath $backendPython -ArgumentList "-m", "uvicorn", "app.main:app", "--reload", "--host", "0.0.0.0", "--port", "8000" -WorkingDirectory $backendDir -PassThru -NoNewWindow
    $processes += Start-Process -FilePath $backendPython -ArgumentList "-m", "celery", "-A", "app.tasks.celery_app", "worker", "--loglevel=info", "--pool=solo" -WorkingDirectory $backendDir -PassThru -NoNewWindow
    $processes += Start-Process -FilePath $backendPython -ArgumentList "-m", "celery", "-A", "app.tasks.celery_app", "beat", "--loglevel=info" -WorkingDirectory $backendDir -PassThru -NoNewWindow
    $processes += Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev" -WorkingDirectory $frontendDir -PassThru -NoNewWindow

    Write-Host "Gitlee local services launched:" -ForegroundColor Green
    Write-Host "  Frontend: http://localhost:3000"
    Write-Host "  Backend:  http://localhost:8000"
    Write-Host "  Health:   http://localhost:8000/api/v1/health"
    Write-Host "Press Ctrl+C to stop local processes."

    Wait-Process -Id ($processes | ForEach-Object { $_.Id })
} finally {
    foreach ($proc in $processes) {
        if ($proc -and -not $proc.HasExited) {
            Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        }
    }
}
