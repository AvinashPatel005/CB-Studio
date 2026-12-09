"""CB Studio - lighting app for the Cosmic Byte CB-GK-16 Firefly.

Run:  python app.py
The window is HTML (ui/), the keyboard logic is Python; JS calls Api methods.
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path

import webview

import remap
from designs import DESIGNS, HEART
from gk16 import CUSTOM_SLOT, MODES, PALETTE, Keyboard, State, data_dir
from layout import keys as layout_keys
from perkey import map_preview_keys, upload

PRESETS_FILE = data_dir() / "presets.json"
RULES_FILE = data_dir() / "rules.json"
PICTURE_FILE = data_dir() / "last_picture.json"
CUSTOM_DESIGNS_FILE = data_dir() / "custom_designs.json"
UI_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "ui"
ICON_FILE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "docs" / "icon.ico"

DESIGN_GROUPS = [("Signature", "Synthwave"), ("Hearts & sweet", "Rainbow heart"),
                 ("Moods", "Ocean"), ("Gaming & work", "Valorant-ish")]


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def write_json(path: Path, data):
    path.write_text(json.dumps(data, indent=2))


def _windows_processes() -> list[str]:
    out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True,
                         text=True, creationflags=0x08000000).stdout
    return [row[0].strip() for row in csv.reader(out.splitlines()) if row and row[0].strip()]


def process_paths() -> list[Path]:
    out = subprocess.run(["ps", "-axo", "comm="], capture_output=True, text=True).stdout
    return [Path(line.strip()) for line in out.splitlines()]


def running_apps() -> set[str]:
    """Lower-case running app/process names (with and without .exe on Windows)."""
    if sys.platform == "win32":
        names = set()
        for name in _windows_processes():
            low = name.lower()
            names.add(low)
            if low.endswith(".exe"):
                names.add(low[:-4])
        return names
    names = set()
    for path in process_paths():
        names.add(path.name.lower())
        names.update(part[:-4].lower() for part in path.parts if part.endswith(".app"))
    return names


def state_dict(s: State | None) -> dict | None:
    if s is None:
        return None
    d = asdict(s)
    d["custom_rgb"] = list(s.custom_rgb) if s.custom_rgb else None
    return d


def to_state(d: dict) -> State:
    return State(mode=int(d["mode"]), brightness=int(d["brightness"]), speed=int(d["speed"]),
                 direction=int(d["direction"]), color=int(d["color"]),
                 custom_rgb=tuple(int(c) for c in (d.get("custom_rgb") or (255, 255, 255))))


class Api:
    """Every public method is callable from JS as window.pywebview.api.<name>().
    Attributes start with _ so pywebview doesn't try to expose them."""

    def __init__(self):
        self._window = None
        self._mica = False
        self._kb = Keyboard()
        self._kb.listeners.append(self._on_status)
        self._keys = layout_keys()
        self._leds = map_preview_keys([(i, k["x"] + k["w"] / 2, k["label"])
                                       for i, k in enumerate(self._keys)])
        self._presets = read_json(PRESETS_FILE, {})
        self._custom_designs = read_json(CUSTOM_DESIGNS_FILE, {})
        self._rules = [{"app": r.get("app") or r.get("process", ""), "preset": r["preset"]}
                       for r in read_json(RULES_FILE, [])]
        self._rules_on = True
        self._last_rule = None
        self._connect()
        threading.Thread(target=self._rules_loop, daemon=True).start()

    # -- push to JS -----------------------------------------------------------
    def _push(self, fn: str, payload):
        if self._window:
            js = f"window.gk && gk.{fn}({json.dumps(payload)})"
            threading.Thread(target=self._window.evaluate_js, args=(js,), daemon=True).start()

    def _on_status(self, st):
        self._push("onStatus", {"connected": st is not None, "state": state_dict(st)})

    def _writes(self):
        g = self._kb.guard
        return {"used": g.used_this_hour, "max": g.max_per_hour}

    def _connect(self) -> str | None:
        try:
            self._kb.connect()
            return None
        except Exception as e:
            return str(e)

    # -- startup ----------------------------------------------------------------
    def bootstrap(self):
        keys = self._keys
        designs, start = [], {first: name for name, first in DESIGN_GROUPS}
        for name, fn in DESIGNS.items():
            if name in start:
                designs.append({"group": start[name], "items": []})
            colors = [[int(max(0, min(255, v))) for v in
                       fn(k["x"] + k["w"] / 2, k["row"] + 0.5, k["row"], k["label"])] for k in keys]
            designs[-1]["items"].append({"name": name, "colors": colors})
        heart = {i: [255, 0, 160] for i, k in enumerate(keys)
                 if k["label"] in HEART.get(k["row"], ())}
        return {
            "keys": keys,
            "modes": MODES,
            "palette": [{"name": n, "rgb": list(rgb)} for n, rgb in PALETTE],
            "customSlot": CUSTOM_SLOT,
            "designs": designs,
            "heart": heart,
            "connected": self._kb.connected,
            "state": state_dict(self._kb.state),
            "customRgb": list(self._kb.custom_rgb) if self._kb.custom_rgb else None,
            "picture": read_json(PICTURE_FILE, {}),
            "customDesigns": self._custom_designs,
            "presets": self._presets,
            "rules": self._rules,
            "rulesOn": self._rules_on,
            "remap": self.remap_info(),
            "writes": self._writes(),
            "mica": self._mica,
        }

    def reconnect(self):
        err = self._connect()
        return {"connected": self._kb.connected, "error": err,
                "state": state_dict(self._kb.state)}

    # -- lighting -----------------------------------------------------------------
    def apply(self, d: dict):
        return self._apply_state(to_state(d))

    def _apply_state(self, s: State):
        try:
            r = self._kb.apply(s)
        except Exception as e:
            return {"ok": False, "msg": f"Couldn't reach the keyboard: {e}", "writes": self._writes()}
        if r == "applied":
            time.sleep(0.4)
            self._kb.query()
            time.sleep(0.5)
            if not self._kb.accepted(s.normalized()):
                return {"ok": False, "msg": "The keyboard didn't accept that combination. "
                        "Try another speed or direction.", "writes": self._writes()}
            return {"ok": True, "sent": True, "msg": "Applied to your keyboard",
                    "writes": self._writes()}
        return self._skip_result(r)

    def _skip_result(self, r: str):
        if r.startswith("already"):
            return {"ok": True, "msg": "That's already on your keyboard", "writes": self._writes()}
        if r == "not connected":
            return {"ok": False, "msg": "Keyboard not connected. Plug it in and press Reconnect.",
                    "writes": self._writes()}
        if "hourly limit" in r:
            return {"ok": False, "msg": "Hourly save limit reached. It protects the keyboard's "
                    "memory; try again later.", "writes": self._writes()}
        return {"ok": False, "msg": r.replace("skipped: ", "").capitalize(), "writes": self._writes()}

    def upload_picture(self, picture: dict):
        """picture: {key index: [r, g, b]} for lit keys."""
        if not self._kb.connected:
            return self._skip_result("not connected")
        colors = {self._leds[int(i)]: tuple(rgb) for i, rgb in picture.items()
                  if int(i) in self._leds}
        try:
            r = upload(self._kb, colors)
        except Exception as e:
            return {"ok": False, "msg": f"Couldn't reach the keyboard: {e}", "writes": self._writes()}
        if r != "applied":
            return self._skip_result(r)
        write_json(PICTURE_FILE, picture)
        time.sleep(0.5)
        self._kb.query()
        return {"ok": True, "sent": True, "msg": f"Uploaded {len(colors)} keys to your keyboard",
                "writes": self._writes()}

    # -- custom designs -----------------------------------------------------------
    def save_custom_design(self, name: str, picture: dict):
        name = name.strip()
        if not name:
            return self._custom_designs
        clean = {}
        for k, rgb in (picture or {}).items():
            if len(rgb) >= 3:
                vals = [int(max(0, min(255, c))) for c in rgb[:3]]
                if sum(vals) > 0:
                    clean[str(int(k))] = vals
        self._custom_designs[name] = clean
        write_json(CUSTOM_DESIGNS_FILE, self._custom_designs)
        return self._custom_designs

    def delete_custom_design(self, name: str):
        self._custom_designs.pop(name, None)
        write_json(CUSTOM_DESIGNS_FILE, self._custom_designs)
        return self._custom_designs

    # -- presets ------------------------------------------------------------------
    def save_preset(self, name: str, d: dict):
        self._presets[name] = state_dict(to_state(d))
        write_json(PRESETS_FILE, self._presets)
        return self._presets

    def delete_preset(self, name: str):
        self._presets.pop(name, None)
        write_json(PRESETS_FILE, self._presets)
        self._rules = [r for r in self._rules if r["preset"] != name]
        write_json(RULES_FILE, self._rules)
        return {"presets": self._presets, "rules": self._rules}

    # -- automations --------------------------------------------------------------
    def save_rules(self, rules: list, on: bool):
        self._rules, self._rules_on = rules, on
        self._last_rule = None
        write_json(RULES_FILE, rules)
        return rules

    def app_names(self):
        """Names of running apps for the automations name field."""
        if sys.platform == "win32":
            return sorted({n for n in _windows_processes() if n.lower().endswith(".exe")},
                          key=str.lower)
        return sorted({part[:-4] for path in process_paths() if "/Applications/" in str(path)
                       for part in path.parts if part.endswith(".app") and "Helper" not in part})

    def _rules_loop(self):
        while True:
            time.sleep(5)
            try:
                if not (self._rules_on and self._rules and self._kb.connected):
                    continue
                running = running_apps()
                hit = next((r for r in self._rules if r["app"].lower() in running
                            and r["preset"] in self._presets), None)
                key = hit["preset"] if hit else None
                if hit and key != self._last_rule:
                    res = self._apply_state(to_state(self._presets[key]))
                    if res["ok"]:
                        self._last_rule = key
                        self._push("onRule", {"app": hit["app"], "preset": key, **res})
                elif not hit:
                    self._last_rule = None
            except Exception:
                pass

    # -- Mac keys -----------------------------------------------------------------
    def remap_info(self):
        saved = remap.load()
        return {
            "supported": remap.IS_MAC,
            "physical": list(remap.PHYSICAL), "mac": list(remap.MAC_KEYS),
            "macbook": [list(m) for m in remap.MACBOOK_LAYOUT],
            "mappings": [[remap.PHYSICAL_NAME[s], remap.MAC_NAME[d]] for s, d in saved["mappings"]],
            "auto": saved["auto"], "active": remap.active(),
            "agent": remap.IS_MAC and remap.AGENT_PLIST.exists(),
        }

    def apply_remap(self, mappings: list, auto: bool):
        codes = [(remap.PHYSICAL[s], remap.MAC_KEYS[d]) for s, d in mappings]
        try:
            remap.apply(codes)
            if auto and codes:
                remap.install_agent(codes)
            else:
                remap.remove_agent()
            remap.save(codes, auto)
        except Exception as e:
            return {"ok": False, "msg": f"Couldn't change the key mapping: {e}"}
        active = remap.active()
        msg = f"Mac keys on ({len(codes)} keys)"
        if active is None:
            msg += ". The keyboard isn't plugged in" + (
                "; it'll switch on when you plug it in" if auto else "")
        return {"ok": True, "msg": msg, "active": active, "agent": remap.AGENT_PLIST.exists()}

    def remap_off(self, mappings: list, auto: bool):
        try:
            remap.apply([])
            remap.remove_agent()
            remap.save([(remap.PHYSICAL[s], remap.MAC_KEYS[d]) for s, d in mappings], auto)
        except Exception as e:
            return {"ok": False, "msg": f"Couldn't turn the key mapping off: {e}"}
        return {"ok": True, "msg": "Mac keys off. Every key is back to normal", "active": remap.active(),
                "agent": False}


