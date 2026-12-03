# One-time setup: install Relate + pytest, then build graph/support.rl.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not (Get-Command relate -ErrorAction SilentlyContinue)) {
    Write-Host "Installing Relate CLI..." -ForegroundColor Cyan
    irm https://relatedb.ai/install.ps1 | iex
    $env:Path = "$env:LOCALAPPDATA\Programs\relate;$env:Path"
}
$relate = (Get-Command relate -ErrorAction SilentlyContinue).Source
if (-not $relate) { $relate = Join-Path $env:LOCALAPPDATA "Programs\relate\relate.exe" }
if (-not (Test-Path $relate)) { throw "Relate CLI not found" }
$env:RELATE_BIN = $relate

python -m pip install pytest --quiet
python -m triage_graph build --db graph/support.rl
Write-Host "Setup complete. Run scripts\demo.ps1 or: python -m pytest -q" -ForegroundColor Green
