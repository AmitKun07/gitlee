[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot

function Write-Step {
    param([string]$Message)
    Write-Host "`n==> $Message" -ForegroundColor Cyan
}

function Assert-Command {
    param(
        [string]$Name,
        [string]$InstallHint
    )
    $cmd = Get-Command $Name -ErrorAction SilentlyContinue
    if (-not $cmd) {
        throw "Required tool '$Name' was not found on PATH. $InstallHint"
    }
    return $cmd
}

Write-Step "Checking prerequisites (Node.js, npm.cmd, Python, Docker)"

$null = Assert-Command -Name "node" -InstallHint "Install Node.js 22+ from https://nodejs.org/"
$null = Assert-Command -Name "npm.cmd" -InstallHint "npm.cmd is bundled with Node.js on Windows."
$null = Assert-Command -Name "python" -InstallHint "Install Python 3.12+ from https://www.python.org/"
$null = Assert-Command -Name "docker" -InstallHint "Install Docker Desktop from https://www.docker.com/products/docker-desktop/"

$nodeVersion = & node -v
$npmVersion = & npm.cmd -v
$pythonVersion = & python --version
$dockerVersion = & docker --version

Write-Host "Node:   $nodeVersion"
Write-Host "npm:    $npmVersion"
Write-Host "Python: $pythonVersion"
Write-Host "Docker: $dockerVersion"

& docker compose version | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Docker Compose plugin ('docker compose') is required."
}

Write-Step "Preparing environment file (.env)"
$envExample = Join-Path $RepoRoot ".env.example"
$envTarget = Join-Path $RepoRoot ".env"

if (Test-Path $envTarget) {
    Write-Host "Existing .env preserved at $envTarget" -ForegroundColor Yellow
} elseif (Test-Path $envExample) {
    Copy-Item -Path $envExample -Destination $envTarget
    Write-Host "Created .env from .env.example" -ForegroundColor Green
} else {
    Write-Warning ".env.example not found; skipping .env creation."
}

Write-Step "Installing frontend dependencies using npm.cmd"
$frontendDir = Join-Path $RepoRoot "frontend"
Push-Location $frontendDir
try {
    & npm.cmd install
    if ($LASTEXITCODE -ne 0) {
        throw "npm.cmd install failed in $frontendDir"
    }
} finally {
    Pop-Location
}

function Initialize-PythonVenv {
    param(
        [string]$ProjectDir,
        [string]$Label
    )
    Write-Step "Setting up Python virtual environment for $Label"
    $venvDir = Join-Path $ProjectDir ".venv"
    $venvPython = Join-Path $venvDir "Scripts\python.exe"

    if (-not (Test-Path $venvPython)) {
        & python -m venv $venvDir
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to create virtual environment at $venvDir"
        }
    } else {
        Write-Host "Reusing existing virtual environment at $venvDir" -ForegroundColor Yellow
    }

    & $venvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to upgrade pip in $venvDir"
    }

    $reqDevFile = Join-Path $ProjectDir "requirements-dev.txt"
    $reqFile = if (Test-Path $reqDevFile) { $reqDevFile } else { Join-Path $ProjectDir "requirements.txt" }
    & $venvPython -m pip install -r $reqFile
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to install requirements from $reqFile"
    }
}

Initialize-PythonVenv -ProjectDir (Join-Path $RepoRoot "backend") -Label "backend"
Initialize-PythonVenv -ProjectDir (Join-Path $RepoRoot "mcp-server") -Label "mcp-server"

Write-Step "Setup complete"
Write-Host "Next steps:"
Write-Host "  1. Run '.\scripts\dev.ps1 -Mode docker' to launch all containerized services, OR"
Write-Host "  2. Run '.\scripts\dev.ps1 -Mode local' to start Postgres/Redis in Docker and run backend/frontend locally."