def _enable_windows_mica(window) -> bool:
    """Enable Windows 11 dark Mica backdrop on the pywebview WinForms window."""
    if sys.platform != "win32" or window is None:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        form = getattr(window, "native", None)
        if form is None:
            return False

        result = {"ok": False}

        def _apply():
            import System.Drawing as Drawing

            hwnd = form.Handle.ToInt64()
            dwmapi = ctypes.windll.dwmapi

            def set_attr(attr: int, value: int) -> int:
                v = ctypes.c_int(value)
                return dwmapi.DwmSetWindowAttribute(
                    wintypes.HWND(hwnd),
                    wintypes.DWORD(attr),
                    ctypes.byref(v),
                    wintypes.DWORD(ctypes.sizeof(v)),
                )

            # Dark title bar + dark Mica (Win11 22H2+ attr 20, fallback 19).
            if set_attr(20, 1) != 0:
                set_attr(19, 1)
            set_attr(2, 2)  # DWMWA_NCRENDERING_POLICY = DWMNCRP_ENABLED

            # DWMWA_SYSTEMBACKDROP_TYPE (38): 2 = DWMSBT_MAINWINDOW (Mica),
            # fallback DWMWA_MICA_EFFECT (1029) = 1 on Win11 21H2.
            hr = set_attr(38, 2)
            if hr != 0:
                hr = set_attr(1029, 1)
            if hr != 0:
                form.BackColor = Drawing.ColorTranslator.FromHtml("#0f1016")
                return

            class _MARGINS(ctypes.Structure):
                _fields_ = [
                    ("cxLeftWidth", ctypes.c_int),
                    ("cxRightWidth", ctypes.c_int),
                    ("cyTopHeight", ctypes.c_int),
                    ("cyBottomHeight", ctypes.c_int),
                ]

            margins = _MARGINS(-1, -1, -1, -1)
            if dwmapi.DwmExtendFrameIntoClientArea(wintypes.HWND(hwnd), ctypes.byref(margins)) == 0:
                form.BackColor = Drawing.Color.Black
                result["ok"] = True

        if form.InvokeRequired:
            from System import Action
            form.Invoke(Action(_apply))
        else:
            _apply()
        return result["ok"]
    except Exception:
        return False


def main():
    if sys.platform == "win32":
        import win_setup
        if not win_setup.handle_cli_and_first_run():
            return

    api = Api()
    is_win = sys.platform == "win32"
    window = webview.create_window(
        "CB Studio", url=(UI_DIR / "index.html").as_uri(), js_api=api,
        width=1240, height=860, min_size=(1080, 760),
        background_color="#0f1016", transparent=is_win)
    api._window = window

    def _apply_mica():
        ok = _enable_windows_mica(window)
        api._mica = ok
        api._push("setMica", ok)

    if is_win:
        window.events.before_show += _apply_mica
        window.events.shown += _apply_mica

    start_kwargs = {"debug": "--debug" in sys.argv}
    if is_win and ICON_FILE.is_file():
        start_kwargs["icon"] = str(ICON_FILE)
    try:
        webview.start(**start_kwargs)
    finally:
        api._kb.close()


if __name__ == "__main__":
    main()
