# Creates Start menu + desktop shortcuts for GK16 Studio and Firefly (Fixed).
# Run:  powershell -ExecutionPolicy Bypass -File make_shortcuts.ps1
$root = $PSScriptRoot
$pyw = (Get-Command pyw -ErrorAction SilentlyContinue).Source
if (-not $pyw) { $pyw = (Get-Command pythonw -ErrorAction Stop).Source }
$icon = "C:\Program Files (x86)\Cosmic Byte\Firefly\FIREFLY.exe,0"
$ws = New-Object -ComObject WScript.Shell
$places = @("$env:APPDATA\Microsoft\Windows\Start Menu\Programs", [Environment]::GetFolderPath('Desktop'))

function New-Shortcut($name, $script, $workdir, $admin) {
    foreach ($p in $places) {
        $path = Join-Path $p "$name.lnk"
        $s = $ws.CreateShortcut($path)
        $s.TargetPath = $pyw
        $s.Arguments = "`"$script`""
        $s.WorkingDirectory = $workdir
        if (Test-Path $icon.Split(',')[0]) { $s.IconLocation = $icon }
        $s.Save()
        if ($admin) {   # set "Run as administrator" flag
            $b = [IO.File]::ReadAllBytes($path); $b[0x15] = $b[0x15] -bor 0x20
            [IO.File]::WriteAllBytes($path, $b)
        }
        "created $path"
    }
}

New-Shortcut "GK16 Studio" "$root\app\app.py" "$root\app" $false
New-Shortcut "Firefly (Fixed)" "$root\tools\firefly_fixed.py" "$root\tools" $true
