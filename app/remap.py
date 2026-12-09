"""Mac key remapping for this keyboard, using macOS's own per-device remap (hidutil).

Nothing is written to the keyboard. The mapping only applies to this keyboard, and macOS
forgets it on unplug or reboot, so a launch agent re-applies it at login and on plug-in.
"""
from __future__ import annotations

import json
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

from gk16 import PID, VID, data_dir

IS_MAC = sys.platform == "darwin"
HIDUTIL = "/usr/bin/hidutil"
KEYBOARD_PAGE = 0x700000000
MATCH = json.dumps({"VendorID": VID, "ProductID": PID})
REMAP_FILE = data_dir() / "remap.json"
AGENT_LABEL = "io.github.cbstudio.remap"
AGENT_PLIST = Path.home() / "Library" / "LaunchAgents" / f"{AGENT_LABEL}.plist"
AGENT_BIN = data_dir() / "gk16-remap-agent"

# Keys on this keyboard -> HID usage they send.
PHYSICAL = {
    "Win": 0xE3, "Alt (left)": 0xE2, "Alt (right)": 0xE6, "App / Menu": 0x65,
    "Ctrl (left)": 0xE0, "Ctrl (right)": 0xE4, "Shift (left)": 0xE1, "Shift (right)": 0xE5,
    "Caps Lock": 0x39, "Esc": 0x29, "Tab": 0x2B, "` (backquote)": 0x35, "Backspace": 0x2A,
    "Enter": 0x28, "Print Screen": 0x46, "Scroll Lock": 0x47, "Pause": 0x48, "Insert": 0x49,
    "Home": 0x4A, "Page Up": 0x4B, "Delete": 0x4C, "End": 0x4D, "Page Down": 0x4E,
    **{f"F{n}": 0x3A + n - 1 for n in range(1, 13)},
}

# What a key can be turned into, with Mac names.
MAC_KEYS = {
    "Command (left)": 0xE3, "Command (right)": 0xE7, "Option (left)": 0xE2,
    "Option (right)": 0xE6, "Control (left)": 0xE0, "Control (right)": 0xE4,
    "Shift (left)": 0xE1, "Shift (right)": 0xE5, "Caps Lock": 0x39, "Escape": 0x29,
    "Delete (backspace)": 0x2A, "Forward Delete": 0x4C, "Return": 0x28, "Tab": 0x2B,
    "Home": 0x4A, "End": 0x4D, "Page Up": 0x4B, "Page Down": 0x4E,
    **{f"F{n}": 0x68 + n - 13 for n in range(13, 20)},
}

# Bottom row in MacBook order: Ctrl, Option, Command, Space, Command, (Fn), Option.
MACBOOK_LAYOUT = [
    ("Win", "Option (left)"), ("Alt (left)", "Command (left)"),
    ("Alt (right)", "Command (right)"), ("App / Menu", "Option (right)"),
]

PHYSICAL_NAME = {v: k for k, v in PHYSICAL.items()}
MAC_NAME = {v: k for k, v in MAC_KEYS.items()}


def load() -> dict:
    try:
        return json.loads(REMAP_FILE.read_text())
    except Exception:
        return {"mappings": [], "auto": True}


def save(mappings: list[tuple[int, int]], auto: bool):
    REMAP_FILE.write_text(json.dumps({"mappings": mappings, "auto": auto}, indent=2))


def hidutil_args(mappings: list[tuple[int, int]]) -> list[str]:
    keys = [{"HIDKeyboardModifierMappingSrc": KEYBOARD_PAGE | src,
             "HIDKeyboardModifierMappingDst": KEYBOARD_PAGE | dst} for src, dst in mappings]
    return ["property", "--matching", MATCH, "--set", json.dumps({"UserKeyMapping": keys})]


def apply(mappings: list[tuple[int, int]]):
    if not IS_MAC:
        raise OSError("Mac key remapping is only supported on macOS")
    subprocess.run([HIDUTIL, *hidutil_args(mappings)], check=True, capture_output=True)


def active() -> bool | None:
    """True if the keyboard currently has a mapping, None if it isn't plugged in or not macOS."""
    if not IS_MAC:
        return None
    out = subprocess.run([HIDUTIL, "property", "--matching", MATCH, "--get", "UserKeyMapping"],
                         capture_output=True, text=True).stdout
    if not out.strip():
        return None
    return "HIDKeyboardModifierMappingSrc" in out


def _launchctl(*args):
    return subprocess.run(["launchctl", *args], capture_output=True, text=True)


def _agent_binary() -> Path:
    if getattr(sys, "frozen", False):
        shutil.copyfile(Path(sys._MEIPASS) / "gk16-remap-agent", AGENT_BIN)
    else:
        subprocess.run(["clang", "-O2", "-o", str(AGENT_BIN),
                        str(Path(__file__).with_name("remap_agent.c"))], check=True)
    AGENT_BIN.chmod(0o755)
    return AGENT_BIN


def install_agent(mappings: list[tuple[int, int]]):
    if not IS_MAC:
        raise OSError("Mac key remapping is only supported on macOS")
    remove_agent()
    plist = {
        "Label": AGENT_LABEL,
        "ProgramArguments": [str(_agent_binary()), *hidutil_args(mappings)],
        "RunAtLoad": True,
        "LaunchEvents": {"com.apple.iokit.matching": {f"{AGENT_LABEL}.attach": {
            "IOProviderClass": "IOUSBHostDevice", "idVendor": VID, "idProduct": PID,
            "IOMatchLaunchStream": True}}},
    }
    AGENT_PLIST.parent.mkdir(parents=True, exist_ok=True)
    AGENT_PLIST.write_bytes(plistlib.dumps(plist))
    r = _launchctl("bootstrap", f"gui/{os.getuid()}", str(AGENT_PLIST))
    if r.returncode:
        raise OSError(f"launchctl bootstrap failed: {r.stderr.strip()}")


def remove_agent():
    if not IS_MAC:
        return
    _launchctl("bootout", f"gui/{os.getuid()}/{AGENT_LABEL}")
    AGENT_PLIST.unlink(missing_ok=True)
