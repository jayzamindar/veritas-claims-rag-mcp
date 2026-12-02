param(
    [Parameter(Mandatory = $true)]
    [string]$ProjectId,
    [string]$DeployTarget = "standard-cloud",
    [string]$Orchestrator = "orchestrated",
    [string]$PrimaryModel = "gemini-3.8-flash-high",
    [int]$Port = 8080,
    [switch]$Retrofit
)

$ErrorActionPreference = "Stop"
Write-Host "=== Bootstrapping Enterprise AI Project: $ProjectId ===" -ForegroundColor Cyan

$initArgs = @(
    "init_project.py",
    "--project-id", $ProjectId,
    "--target-dir", ".",
    "--deploy-target", $DeployTarget,
    "--orchestrator", $Orchestrator,
    "--primary-model", $PrimaryModel,
    "--port", $Port,
    "--force",
    "--scaffold-dirs",
    "--domain-brief",
    "--git-init"
)
if ($Retrofit) { $initArgs += "--retrofit" }

python @initArgs
if ($LASTEXITCODE -ne 0) { throw "init_project.py failed with exit code $LASTEXITCODE" }

if (-not (Test-Path ".venv")) {
    Write-Host "[+] Creating Python virtual environment (.venv)..." -ForegroundColor Green
    python -m venv .venv
}

$venvPython = ".\.venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    Write-Host "[+] Upgrading pip and installing baseline quality/dev tools..." -ForegroundColor Green
    & $venvPython -m pip install --upgrade pip --quiet
    if (Test-Path "pyproject.toml") {
        & $venvPython -m pip install -e ".[dev]" --quiet
    } else {
        & $venvPython -m pip install ruff mypy pytest pytest-asyncio pytest-cov pytest-timeout pre-commit --quiet
    }
}

$preCommitExe = ".\.venv\Scripts\pre-commit.exe"
if ((Test-Path ".git") -and (Test-Path ".pre-commit-config.yaml") -and (Test-Path $preCommitExe)) {
    Write-Host "[+] Installing local pre-commit hooks (.pre-commit-config.yaml)..." -ForegroundColor Green
    & $preCommitExe install
}

if (-not $Retrofit) {
    $cleanupFiles = @(
        "init_project.py",
        "QUICKSTART_INSTRUCTIONS.md",
        "INTERVIEW.md",
        "README_TEMPLATE.md",
        "CHEATSHEET_TEMPLATE.md",
        "bootstrap.sh"
    )
    foreach ($file in $cleanupFiles) {
        if (Test-Path $file) {
            Remove-Item -Path $file -Force
        }
    }
    if ($PSCommandPath -and (Test-Path $PSCommandPath)) {
        Remove-Item -Path $PSCommandPath -Force
    }
    Write-Host "[+] Cleaned up template bootstrap files. Workspace is ready for Phase -1!" -ForegroundColor Green
}

Write-Host "[+] Bootstrap complete! Opening VS Code..." -ForegroundColor Cyan
if (Get-Command code -ErrorAction SilentlyContinue) {
    code .
}
