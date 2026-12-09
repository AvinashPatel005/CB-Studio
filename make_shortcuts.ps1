# Creates Start menu + desktop shortcuts for CB Studio.
# Run:  powershell -ExecutionPolicy Bypass -File make_shortcuts.ps1
$root = $PSScriptRoot
$venvPyw = Join-Path $root ".venv\Scripts\pythonw.exe"
if (Test-Path $venvPyw) {
    $pyw = $venvPyw
} else {
    $pyw = (Get-Command pyw -ErrorAction SilentlyContinue).Source
    if (-not $pyw) { $pyw = (Get-Command pythonw -ErrorAction Stop).Source }
}
$icon = Join-Path $root "docs\icon.ico"
$ws = New-Object -ComObject WScript.Shell
$places = @("$env:APPDATA\Microsoft\Windows\Start Menu\Programs", [Environment]::GetFolderPath('Desktop'))

foreach ($p in $places) {
    $path = Join-Path $p "CB Studio.lnk"
    $s = $ws.CreateShortcut($path)
    $s.TargetPath = $pyw
    $s.Arguments = "`"$root\app\app.py`""
    $s.WorkingDirectory = "$root\app"
    if (Test-Path $icon) { $s.IconLocation = $icon }
    $s.Save()
    "created $path"
}

