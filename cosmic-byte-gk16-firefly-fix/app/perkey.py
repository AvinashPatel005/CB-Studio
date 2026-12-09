"""Per-key lighting ("User Define") for the CB-GK-16 Firefly.

Packet sequence observed in a dry run of the official app (all writes blocked):
  feature 30 00 00 00 00 55 aa 00          start
  output  64-byte colour table             (same as whole-board modes)
  for page in 0..3:
      feature 12 00 00 <page> 00 55 aa 00
      output  128 bytes = 2 x 64           one byte per LED (FW index 0..127)
          page 0 = 0x10 on lit keys, page 1 = R, page 2 = G, page 3 = B (0..63)
  feature 08 33 <bright> <speed> <dir> <color> c4 3b   switch to User Define 1
LED index -> key comes from the official app's HWDef.bin, section [0].
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from gk16 import START, TRAILER, build_table

HWDEF = Path(r"C:\Program Files (x86)\Cosmic Byte\Firefly\modules\setting\HWDef.bin")
USER_DEFINE_1 = 0x33


def load_key_map() -> dict[str, int]:
    """(row-qualified) key label -> FW LED index, from HWDef.bin section [0]."""
    keys: dict[str, int] = {}
    section = None
    for line in HWDEF.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = line.strip()
        if line.startswith("["):
            section = line
            continue
        if section != "[0]":
            continue
        m = re.match(r'\d+=(\d+), (\d+), (\d+), "([^"]*)", (\d+), (\d+)', line)
        if m:
            x, y, _, label, idx, _ = m.groups()
            keys.setdefault(label, int(idx))
            keys[f"{label}@{x},{y}"] = int(idx)
    return keys


def build_pages(colors: dict[int, tuple]) -> list[bytes]:
    """colors: LED index -> (r, g, b) 0..255. Returns the 4 x 128-byte pages."""
    pages = [bytearray(128) for _ in range(4)]
    for idx, (r, g, b) in colors.items():
        if not 0 <= idx < 128:
            continue
        rr, gg, bb = (max(0, min(63, round(c * 63 / 255))) for c in (r, g, b))
        if (rr, gg, bb) == (0, 0, 0):
            continue
        pages[0][idx] = 0x10
        pages[1][idx], pages[2][idx], pages[3][idx] = rr, gg, bb
    return [bytes(p) for p in pages]


def upload(kb, colors: dict[int, tuple], brightness=0x3F, speed=1, direction=1,
           color=0, custom_rgb=(255, 255, 255)) -> str:
    """Upload a per-key picture and switch to User Define 1. Goes through WriteGuard."""
    why = kb.guard.check()
    if why:
        return "skipped: " + why
    pages = build_pages(colors)
    with kb.lock:
        kb.cmd.send_feature_report(b"\x00" + START)
        time.sleep(0.02)
        kb.cmd.write(b"\x00" + build_table(custom_rgb))
        time.sleep(0.02)
        for n, page in enumerate(pages):
            kb.cmd.send_feature_report(bytes([0, 0x12, 0, 0, n, 0, 0x55, 0xAA, 0]))
            time.sleep(0.02)
            kb.cmd.write(b"\x00" + page[:64])
            time.sleep(0.01)
            kb.cmd.write(b"\x00" + page[64:])
            time.sleep(0.02)
        kb.cmd.send_feature_report(
            bytes([0, 0x08, USER_DEFINE_1, brightness, speed, direction, color]) + TRAILER)
    kb.guard.record()
    return "applied"


ALIASES = {"PgU": "Pgu", "PgD": "Pgd", "\\": "\\\\"}


def map_preview_keys(preview_keys) -> dict:
    """preview_keys: list of (item, cx, label) -> {item: LED index}.
    Keys whose label appears more than once (Shift, Ctrl, Alt) are paired left-to-right."""
    km = load_key_map()
    dup = {}
    for k, idx in km.items():
        if "@" in k:
            label, pos = k.split("@")
            x = int(pos.split(",")[0])
            dup.setdefault(label, []).append((x, idx))
    out, seen = {}, {}
    for item, cx, label in sorted(preview_keys, key=lambda t: t[1]):
        name = ALIASES.get(label, label)
        if name in ("Shift", "Ctrl", "Alt") and name in dup:
            n = seen.get(name, 0)
            seen[name] = n + 1
            ordered = sorted(dup[name])
            if n < len(ordered):
                out[item] = ordered[n][1]
        elif name in km:
            out[item] = km[name]
    return out


# Heart centred on the real (staggered) key positions, x ~= 6.0-6.4 key units.
HEART_ROWS = [
    (["3", "4", "7", "8"], (255, 0, 160)),                   # lobes, dip at 5-6
    (["W", "E", "R", "T", "Y", "U", "I"], (255, 0, 160)),    # widest row
    (["D", "F", "G", "H", "J"], (255, 0, 160)),
    (["V", "B"], (255, 0, 160)),
    (["Space"], (255, 0, 160)),                               # tip (centre LED)
]
HEART_KEYS = [k for row, _ in HEART_ROWS for k in row]


def heart_colors(rgb=None) -> dict[int, tuple]:
    """rgb=None -> violet-to-pink gradient; otherwise one colour."""
    km = load_key_map()
    return {km[k]: (rgb or col) for row, col in HEART_ROWS for k in row if k in km}
