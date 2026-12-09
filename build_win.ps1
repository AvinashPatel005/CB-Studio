# Builds dist\CB Studio.exe.
# Usage: powershell -ExecutionPolicy Bypass -File build_win.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    $cmd = Get-Command py -ErrorAction SilentlyContinue
    if ($cmd) {
        & py -3 -m venv .venv
    } else {
        & python -m venv .venv
    }
}

& $py -m pip install -q -r requirements.txt pyinstaller
& $py -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name "CB Studio" `
    --icon docs\icon.ico `
    --paths app --hidden-import hid `
    --add-data "app\ui;ui" `
    --add-data "docs\icon.ico;docs" `
    app\app.py

Write-Host ""
Write-Host "Built: dist\CB Studio.exe"

