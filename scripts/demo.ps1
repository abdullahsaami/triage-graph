# Open the local Relate-backed web explorer.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

$relate = (Get-Command relate -ErrorAction SilentlyContinue).Source
if (-not $relate) { $relate = Join-Path $env:LOCALAPPDATA "Programs\relate\relate.exe" }
if (Test-Path $relate) { $env:RELATE_BIN = $relate }

if (-not (Test-Path "graph/support.rl")) {
    python -m triage_graph build --db graph/support.rl
}

Write-Host "Explorer running at http://localhost:8765  (Ctrl+C to stop)" -ForegroundColor Green
Start-Process "http://localhost:8765"
python -m web.app --db graph/support.rl --port 8765
