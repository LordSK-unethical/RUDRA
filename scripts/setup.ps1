# RUDRA Windows setup: installs uv (user scope) if missing, syncs the
# isolated .venv with Python 3.12, runs environment verification.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "uv not found — installing with pip (user scope)..."
    py -3.13 -m pip install --user uv
    $env:Path = "$env:USERPROFILE\AppData\Roaming\Python\Python313\Scripts;$env:Path"
}

uv --version
uv sync --all-extras --group dev
uv run python scripts/verify_environment.py
Write-Host "`nSetup complete. Run tests with: uv run pytest"
Write-Host "Start API with:                uv run uvicorn rudra.api.app:create_app --factory --port 8000"
