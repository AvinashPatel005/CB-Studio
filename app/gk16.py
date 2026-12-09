"""Protocol layer for Cosmic Byte CB-GK-16 Firefly (USB 04D9:A1CD).

Every packet format here comes from captures of the official software
(OpenRGB issue 2641) and was verified on the real keyboard.

Settings are written to the keyboard's flash (they survive unplugging),
so ALL writes go through WriteGuard, which:
  * skips writes that would not change the current state
  * enforces a minimum gap between writes and a per-hour cap
"""
from __future__ import annotations

import json
import threading
import time
from collections import deque
from dataclasses import dataclass, replace
from pathlib import Path

import hid

def data_dir() -> Path:
    """Where user files (presets, rules, last colour) live.
    Next to the code when run from source; %APPDATA%/CB Studio on Windows
    or ~/Library/Application Support/CB Studio on macOS when packaged."""
    import os
    import sys
    if getattr(sys, "frozen", False):
        if sys.platform == "win32":
            d = Path(os.environ.get("APPDATA", Path.home())) / "CB Studio"
        elif sys.platform == "darwin":
            d = Path.home() / "Library" / "Application Support" / "CB Studio"
        else:
            d = Path.home() / ".config" / "CB Studio"
        d.mkdir(parents=True, exist_ok=True)
        return d
    return Path(__file__).parent


CUSTOM_FILE = data_dir() / "last_custom_colour.json"

VID, PID = 0x04D9, 0xA1CD
CMD_PAGE = 0xFF01     # interface 2: 8-byte feature + 64-byte output report
STATUS_PAGE = 0xFF02  # interface 1: 12-byte status input report

HELLO = bytes.fromhex("80 00 00 00 00 55 aa 00")
START = bytes.fromhex("30 00 00 00 00 55 aa 00")
TRAILER = bytes.fromhex("c4 3b")

# 64-byte colour table, verbatim from the capture. Only bytes 18..21 (slot 6)
# are ever changed by this program.
TABLE_TEMPLATE = bytes.fromhex(
    "3f 00 00 00 3f 00 3f 3f 00 00 00 3f 00 3f 3f 3f 00 3f 3f 3f 3f 00 77 00"
    " a8 49 92 06 00 00 00 00 00 00 00 00 28 1f 93 02 b8 bd 65 00 a4 43 c6 67"
    " 00 00 00 00 59 00 00 00 18 bf 65 00 40 58 45 05")

# Mode numbers = order of the effect list in the official app's language file.
# All 12 confirmed on the real keyboard (2026-12-05).
#  3 "Getting Off" = reactive (key lights on press), 9 Ripple = reactive ring,
#  10 Wave 2 = diagonal wave. Mode 11 (Swirl) was rejected with direction=1
#  and accepted with direction=0, so we force direction 0 for it.
# Speed: 1 = slowest .. 7 = fastest (tested 1 and 7). Brightness 0..63.
SPEED_MIN, SPEED_MAX = 1, 7
FORCE_DIRECTION = {11: 0}
MODES = [
    "Static", "Breathe", "Fade", "Getting Off", "Little Stars", "Laser",
    "Wave", "Neon", "Raindrop", "Ripple", "Wave 2", "Swirl",
]

# Fixed palette slots 0..5 (6-bit RGB) and slot 6 = custom colour.
PALETTE = [
    ("Red", (255, 0, 0)), ("Green", (0, 255, 0)), ("Yellow", (255, 255, 0)),
    ("Blue", (0, 0, 255)), ("Cyan", (0, 255, 255)), ("Magenta", (255, 0, 255)),
]
CUSTOM_SLOT = 6


@dataclass(frozen=True)
class State:
    mode: int = 0
    brightness: int = 0x3F
    speed: int = 1
    direction: int = 1
    color: int = 0                 # palette slot 0..6
    custom_rgb: tuple = (255, 255, 255)

    def normalized(self) -> "State":
        return replace(
            self,
            brightness=max(0, min(0x3F, self.brightness)),
            speed=max(SPEED_MIN, min(SPEED_MAX, self.speed)),
            direction=FORCE_DIRECTION.get(self.mode, self.direction),
        )

    def setmode_bytes(self) -> bytes:
        return bytes([0x08, self.mode, self.brightness, self.speed,
                      self.direction, self.color]) + TRAILER

    def same_on_device(self, other: "State") -> bool:
        a = (self.mode, self.brightness, self.speed, self.direction, self.color)
        b = (other.mode, other.brightness, other.speed, other.direction, other.color)
        if a != b:
            return False
        return self.color != CUSTOM_SLOT or self.custom_rgb == other.custom_rgb


def to6(v: int) -> int:
    return max(0, min(0x3F, round(v * 0x3F / 255)))


