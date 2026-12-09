"""Windows installer, uninstaller, shortcuts, and Add/Remove Programs registration.

When packaged as CB Studio.exe and launched outside the install folder
(%LOCALAPPDATA%\\Programs\\CB Studio), offers to install the app, create Start
Menu (and optional Desktop) shortcuts, and register an uninstaller in Windows
Settings -> Apps. Also handles --uninstall and --install flags.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import winreg
from ctypes import wintypes
from pathlib import Path

APP_NAME = "CB Studio"
APP_VERSION = "1.0.0"
PUBLISHER = "CB Studio"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\CBStudio"
EXE_NAME = "CB Studio.exe"
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008


def resource_path(*parts: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)


def install_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "Programs" / APP_NAME


def installed_exe() -> Path:
    return install_dir() / EXE_NAME


def appdata_dir() -> Path:
    roaming = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(roaming) / APP_NAME


def start_menu_dir() -> Path:
    roaming = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(roaming) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / APP_NAME


def desktop_dir() -> Path:
    try:
        import clr  # noqa: F401
        from System import Environment
        return Path(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory))
    except Exception:
        return Path.home() / "Desktop"


def _same_path(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except Exception:
        return os.path.normcase(str(a)) == os.path.normcase(str(b))


def is_installed() -> bool:
    return installed_exe().is_file()


def is_running_installed() -> bool:
    if not getattr(sys, "frozen", False):
        return False
    return _same_path(Path(sys.executable), installed_exe())


def _create_shortcut(lnk_path: Path, target: Path, workdir: Path, args: str = "", icon: Path | None = None):
    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    ico = str(icon or target) + ",0"
    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        "$s = $ws.CreateShortcut($env:GK16_LNK); "
        "$s.TargetPath = $env:GK16_TGT; "
        "$s.Arguments = $env:GK16_ARGS; "
        "$s.WorkingDirectory = $env:GK16_WD; "
        "$s.IconLocation = $env:GK16_ICO; "
        "$s.Save()"
    )
    env = {
        **os.environ,
        "GK16_LNK": str(lnk_path),
        "GK16_TGT": str(target),
        "GK16_ARGS": args,
        "GK16_WD": str(workdir),
        "GK16_ICO": ico,
    }
    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        env=env,
        check=True,
        capture_output=True,
        creationflags=CREATE_NO_WINDOW,
    )


def _register_uninstall(exe: Path, inst_dir: Path):
    size_kb = max(1, exe.stat().st_size // 1024)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
        winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
        winreg.SetValueEx(k, "Publisher", 0, winreg.REG_SZ, PUBLISHER)
        winreg.SetValueEx(k, "DisplayIcon", 0, winreg.REG_SZ, f"{exe},0")
        winreg.SetValueEx(k, "InstallLocation", 0, winreg.REG_SZ, str(inst_dir))
        winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ, f'"{exe}" --uninstall')
        winreg.SetValueEx(k, "QuietUninstallString", 0, winreg.REG_SZ, f'"{exe}" --uninstall')
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, size_kb)


def _unregister_uninstall():
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except FileNotFoundError:
        pass


def install_app(create_desktop: bool = True) -> Path:
    if not getattr(sys, "frozen", False):
        raise RuntimeError("Install only applies to the packaged CB Studio.exe")

    src = Path(sys.executable)
    dst_dir = install_dir()
    dst_exe = installed_exe()
    dst_dir.mkdir(parents=True, exist_ok=True)

    if not _same_path(src, dst_exe):
        try:
            shutil.copy2(src, dst_exe)
        except PermissionError as e:
            raise PermissionError(
                "CB Studio is currently running. Please close it first, then try again."
            ) from e

    sm_dir = start_menu_dir()
    _create_shortcut(sm_dir / f"{APP_NAME}.lnk", dst_exe, dst_dir)
    _create_shortcut(sm_dir / f"Uninstall {APP_NAME}.lnk", dst_exe, dst_dir, args="--uninstall")

    if create_desktop:
        _create_shortcut(desktop_dir() / f"{APP_NAME}.lnk", dst_exe, dst_dir)

    _register_uninstall(dst_exe, dst_dir)
    return dst_exe


def uninstall_app(delete_data: bool = False):
    sm_dir = start_menu_dir()
    shutil.rmtree(sm_dir, ignore_errors=True)
    # Also remove flat Start Menu shortcut if created by older make_shortcuts.ps1
    (sm_dir.parent / f"{APP_NAME}.lnk").unlink(missing_ok=True)
    (desktop_dir() / f"{APP_NAME}.lnk").unlink(missing_ok=True)
    _unregister_uninstall()

    if delete_data:
        shutil.rmtree(appdata_dir(), ignore_errors=True)

    inst = install_dir()
    if not inst.exists():
        return

    if is_running_installed():
        # Windows locks the running .exe, so delete the install folder right after exit.
        cmd = f'ping -n 2 127.0.0.1 >nul & rmdir /s /q "{inst}"'
        subprocess.Popen(
            ["cmd.exe", "/c", cmd],
            creationflags=CREATE_NO_WINDOW | DETACHED_PROCESS,
            close_fds=True,
        )
    else:
        shutil.rmtree(inst, ignore_errors=True)


def _dark_titlebar(hwnd: int):
    try:
        dwmapi = ctypes.windll.dwmapi
        v = ctypes.c_int(1)
        if dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), wintypes.DWORD(20), ctypes.byref(v), wintypes.DWORD(4)
        ) != 0:
            dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd), wintypes.DWORD(19), ctypes.byref(v), wintypes.DWORD(4)
            )
    except Exception:
        pass


def _init_winforms():
    try:
        import clr
    except Exception:
        os.environ["PYTHONNET_RUNTIME"] = "coreclr"
        import clr
    clr.AddReference("System.Windows.Forms")
    clr.AddReference("System.Drawing")
    import System.Drawing as Drawing
    import System.Windows.Forms as WinForms
    return WinForms, Drawing


def _make_dialog(title: str, width: int, height: int):
    WinForms, Drawing = _init_winforms()
    WinForms.Application.EnableVisualStyles()

    form = WinForms.Form()
    form.Text = title
    form.StartPosition = WinForms.FormStartPosition.CenterScreen
    form.FormBorderStyle = WinForms.FormBorderStyle.FixedDialog
    form.MaximizeBox = False
    form.MinimizeBox = False
    form.ClientSize = Drawing.Size(width, height)
    form.BackColor = Drawing.ColorTranslator.FromHtml("#14151c")
    form.ForeColor = Drawing.ColorTranslator.FromHtml("#eceaf3")
    form.Font = Drawing.Font("Segoe UI", 9.5)

    ico = resource_path("docs", "icon.ico")
    if ico.is_file():
        form.Icon = Drawing.Icon(str(ico))

    _dark_titlebar(form.Handle.ToInt64())

    logo_path = resource_path("app", "ui", "logo.png")
    if not logo_path.is_file():
        logo_path = resource_path("ui", "logo.png")
    if logo_path.is_file():
        pic = WinForms.PictureBox()
        img = Drawing.Image.FromFile(str(logo_path))
        pic.Image = img
        pic.SizeMode = WinForms.PictureBoxSizeMode.Zoom
        pic.Location = Drawing.Point(24, 24)
        pic.Size = Drawing.Size(52, 52)
        form.Controls.Add(pic)
        form.FormClosed += lambda _s, _a: img.Dispose()

    return WinForms, Drawing, form


def _styled_button(WinForms, Drawing, text: str, x: int, y: int, w: int, h: int, accent: bool = False, danger: bool = False):
    btn = WinForms.Button()
    btn.Text = text
    btn.Location = Drawing.Point(x, y)
    btn.Size = Drawing.Size(w, h)
    btn.FlatStyle = WinForms.FlatStyle.Flat
    btn.FlatAppearance.BorderSize = 0 if (accent or danger) else 1
    if accent:
        btn.BackColor = Drawing.ColorTranslator.FromHtml("#b06cff")
        btn.ForeColor = Drawing.ColorTranslator.FromHtml("#120d1c")
        btn.Font = Drawing.Font("Segoe UI", 9.5, Drawing.FontStyle.Bold)
    elif danger:
        btn.BackColor = Drawing.ColorTranslator.FromHtml("#e05a68")
        btn.ForeColor = Drawing.Color.White
        btn.Font = Drawing.Font("Segoe UI", 9.5, Drawing.FontStyle.Bold)
    else:
        btn.BackColor = Drawing.ColorTranslator.FromHtml("#23262f")
        btn.ForeColor = Drawing.ColorTranslator.FromHtml("#eceaf3")
        btn.FlatAppearance.BorderColor = Drawing.ColorTranslator.FromHtml("#343743")
    return btn


def run_installer_ui() -> str:
    """Show install/update prompt. Returns 'installed', 'portable', 'uninstalled', or 'cancel'."""
    WinForms, Drawing, form = _make_dialog(f"{APP_NAME} Setup", 470, 255)
    already = is_installed()
    outcome = {"action": "cancel"}

    heading = WinForms.Label()
    heading.Text = f"{APP_NAME} is already installed" if already else f"Install {APP_NAME}?"
    heading.Font = Drawing.Font("Segoe UI", 13, Drawing.FontStyle.Bold)
    heading.Location = Drawing.Point(92, 22)
    heading.Size = Drawing.Size(354, 28)
    form.Controls.Add(heading)

    desc = WinForms.Label()
    desc.ForeColor = Drawing.ColorTranslator.FromHtml("#9a9cab")
    desc.Location = Drawing.Point(92, 54)
    desc.Size = Drawing.Size(354, 54)
    if already:
        desc.Text = (
            f"Installed at:\n{install_dir()}\n"
            "Launch the installed app, update it with this file, or uninstall."
        )
    else:
        desc.Text = (
            f"Installs to {install_dir()}\n"
            "Creates a Start Menu shortcut and adds an entry in Windows Settings -> Apps."
        )
    form.Controls.Add(desc)

    desk_cb = WinForms.CheckBox()
    desk_cb.Text = "Create a Desktop shortcut"
    desk_cb.Checked = True
    desk_cb.Location = Drawing.Point(92, 122)
    desk_cb.Size = Drawing.Size(260, 24)
    form.Controls.Add(desk_cb)

    def do_install(_sender, _args):
        try:
            exe = install_app(create_desktop=desk_cb.Checked)
            subprocess.Popen([str(exe)], cwd=str(exe.parent))
            outcome["action"] = "installed"
            form.Close()
        except Exception as exc:
            WinForms.MessageBox.Show(
                str(exc), APP_NAME, WinForms.MessageBoxButtons.OK, WinForms.MessageBoxIcon.Error
            )

    def do_portable(_sender, _args):
        outcome["action"] = "portable"
        form.Close()

    def do_launch(_sender, _args):
        exe = installed_exe()
        subprocess.Popen([str(exe)], cwd=str(exe.parent))
        outcome["action"] = "installed"
        form.Close()

    def do_uninstall(_sender, _args):
        form.Hide()
        if run_uninstaller_ui():
            outcome["action"] = "uninstalled"
            form.Close()
        else:
            form.Show()

    if already:
        btn_launch = _styled_button(WinForms, Drawing, "Launch", 24, 192, 92, 34, accent=True)
        btn_launch.Click += do_launch
        btn_update = _styled_button(WinForms, Drawing, "Update", 124, 192, 92, 34)
        btn_update.Click += do_install
        btn_uninst = _styled_button(WinForms, Drawing, "Uninstall", 224, 192, 96, 34, danger=True)
        btn_uninst.Click += do_uninstall
        btn_cancel = _styled_button(WinForms, Drawing, "Close", 354, 192, 92, 34)
        btn_cancel.Click += lambda s, a: form.Close()
        for ctl in (btn_launch, btn_update, btn_uninst, btn_cancel):
            form.Controls.Add(ctl)
        form.AcceptButton = btn_launch
    else:
        btn_inst = _styled_button(WinForms, Drawing, "Install && Launch", 92, 192, 146, 34, accent=True)
        btn_inst.Click += do_install
        btn_port = _styled_button(WinForms, Drawing, "Run without installing", 246, 192, 150, 34)
        btn_port.Click += do_portable
        for ctl in (btn_inst, btn_port):
            form.Controls.Add(ctl)
        form.AcceptButton = btn_inst

    form.ShowDialog()
    return outcome["action"]


def run_uninstaller_ui() -> bool:
    """Show uninstall confirmation dialog. Returns True if uninstalled."""
    WinForms, Drawing, form = _make_dialog(f"Uninstall {APP_NAME}", 460, 235)
    removed = {"ok": False}

    heading = WinForms.Label()
    heading.Text = f"Uninstall {APP_NAME}?"
    heading.Font = Drawing.Font("Segoe UI", 13, Drawing.FontStyle.Bold)
    heading.Location = Drawing.Point(92, 22)
    heading.Size = Drawing.Size(344, 28)
    form.Controls.Add(heading)

    desc = WinForms.Label()
    desc.ForeColor = Drawing.ColorTranslator.FromHtml("#9a9cab")
    desc.Location = Drawing.Point(92, 54)
    desc.Size = Drawing.Size(344, 48)
    desc.Text = (
        f"Removes {APP_NAME} from {install_dir()}, along with Start Menu, "
        "Desktop shortcuts, and the Windows Apps entry."
    )
    form.Controls.Add(desc)

    data_cb = WinForms.CheckBox()
    data_cb.Text = "Also delete saved presets, rules, and custom designs"
    data_cb.Checked = False
    data_cb.Location = Drawing.Point(92, 114)
    data_cb.Size = Drawing.Size(350, 24)
    form.Controls.Add(data_cb)

    def do_uninstall(_sender, _args):
        try:
            uninstall_app(delete_data=data_cb.Checked)
            removed["ok"] = True
            WinForms.MessageBox.Show(
                f"{APP_NAME} has been uninstalled.",
                APP_NAME,
                WinForms.MessageBoxButtons.OK,
                WinForms.MessageBoxIcon.Information,
            )
            form.Close()
        except Exception as exc:
            WinForms.MessageBox.Show(
                str(exc), APP_NAME, WinForms.MessageBoxButtons.OK, WinForms.MessageBoxIcon.Error
            )

    btn_yes = _styled_button(WinForms, Drawing, "Uninstall", 232, 174, 104, 34, danger=True)
    btn_yes.Click += do_uninstall
    btn_no = _styled_button(WinForms, Drawing, "Cancel", 344, 174, 92, 34)
    btn_no.Click += lambda s, a: form.Close()
    for ctl in (btn_yes, btn_no):
        form.Controls.Add(ctl)
    form.CancelButton = btn_no

    form.ShowDialog()
    return removed["ok"]


def handle_cli_and_first_run() -> bool:
    """Handle --uninstall / --install / outside-install-dir prompt on Windows.

    Returns True if the main app should proceed to launch, False to exit.
    """
    if sys.platform != "win32":
        return True

    args = set(sys.argv[1:])
    if "--uninstall" in args:
        run_uninstaller_ui()
        return False

    if "--install" in args:
        return run_installer_ui() == "portable"

    if "--portable" in args or "--no-install" in args:
        return True

    # When packaged as an .exe and opened outside the install directory (e.g. Downloads),
    # prompt to install or launch the installed copy.
    if getattr(sys, "frozen", False) and not is_running_installed():
        return run_installer_ui() == "portable"

    return True
