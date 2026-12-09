# CB Studio – RGB App for Cosmic Byte CB-GK-16 Firefly

Open-source lighting studio for the **Cosmic Byte CB-GK-16 Firefly** (USB `04D9:A1CD`, firmware `0x0202`) on **Windows** and **macOS**. No drivers, no admin rights, and the official Cosmic Byte software isn't needed.

![A real CB-GK-16 Firefly running a custom per-key heart uploaded with this project](docs/keyboard.jpg)

## Features

* **Live animated preview** — every effect plays on a simulated keyboard before you send anything, with dynamic UI accent lighting and a Windows 11 dark Mica backdrop.
* **All 12 built-in effects** — Static, Breathe, Fade, Reactive (Getting Off), Stars, Laser, Wave, Neon, Raindrop, Ripple, Diagonal (Wave 2), and Swirl, with custom colours, brightness, speed, and direction controls.
* **Designs & Per-key Painter** — choose from **36 built-in designs**, paint individual keys by clicking or dragging (right-click, Ctrl-click, or Eraser clears), and **save your own custom designs** with live preview cards.
* **Presets** — save and switch between effect configurations in one click.
* **Automations** — automatically switch lighting when an app or game opens (checked every 5 s; matches `.exe`/process names on Windows and `.app` names on macOS).
* **Mac keys (macOS only)** — per-keyboard `hidutil` remapping to put Command and Option in MacBook positions without writing to the keyboard or affecting a built-in MacBook keyboard.

### 36 built-in designs

![Designs included in CB Studio](design_gallery.png)

## Windows

### Build & install the `.exe`

Requires **Python 3.10+**. In PowerShell from the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File build_win.ps1
```

This creates `dist\CB Studio.exe`.

* **Install:** Open `dist\CB Studio.exe` and choose **Install & Launch**. It installs to `%LOCALAPPDATA%\Programs\CB Studio`, creates Start Menu shortcuts (and an optional Desktop shortcut), and registers in **Windows Settings → Apps**.
* **Portable mode:** Choose **Run without installing** (or launch with `--portable`).
* **Uninstall:** Uninstall from **Windows Settings → Apps → CB Studio**, **Start Menu → CB Studio → Uninstall CB Studio**, or run `CB Studio.exe --uninstall`.

### Run from source (Windows)

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python app\app.py
```

To create Start Menu and Desktop shortcuts pointing to the source checkout:

```powershell
powershell -ExecutionPolicy Bypass -File make_shortcuts.ps1
```

## macOS

### Build `.app`

Requires **Python 3.10+** and Apple's command line tools (`xcode-select --install`):

```bash
./build_mac.sh                     # or: PYTHON=/usr/local/bin/python3.13 ./build_mac.sh
open dist                          # drag "CB Studio.app" into Applications
```

### Run from source (macOS)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app/app.py
```

## Using it

The keyboard at the top always shows your current preview. Nothing is written to the keyboard until you press **Apply to keyboard** (or **Upload to keyboard** for designs), or press `Ctrl+Enter` (`⌘↩` on macOS).

* **Effects:** Hover an effect tile to preview it, click to select, then adjust colour, brightness, speed, and direction.
* **Designs:** Pick a built-in or saved custom design, or paint directly on the big keyboard (left-click/drag to paint, right-click/Ctrl-click or **Eraser** to erase). Enter a name and click **Add design** to save it under **Custom designs**.
* **Presets:** Save the current effect configuration as a preset and load it any time.
* **Automations:** Switch to a preset automatically when a process or app is running (e.g. `Steam` or `game.exe` on Windows, `Steam` on macOS). Checked every 5 s.
* **Mac keys (macOS only):** Click **Use MacBook layout**, then **Turn on Mac keys**. Tick **Switch on again at login…** to install a launch agent (`~/Library/LaunchAgents/io.github.cbstudio.remap.plist`) that re-applies the mapping on login and plug-in. **Turn off** removes the mapping and agent.

## Where data is stored

User files (`presets.json`, `rules.json`, `custom_designs.json`, `last_picture.json`, `last_custom_colour.json`):

* **From source:** inside `app/`
* **Packaged on Windows:** `%APPDATA%\CB Studio`
* **Packaged on macOS:** `~/Library/Application Support/CB Studio`

## Command-line tools

| Tool | Purpose |
|---|---|
| `tools/set_state.py` | Set one mode from the terminal: `python tools/set_state.py <mode> [color] [brightness] [speed] [direction] [R G B]` |
| `tools/send_heart.py` | Upload the per-key heart test picture. |
| `tools/replay_red.py` | Replay the captured "static red" packets byte for byte. |
| `tools/render_gallery.py` | Regenerate `design_gallery.png` (needs Pillow, doesn't touch the keyboard). |
| `tools/dump_usbpcap.py` | Print payloads from USBPcap `.pcapng` captures (research). |

## ⚠️ Important: flash wear

Every lighting change is **saved to the keyboard's flash memory** (settings persist after unplugging). Flash memory has a limited number of write cycles, so:

* CB Studio rate-limits writes (≥ 2 s apart, ≤ 60 per hour) and skips writes that change nothing.
* **Do not** stream PC-driven animations to the keyboard — that would wear out its flash memory quickly. Use the keyboard's built-in effects for motion; per-key designs are static.

## Protocol (for developers / OpenRGB)

Vendor interface **MI_02, usage page `0xFF01`**: 8-byte feature report (report ID 0) + 64-byte output report.
Status reports arrive on **MI_01 Col01, usage page `0xFF02`** (12-byte input reports).

Commands are feature reports `CMD 00 00 00 00 55 AA 00`. Writes have the high bit clear, and reads are `CMD | 0x80`.

| Command | Meaning |
|---|---|
| `80` | Hello / info. Reply `80 VV VV TT .. .. AA ..`, where `VVVV` = firmware version (`0x0202` here). Also triggers a status report. |
| `30` + 64 B output | Start + colour table: 7 × RGB (6-bit, 0–63). Slots 0–5 = red, green, yellow, blue, cyan, magenta; slot 6 = custom colour (bytes 18–20). |
| `08 MM BB SS DD CC C4 3B` | Set mode `MM`, brightness `BB` (0–63), speed `SS` (1 slow – 7 fast), direction `DD`, colour slot `CC`. |
| `12 00 00 PP 00 55 AA 00` + 2 × 64 B | Per-key page `PP` (0–3), 128 bytes, one per LED: page 0 = `0x10` flag for lit keys, 1 = R, 2 = G, 3 = B (0–63). |
| `0C` / `0D` + 128 B | Key remap tables (not used here). |

Modes: `0` Static, `1` Breathe, `2` Fade, `3` Getting Off (reactive), `4` Little Stars, `5` Laser, `6` Wave, `7` Neon, `8` Raindrop, `9` Ripple, `10` Wave 2 (diagonal), `11` Swirl (only accepts direction 0), `0x33` User Define 1 (per-key picture).

Per-key upload = `30` + table, then pages 0–3 via `12`, then `08 33 …`.
LED index → key mapping is embedded in `app/perkey.py`, so the official software isn't needed.

Status report: `04 00 xx 08 MM BB SS DD CC C4 3B ff`.

## Credits

* Whole-board captures from **[CalcProgrammer1/OpenRGB#2641](https://gitlab.com/CalcProgrammer1/OpenRGB/-/issues/2641)** (thanks to the user who posted them). They are not redistributed here.
* Per-key format found by tracing the official app with [Frida](https://frida.re) in dry-run mode (all writes blocked), then verified on hardware.

Not affiliated with Cosmic Byte. Use at your own risk.