def build_table(custom_rgb: tuple) -> bytes:
    t = bytearray(TABLE_TEMPLATE)
    r, g, b = (to6(c) for c in custom_rgb)
    t[18:21] = bytes([r, g, b])
    # In the captures byte 21 was 0x3f, except for "off" (all black) where it was 0.
    t[21] = 0x00 if (r, g, b) == (0, 0, 0) else 0x3F
    return bytes(t)


def parse_status(r: bytes) -> State | None:
    """12-byte report: 04 00 xx 08 mode bright speed dir color c4 3b flag."""
    if len(r) < 11 or r[0] != 0x04 or r[3] != 0x08:
        return None
    return State(mode=r[4], brightness=r[5], speed=r[6], direction=r[7], color=r[8])


class WriteGuard:
    def __init__(self, min_gap_s: float = 2.0, max_per_hour: int = 60):
        self.min_gap_s = min_gap_s
        self.max_per_hour = max_per_hour
        self.times: deque[float] = deque()

    def check(self) -> str | None:
        now = time.time()
        while self.times and now - self.times[0] > 3600:
            self.times.popleft()
        if self.times and now - self.times[-1] < self.min_gap_s:
            return f"wait {self.min_gap_s - (now - self.times[-1]):.1f}s between writes"
        if len(self.times) >= self.max_per_hour:
            return f"hourly limit reached ({self.max_per_hour} writes/hour)"
        return None

    def record(self):
        self.times.append(time.time())

    @property
    def used_this_hour(self) -> int:
        now = time.time()
        return sum(1 for t in self.times if now - t <= 3600)


class Keyboard:
    def __init__(self):
        self.cmd = None
        self.status = None
        self.state: State | None = None
        # The keyboard can't report the custom colour, so we remember the last one we
        # wrote on disk. None = unknown -> never skip a custom-colour write.
        self.custom_rgb = self._load_custom()
        self.guard = WriteGuard()
        self.lock = threading.Lock()
        self.listeners = []
        self._stop = threading.Event()
        self._thread = None

    @staticmethod
    def _load_custom():
        try:
            return tuple(json.loads(CUSTOM_FILE.read_text()))
        except Exception:
            return None

    # -- connection -------------------------------------------------------
    @staticmethod
    def _open(page):
        for d in hid.enumerate(VID, PID):
            if d["usage_page"] == page:
                h = hid.device()
                h.open_path(d["path"])
                return h
        raise OSError(f"keyboard interface 0x{page:04X} not found "
                      "(is it plugged in, and is the official Firefly app closed?)")

    def connect(self):
        self.close()
        self.cmd = self._open(CMD_PAGE)
        self.status = self._open(STATUS_PAGE)
        self.status.set_nonblocking(True)
        self._stop.clear()
        self._thread = threading.Thread(target=self._listen, daemon=True)
        self._thread.start()
        self.query()

    def close(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1)
        for h in (self.cmd, self.status):
            try:
                h and h.close()
            except Exception:
                pass
        self.cmd = self.status = None

    @property
    def connected(self) -> bool:
        return self.cmd is not None

    # -- reading ----------------------------------------------------------
    def query(self):
        """Hello = state query; the board answers with a status report. No flash write."""
        with self.lock:
            self.cmd.send_feature_report(b"\x00" + HELLO)
            self.cmd.get_feature_report(0, 9)

    def _listen(self):
        while not self._stop.is_set():
            try:
                r = self.status.read(64)
            except Exception:
                self._notify(None)
                return
            if r:
                st = parse_status(bytes(r))
                if st:
                    st = replace(st, custom_rgb=self.custom_rgb)
                    self.state = st
                    self._notify(st)
            else:
                time.sleep(0.02)

    def _notify(self, st):
        for fn in list(self.listeners):
            fn(st)

    # -- writing ----------------------------------------------------------
    def apply(self, new: State) -> str:
        """Returns a short message. Never writes if nothing would change."""
        if not self.connected:
            return "not connected"
        new = new.normalized()
        if self.state and self.state.same_on_device(new) and (
                new.color != CUSTOM_SLOT or self.custom_rgb is not None):
            return "already set - no write needed"
        why = self.guard.check()
        if why:
            return "skipped: " + why
        with self.lock:
            self.cmd.send_feature_report(b"\x00" + START)
            time.sleep(0.02)
            self.cmd.write(b"\x00" + build_table(new.custom_rgb))
            time.sleep(0.02)
            self.cmd.send_feature_report(b"\x00" + new.setmode_bytes())
        self.guard.record()
        self.custom_rgb = new.custom_rgb
        try:
            CUSTOM_FILE.write_text(json.dumps(list(new.custom_rgb)))
        except Exception:
            pass
        self.last_request = new
        return "applied"

    def accepted(self, wanted: State) -> bool:
        """True if the latest status report matches what we asked for."""
        s = self.state
        return bool(s) and (s.mode, s.brightness, s.speed, s.direction, s.color) == (
            wanted.mode, wanted.brightness, wanted.speed, wanted.direction, wanted.color)
