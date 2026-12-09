"""Per-key lighting ("User Define") for the CB-GK-16 Firefly.

Packet sequence observed in a dry run of the official app (all writes blocked):
  feature 30 00 00 00 00 55 aa 00          start
  output  64-byte colour table             (same as whole-board modes)
  for page in 0..3:
      feature 12 00 00 <page> 00 55 aa 00
      output  128 bytes = 2 x 64           one byte per LED (FW index 0..127)
          page 0 = 0x10 on lit keys, page 1 = R, page 2 = G, page 3 = B (0..63)
  feature 08 33 <bright> <speed> <dir> <color> c4 3b   switch to User Define 1
"""
from __future__ import annotations

import time

from gk16 import START, TRAILER, build_table

USER_DEFINE_1 = 0x33

# Key label -> FW LED index, from section [0] of the official app's HWDef.bin
# (Firefly V5, July 23). Labels used twice list their LEDs left to right.
KEY_LEDS = {
    "Esc": 0, "F1": 1, "F2": 2, "F3": 3, "F4": 4, "F5": 5, "F6": 6, "F7": 7, "F8": 8,
    "F9": 9, "F10": 10, "F11": 11, "F12": 12, "Prt": 13, "Scr": 14, "Pau": 15,
    "`": 16, "1": 17, "2": 18, "3": 19, "4": 20, "5": 21, "6": 22, "7": 23, "8": 24,
    "9": 25, "0": 26, "-": 27, "=": 28, "Back": 29, "Ins": 30, "Hom": 31, "PgU": 62,
    "Tab": 32, "Q": 33, "W": 34, "E": 35, "R": 36, "T": 37, "Y": 38, "U": 39, "I": 40,
    "O": 41, "P": 42, "[": 43, "]": 44, "\\": 45, "Del": 46, "End": 47, "PgD": 63,
    "Caps": 48, "A": 49, "S": 50, "D": 51, "F": 52, "G": 53, "H": 54, "J": 55, "K": 56,
    "L": 57, ";": 58, "'": 59, "Enter": 60,
    "Z": 65, "X": 66, "C": 67, "V": 68, "B": 69, "N": 70, "M": 71, ",": 72, ".": 73,
    "/": 74, "▲": 78,
    "Win": 81, "Space": 85, "Fn": 89, "App": 90, "◄": 94, "▼": 95, "►": 79,
}
PAIRED_LEDS = {"Shift": (64, 75), "Ctrl": (80, 91), "Alt": (82, 88)}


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


def map_preview_keys(preview_keys) -> dict:
    """preview_keys: list of (item, cx, label) -> {item: LED index}."""
    out, seen = {}, {}
    for item, cx, label in sorted(preview_keys, key=lambda t: t[1]):
        if label in PAIRED_LEDS:
            n = seen.get(label, 0)
            seen[label] = n + 1
            if n < len(PAIRED_LEDS[label]):
                out[item] = PAIRED_LEDS[label][n]
        elif label in KEY_LEDS:
            out[item] = KEY_LEDS[label]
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
    return {KEY_LEDS[k]: (rgb or col) for row, col in HEART_ROWS for k in row}
