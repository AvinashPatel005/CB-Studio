# Cosmic Byte CB-GK-16 Firefly – fix + custom RGB (GK16 Studio)

**Official Firefly software not changing your keyboard's lighting? This is why, and how to fix it.**

![A real CB-GK-16 Firefly running a custom per-key heart uploaded with this project](docs/keyboard.jpg)

Clicking colours, effects or **ALL SAVE** in Cosmic Byte's Firefly app (V5, July 23) does nothing on newer
CB-GK-16 Firefly boards (USB `04D9:A1CD`). There's no error message; the keyboard just doesn't change.

> ⭐ **If this fixed your keyboard, please star the repo** so other Firefly owners can find it.

## Download (no Python needed)

Get both files from the **[latest release](../../releases/latest)**:

| File | What it does |
|---|---|
| **GK16 Studio.exe** | Open-source lighting app: all effects, custom colours, per-key painter, 36 designs. Just double-click. |
| **Firefly Fixed.exe** | Opens the *official* Cosmic Byte Firefly app with the bug fixed. Needs the official app installed first, and asks for admin like the original. |

Use only one of them at a time. Windows SmartScreen may warn because the files aren't code-signed. Click
**More info → Run anyway**, or build them yourself from source (see below).

![GK16 Studio](docs/app.png)

### 36 built-in designs

![Designs included in GK16 Studio](design_gallery.png)

## Why the official app does nothing

At startup the app asks the keyboard for its firmware version. It only enables communication
for versions **`0x0804`** and **`0x0102`**. Newer boards report **`0x0202`**, so the app falls into a
mode where it **never sends anything**. The keyboard is fine. The app just doesn't recognise the newer
firmware.

## What's in this repo

| | |
|---|---|
| **Firefly (Fixed)** – `tools/firefly_fixed.py` | Starts the *official* app with the version check bypassed in memory. No files are modified. Only commands verified on a real `0x0202` board are let through (lighting, per-key pictures). Key remapping and macros are blocked to be safe. |
| **GK16 Studio** – `app/` | Open-source replacement app: all 12 built-in effects, any custom colour, brightness/speed, live view of what's on the keyboard, presets, per-app auto rules, a **per-key painter** and **36 ready-made designs** (hearts, synthwave, aurora, galaxy, gaming…). |
| `tools/` | The research tools used to work all this out (USB capture parser, Frida tracers, test scripts). |

## Run from source (Windows)

1. Install **Python 3.10+** from python.org. Tick "Add to PATH" and leave the `py` launcher enabled.
2. Install the official **Firefly software** from Cosmic Byte's Firefly product page. GK16 Studio reads its key map file,
   and Firefly (Fixed) runs it.
3. Download this repo, then in its folder run:
   ```powershell
   py -m pip install -r requirements.txt
   powershell -ExecutionPolicy Bypass -File make_shortcuts.ps1
   ```
4. Open **GK16 Studio** or **Firefly (Fixed)** from the Start menu, Windows Search or the desktop.
   Use only one of them at a time, because only one app can talk to the keyboard.

To build the `.exe` files yourself:
```powershell
py -m pip install pyinstaller
py -m PyInstaller --onefile --windowed --name "GK16 Studio" --icon docs\icon.ico --paths app --hidden-import hid app\app.py
py -m PyInstaller --onefile --windowed --uac-admin --name "Firefly Fixed" --icon docs\icon.ico --collect-all frida tools\firefly_fixed.py
```

`Firefly (Fixed)` asks for admin (the original app requires it). It checks the SHA-256 of `FIREFLY.exe`
and refuses to run on a different build, because the in-memory patch is version-specific.

## ⚠️ Important: flash wear

Every lighting change is **saved to the keyboard's flash memory** (settings survive unplugging).
Flash can only be rewritten a limited number of times, so:

* GK16 Studio rate-limits writes (≥ 2 s apart, ≤ 60 per hour) and skips writes that change nothing.
* **Do not** build PC-driven animations that stream frames to the keyboard: that would wear it out in
  hours or days. Use the keyboard's own built-in effects for motion; per-key designs are static.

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

Modes: `0` Static, `1` Breathe, `2` Fade, `3` Getting Off (reactive), `4` Little Stars, `5` Laser,
`6` Wave, `7` Neon, `8` Raindrop, `9` Ripple, `10` Wave 2 (diagonal), `11` Swirl (only accepts direction 0),
`0x33` User Define 1 (per-key picture). All verified on a real board.

Per-key upload = `30` + table, then pages 0–3 via `12`, then `08 33 …`.
LED index → key mapping comes from the official app's `modules\setting\HWDef.bin`, section `[0]`.

Status report: `04 00 xx 08 MM BB SS DD CC C4 3B ff`.

## Credits

* Whole-board captures from **[CalcProgrammer1/OpenRGB#2641](https://gitlab.com/CalcProgrammer1/OpenRGB/-/issues/2641)**
  (thanks to the user who posted them). They are not redistributed here.
* Per-key format found by tracing the official app with [Frida](https://frida.re) in dry-run mode
  (all writes blocked), then verified on hardware.

Not affiliated with Cosmic Byte. Use at your own risk.
