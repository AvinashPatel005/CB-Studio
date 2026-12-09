"""GK16 Studio - custom lighting app for the Cosmic Byte CB-GK-16 Firefly.

Run:  python app.py
"""
from __future__ import annotations

import colorsys
import json
import math
import random
import subprocess
import time
import tkinter as tk
from dataclasses import asdict, replace
from pathlib import Path
from tkinter import colorchooser, messagebox, ttk

from gk16 import CUSTOM_SLOT, MODES, PALETTE, Keyboard, State, data_dir
from designs import DESIGNS
from perkey import map_preview_keys, upload

PRESETS_FILE = data_dir() / "presets.json"
RULES_FILE = data_dir() / "rules.json"

BG, PANEL, FG, DIM, ACCENT = "#0e0f13", "#171920", "#e8e8ee", "#7c7f8c", "#b06cff"

# --- TKL layout: (label, width in key units); None = gap --------------------
ROWS = [
    [("Esc", 1), None, ("F1", 1), ("F2", 1), ("F3", 1), ("F4", 1), (None, .5),
     ("F5", 1), ("F6", 1), ("F7", 1), ("F8", 1), (None, .5), ("F9", 1), ("F10", 1),
     ("F11", 1), ("F12", 1), (None, .25), ("Prt", 1), ("Scr", 1), ("Pau", 1)],
    [("`", 1), ("1", 1), ("2", 1), ("3", 1), ("4", 1), ("5", 1), ("6", 1), ("7", 1),
     ("8", 1), ("9", 1), ("0", 1), ("-", 1), ("=", 1), ("Back", 2), (None, .25),
     ("Ins", 1), ("Hom", 1), ("PgU", 1)],
    [("Tab", 1.5), ("Q", 1), ("W", 1), ("E", 1), ("R", 1), ("T", 1), ("Y", 1), ("U", 1),
     ("I", 1), ("O", 1), ("P", 1), ("[", 1), ("]", 1), ("\\", 1.5), (None, .25),
     ("Del", 1), ("End", 1), ("PgD", 1)],
    [("Caps", 1.75), ("A", 1), ("S", 1), ("D", 1), ("F", 1), ("G", 1), ("H", 1), ("J", 1),
     ("K", 1), ("L", 1), (";", 1), ("'", 1), ("Enter", 2.25)],
    [("Shift", 2.25), ("Z", 1), ("X", 1), ("C", 1), ("V", 1), ("B", 1), ("N", 1), ("M", 1),
     (",", 1), (".", 1), ("/", 1), ("Shift", 2.75), (None, 1.25), ("▲", 1)],
    [("Ctrl", 1.25), ("Win", 1.25), ("Alt", 1.25), ("Space", 6.25), ("Alt", 1.25),
     ("Fn", 1.25), ("App", 1.25), ("Ctrl", 1.25), (None, .25), ("◄", 1), ("▼", 1), ("►", 1)],
]

# Heart drawn on the key grid (col, row) in key units - used by the heart preview.
HEART = {  # row index -> key labels
    1: {"3", "4", "7", "8"},
    2: {"W", "E", "R", "T", "Y", "U", "I"},
    3: {"D", "F", "G", "H", "J"},
    4: {"V", "B"},
    5: {"Space"},
}
HEART_GRADIENT = {r: (255, 0, 160) for r in range(1, 6)}  # all hot pink


def hexc(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c))) for c in rgb)


def hue(h, v=1.0):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, 1, v)
    return (r * 255, g * 255, b * 255)


def scale(rgb, f):
    return tuple(c * f for c in rgb)


class Preview(tk.Canvas):
    """Simulates what the keyboard is showing. Pure UI - never touches the device."""

    U = 34

    def __init__(self, master):
        super().__init__(master, bg=BG, highlightthickness=0,
                         width=int(18.5 * self.U) + 24, height=int(6.4 * self.U) + 24)
        self.keys = []  # (item, cx, cy) in key units
        y = 0
        for r, row in enumerate(ROWS):
            x = 0.0
            yy = y + (0.4 if r >= 1 else 0)
            for k in row:
                if k is None:
                    x += 1
                    continue
                label, w = k
                if label is None:
                    x += w
                    continue
                x0, y0 = 12 + x * self.U, 12 + yy * self.U
                item = self.create_rectangle(x0 + 2, y0 + 2, x0 + w * self.U - 2,
                                             y0 + self.U - 2, fill="#222", outline="#2a2c35",
                                             width=1)
                self.create_text(x0 + w * self.U / 2, y0 + self.U / 2, text=label,
                                 fill="#000", font=("Segoe UI", 7, "bold"))
                self.keys.append((item, x + w / 2, yy + 0.5, (r, label)))
                x += w
            y += 1
        self.state = State()
        self.heart = None  # None, "static", "beat" or "paint"
        self.paint = {}    # canvas item -> rgb, used in "paint" mode
        self.brush = (160, 0, 255)
        self.bind("<Button-1>", self._click)
        self.bind("<B1-Motion>", self._click)
        self.bind("<Button-3>", lambda e: self._click(e, erase=True))
        self.bind("<B3-Motion>", lambda e: self._click(e, erase=True))
        self.ripples = []
        self.drops = {}
        self.t0 = time.time()
        self.after(33, self.tick)

    def _click(self, e, erase=False):
        if self.heart != "paint":
            return
        for item in self.find_overlapping(e.x, e.y, e.x, e.y):
            if any(k[0] == item for k in self.keys):
                if erase:
                    self.paint.pop(item, None)
                else:
                    self.paint[item] = self.brush

    def show(self, state, heart=None):
        self.state, self.heart = state, heart

    def base_color(self):
        s = self.state
        if s.color == CUSTOM_SLOT:
            return s.custom_rgb or (255, 255, 255)
        if 0 <= s.color < len(PALETTE):
            return PALETTE[s.color][1]
        return (255, 255, 255)

    def tick(self):
        t = time.time() - self.t0
        s = self.state
        spd = 0.35 + 0.25 * max(0, s.speed)
        bri = max(0.05, s.brightness / 0x3F)
        base = self.base_color()
        dirn = 1 if s.direction else -1
        name = MODES[s.mode] if 0 <= s.mode < len(MODES) else "?"

        # Simulated key presses for the reactive modes (the real keyboard reacts to typing).
        if name in ("Ripple", "Getting Off") and random.random() < 0.04 * spd:
            _, cx, cy, _ = random.choice(self.keys)
            self.ripples.append((cx, cy, t))
        if name == "Raindrop" and random.random() < 0.06 * spd:
            self.ripples.append((random.uniform(0, 18), -0.5, t))
        self.ripples = [r for r in self.ripples if t - r[2] < 2.5]

        for item, cx, cy, label in self.keys:
            if self.heart == "paint":
                c = self.paint.get(item, (0, 0, 0))
            elif self.heart:
                on = label[1] in HEART.get(label[0], ())
                f = 1.0
                if self.heart == "beat":
                    p = (t * 1.2) % 1.0
                    f = 0.35 + 0.65 * max(math.exp(-((p - .1) / .06) ** 2),
                                          0.7 * math.exp(-((p - .3) / .06) ** 2))
                c = scale(HEART_GRADIENT[label[0]], f) if on else (0, 0, 0)
            elif name == "Static":
                c = base
            elif name == "Breathe":
                c = scale(base, 0.5 - 0.5 * math.cos(t * spd * 1.5))
            elif name in ("Fade", "Neon"):
                c = hue(t * spd * 0.08)
            elif name == "Wave":
                c = hue(dirn * cx / 18 - t * spd * 0.15)
            elif name == "Wave 2":
                c = hue(dirn * (cx + cy) / 22 - t * spd * 0.15)
            elif name == "Swirl":
                c = hue(math.atan2(cy - 3, cx - 9) / (2 * math.pi) + dirn * t * spd * 0.12)
            elif name == "Laser":
                pos = (t * spd * 6) % 22 - 2
                c = scale(base, max(0, 1 - abs(cx - pos) / 1.5))
            elif name == "Little Stars":
                k = self.drops.get(item, 0)
                if random.random() < 0.01 * spd:
                    k = t
                    self.drops[item] = t
                c = scale(base, max(0, 1 - (t - k) * 1.2)) if k else (0, 0, 0)
            elif name == "Getting Off":  # reactive: pressed key lights, then fades
                v = max([max(0, 1 - (t - rt) * 0.8) for rx, ry, rt in self.ripples
                         if abs(cx - rx) < .3 and abs(cy - ry) < .3] or [0])
                c = scale(base, v)
            elif name == "Raindrop":  # drops falling down the board
                v = 0.0
                for rx, ry, rt in self.ripples:
                    dy = ry + (t - rt) * 3 * spd
                    if abs(cx - rx) < .6:
                        v = max(v, max(0, 1 - abs(cy - dy)))
                c = scale(base, v)
            elif name == "Ripple":
                v = 0.0
                for rx, ry, rt in self.ripples:
                    d = math.hypot(cx - rx, cy - ry)
                    rad = (t - rt) * 5 * spd
                    v = max(v, max(0, 1 - abs(d - rad)) * max(0, 1 - (t - rt) / 2.5))
                c = scale(base, v)
            else:
                c = base
            self.itemconfigure(item, fill=hexc(scale(c, bri)))
        self.after(33, self.tick)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("GK16 Studio")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.kb = Keyboard()
        self.kb.listeners.append(lambda st: self.after(0, self.on_status, st))
        self.custom_rgb = (176, 108, 255)
        self.presets = self._load(PRESETS_FILE, {})
        self.rules = self._load(RULES_FILE, [])
        self.last_rule = None
        self._style()
        self._build()
        self.connect()
        self.after(5000, self.run_rules)

    # -- setup ------------------------------------------------------------
    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=FG, fieldbackground=PANEL,
                    font=("Segoe UI", 10))
        s.configure("TNotebook", background=BG, borderwidth=0)
        s.configure("TNotebook.Tab", background=PANEL, foreground=DIM, padding=(14, 6))
        s.map("TNotebook.Tab", background=[("selected", BG)], foreground=[("selected", FG)])
        s.configure("TButton", background=PANEL, foreground=FG, borderwidth=0, padding=(12, 6))
        s.map("TButton", background=[("active", "#252833")])
        s.configure("Accent.TButton", background=ACCENT, foreground="#000")
        s.map("Accent.TButton", background=[("active", "#c690ff")])
        s.configure("TCombobox", foreground=FG, fieldbackground=PANEL, background=PANEL,
                    arrowcolor=FG)
        s.map("TCombobox", fieldbackground=[("readonly", PANEL)],
              foreground=[("readonly", FG)], selectbackground=[("readonly", PANEL)],
              selectforeground=[("readonly", FG)])
        self.option_add("*TCombobox*Listbox.background", PANEL)
        self.option_add("*TCombobox*Listbox.foreground", FG)
        s.configure("Dim.TLabel", foreground=DIM)
        s.configure("Big.TLabel", font=("Segoe UI", 13, "bold"))

    def _build(self):
        top = ttk.Frame(self, padding=(16, 12, 16, 4))
        top.pack(fill="x")
        ttk.Label(top, text="GK16 Studio", style="Big.TLabel").pack(side="left")
        self.conn_lbl = ttk.Label(top, text="", style="Dim.TLabel")
        self.conn_lbl.pack(side="right")
        ttk.Button(top, text="Reconnect", command=self.connect).pack(side="right", padx=8)

        self.now_lbl = ttk.Label(self, text="On keyboard: -", padding=(16, 0))
        self.now_lbl.pack(anchor="w")
        self.preview = Preview(self)
        self.preview.pack(padx=16, pady=8)
        self.preview_note = ttk.Label(self, text="", style="Dim.TLabel", padding=(16, 0))
        self.preview_note.pack(anchor="w")

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=16, pady=10)
        nb.add(self._lighting_tab(nb), text="Lighting")
        nb.add(self._presets_tab(nb), text="Presets")
        nb.add(self._rules_tab(nb), text="Auto rules")
        nb.add(self._heart_tab(nb), text="Per-key / Heart")

        self.msg = ttk.Label(self, text="", style="Dim.TLabel", padding=(16, 0, 16, 10))
        self.msg.pack(anchor="w")

    def _lighting_tab(self, nb):
        f = ttk.Frame(nb, padding=12)
        ttk.Label(f, text="Effect").grid(row=0, column=0, sticky="w")
        self.mode_var = tk.StringVar(value=MODES[0])
        cb = ttk.Combobox(f, textvariable=self.mode_var, values=MODES, state="readonly", width=18)
        cb.grid(row=0, column=1, sticky="w", pady=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.preview_pending())

        ttk.Label(f, text="Colour").grid(row=1, column=0, sticky="w")
        sw = ttk.Frame(f)
        sw.grid(row=1, column=1, columnspan=3, sticky="w", pady=4)
        self.color_var = tk.IntVar(value=0)
        for i, (name, rgb) in enumerate(PALETTE):
            tk.Radiobutton(sw, bg=hexc(rgb), selectcolor=hexc(rgb), activebackground=hexc(rgb),
                           indicatoron=False, width=3, variable=self.color_var, value=i,
                           relief="flat", offrelief="flat", overrelief="ridge",
                           command=self.preview_pending).pack(side="left", padx=2)
        self.custom_btn = tk.Radiobutton(sw, text="Custom", bg=hexc(self.custom_rgb),
                                         indicatoron=False, variable=self.color_var,
                                         value=CUSTOM_SLOT, relief="flat", width=7,
                                         command=self.preview_pending)
        self.custom_btn.pack(side="left", padx=(8, 2))
        ttk.Button(sw, text="Pick…", command=self.pick_custom).pack(side="left", padx=4)

        self.bri_var = tk.IntVar(value=0x3F)
        self.spd_var = tk.IntVar(value=1)
        self.dir_var = tk.IntVar(value=1)
        ttk.Label(f, text="Brightness").grid(row=2, column=0, sticky="w")
        ttk.Scale(f, from_=0, to=0x3F, variable=self.bri_var, length=220,
                  command=lambda e: self.preview_pending()).grid(row=2, column=1, sticky="w")
        ttk.Label(f, text="Speed").grid(row=3, column=0, sticky="w")
        ttk.Scale(f, from_=1, to=7, variable=self.spd_var, length=220,
                  command=lambda e: self.preview_pending()).grid(row=3, column=1, sticky="w")
        ttk.Checkbutton(f, text="Reverse direction", variable=self.dir_var, onvalue=0,
                        offvalue=1, command=self.preview_pending).grid(row=4, column=1, sticky="w")

        b = ttk.Frame(f)
        b.grid(row=5, column=0, columnspan=4, sticky="w", pady=(12, 0))
        ttk.Button(b, text="Apply to keyboard", style="Accent.TButton",
                   command=self.apply).pack(side="left")
        ttk.Button(b, text="Show live keyboard", command=self.show_live).pack(side="left", padx=8)
        ttk.Label(f, text="Sliders and colours only change the preview. Nothing is written to the "
                  "keyboard until you press Apply (it saves to the keyboard's memory).",
                  style="Dim.TLabel", wraplength=560).grid(row=6, column=0, columnspan=4,
                                                           sticky="w", pady=(10, 0))
        return f

    def _presets_tab(self, nb):
        f = ttk.Frame(nb, padding=12)
        self.preset_list = tk.Listbox(f, height=7, bg=PANEL, fg=FG, borderwidth=0,
                                      highlightthickness=0, selectbackground=ACCENT, width=34)
        self.preset_list.grid(row=0, column=0, rowspan=4, sticky="n")
        self.preset_name = tk.StringVar()
        ttk.Entry(f, textvariable=self.preset_name, width=22).grid(row=0, column=1, padx=8, sticky="w")
        ttk.Button(f, text="Save current as preset", command=self.save_preset).grid(row=1, column=1, padx=8, sticky="w", pady=2)
        ttk.Button(f, text="Load into editor", command=self.load_preset).grid(row=2, column=1, padx=8, sticky="w", pady=2)
        ttk.Button(f, text="Delete", command=self.delete_preset).grid(row=3, column=1, padx=8, sticky="w", pady=2)
        self.refresh_presets()
        return f

    def _rules_tab(self, nb):
        f = ttk.Frame(nb, padding=12)
        ttk.Label(f, text="When this program is running, apply a preset. Checked every 5 s; "
                  "writes only when the result changes.", style="Dim.TLabel",
                  wraplength=560).grid(row=0, column=0, columnspan=4, sticky="w")
        self.rule_list = tk.Listbox(f, height=6, bg=PANEL, fg=FG, borderwidth=0,
                                    highlightthickness=0, selectbackground=ACCENT, width=50)
        self.rule_list.grid(row=1, column=0, columnspan=4, sticky="w", pady=6)
        self.rule_proc = tk.StringVar(value="VALORANT-Win64-Shipping.exe")
        self.rule_preset = tk.StringVar()
        ttk.Entry(f, textvariable=self.rule_proc, width=30).grid(row=2, column=0, sticky="w")
        self.rule_combo = ttk.Combobox(f, textvariable=self.rule_preset, state="readonly", width=18)
        self.rule_combo.grid(row=2, column=1, padx=6)
        ttk.Button(f, text="Add", command=self.add_rule).grid(row=2, column=2)
        ttk.Button(f, text="Remove", command=self.remove_rule).grid(row=2, column=3, padx=6)
        self.rules_on = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="Rules enabled", variable=self.rules_on).grid(row=3, column=0, sticky="w", pady=6)
        self.refresh_rules()
        return f

    def _heart_tab(self, nb):
        f = ttk.Frame(nb, padding=12)
        ttk.Label(f, text="Per-key painter", style="Big.TLabel").pack(anchor="w")
        ttk.Label(f, text="Click Start painting, then left-click/drag keys on the keyboard above to "
                  "paint, right-click to erase. Upload sends the picture once (saved on the "
                  "keyboard, like the official app's User Define 1).",
                  style="Dim.TLabel", wraplength=560).pack(anchor="w", pady=6)
        b = ttk.Frame(f)
        b.pack(anchor="w", pady=4)
        ttk.Button(b, text="Start painting", command=self.start_paint).pack(side="left")
        self.brush_btn = tk.Button(b, text="Brush colour", bg=hexc((160, 0, 255)), relief="flat",
                                   command=self.pick_brush)
        self.brush_btn.pack(side="left", padx=8)
        ttk.Button(b, text="Heart template", command=self.heart_template).pack(side="left")
        ttk.Button(b, text="Clear", command=self.clear_paint).pack(side="left", padx=8)
        b3 = ttk.Frame(f)
        b3.pack(anchor="w", pady=4)
        ttk.Label(b3, text="Designs").pack(side="left")
        self.design_var = tk.StringVar(value=next(iter(DESIGNS)))
        dc = ttk.Combobox(b3, textvariable=self.design_var, values=list(DESIGNS),
                          state="readonly", width=22, height=25)
        dc.pack(side="left", padx=8)
        dc.bind("<<ComboboxSelected>>", lambda e: self.load_design())
        ttk.Button(b3, text="Load design", command=self.load_design).pack(side="left")
        b2 = ttk.Frame(f)
        b2.pack(anchor="w", pady=8)
        ttk.Button(b2, text="Upload to keyboard", style="Accent.TButton",
                   command=self.upload_paint).pack(side="left")
        ttk.Button(b2, text="Preview beating heart",
                   command=lambda: self.set_heart("beat")).pack(side="left", padx=8)
        ttk.Button(b2, text="Back to live", command=self.show_live).pack(side="left")
        ttk.Label(f, text="The beating heart is preview-only: animating it on the keyboard would "
                  "mean constant writes to its memory.", style="Dim.TLabel",
                  wraplength=560).pack(anchor="w")
        return f

    def start_paint(self):
        self.preview.heart = "paint"
        self.preview_note.configure(text="Painting: left-click keys to paint, right-click to erase")

    def pick_brush(self):
        c = colorchooser.askcolor(color=hexc(self.preview.brush), title="Brush colour")
        if c and c[0]:
            self.preview.brush = tuple(int(v) for v in c[0])
            self.brush_btn.configure(bg=hexc(self.preview.brush))
            self.start_paint()

    def heart_template(self):
        self.preview.paint = {item: HEART_GRADIENT[label[0]]
                              for item, cx, cy, label in self.preview.keys
                              if label[1] in HEART.get(label[0], ())}
        self.start_paint()

    def load_design(self):
        fn = DESIGNS[self.design_var.get()]
        self.preview.paint = {item: tuple(int(v) for v in fn(cx, cy - 0.4 * (lab[0] >= 1), lab[0], lab[1]))
                              for item, cx, cy, lab in self.preview.keys}
        self.start_paint()
        self.preview_note.configure(text=f"Design: {self.design_var.get()} (paint over it, then Upload)")

    def clear_paint(self):
        self.preview.paint = {}
        self.start_paint()

    def upload_paint(self):
        if not self.kb.connected:
            return self.say("not connected")
        leds = map_preview_keys([(i, cx, lab[1]) for i, cx, cy, lab in self.preview.keys])
        colors = {leds[i]: rgb for i, rgb in self.preview.paint.items() if i in leds}
        try:
            r = upload(self.kb, colors)
        except Exception as e:
            r = f"error: {e}"
        self.say(f"per-key upload: {r} ({len(colors)} keys)  ·  writes this hour: "
                 f"{self.kb.guard.used_this_hour}/{self.kb.guard.max_per_hour}")
        if r == "applied":
            self.after(500, self.kb.query)

    # -- state ------------------------------------------------------------
    def editor_state(self) -> State:
        return State(mode=MODES.index(self.mode_var.get()), brightness=int(self.bri_var.get()),
                     speed=int(round(self.spd_var.get())), direction=int(self.dir_var.get()),
                     color=int(self.color_var.get()), custom_rgb=self.custom_rgb)

    def load_editor(self, s: State):
        if 0 <= s.mode < len(MODES):
            self.mode_var.set(MODES[s.mode])
        self.bri_var.set(s.brightness)
        self.spd_var.set(s.speed)
        self.dir_var.set(s.direction)
        self.color_var.set(s.color)
        if s.custom_rgb:
            self.custom_rgb = s.custom_rgb
        self.custom_btn.configure(bg=hexc(self.custom_rgb))

    def describe(self, s: State) -> str:
        if s.mode == 0x33:
            return f"Per-key picture (User Define 1) · brightness {s.brightness}/63"
        mode = MODES[s.mode] if 0 <= s.mode < len(MODES) else f"mode 0x{s.mode:02x}"
        if s.color == CUSTOM_SLOT:
            col = "custom " + (hexc(s.custom_rgb) if s.custom_rgb else "colour")
        elif 0 <= s.color < len(PALETTE):
            col = PALETTE[s.color][0]
        else:
            col = f"colour {s.color}"
        return (f"{mode} · {col} · brightness {s.brightness}/63 · speed {s.speed} · "
                f"{'normal' if s.direction else 'reversed'} direction")

    def connect(self):
        try:
            self.kb.connect()
            self.conn_lbl.configure(text="● connected", foreground="#5fd38d")
        except Exception as e:
            self.conn_lbl.configure(text="● not connected", foreground="#ff6b6b")
            self.say(str(e))

    def on_status(self, st):
        if st is None:
            self.conn_lbl.configure(text="● disconnected", foreground="#ff6b6b")
            return
        self.now_lbl.configure(text="On keyboard: " + self.describe(st))
        if not getattr(self, "_editor_synced", False):
            self._editor_synced = True
            self.load_editor(st)
        if self.preview_note.cget("text").startswith("Showing: keyboard") or not self.preview_note.cget("text"):
            self.show_live()

    def show_live(self):
        if self.kb.state and self.kb.state.mode == 0x33:
            if not self.preview.paint:  # keyboard can't report the picture; assume the heart
                self.heart_template()
            self.preview.show(self.kb.state, heart="paint")
            self.preview_note.configure(text="Showing: per-key picture (last one painted here)")
        elif self.kb.state:
            self.preview.show(self.kb.state)
            self.preview_note.configure(text="Showing: keyboard's current setting (simulated)")
        else:
            self.preview_note.configure(text="Showing: nothing yet (no status from keyboard)")

    def preview_pending(self):
        self.preview.show(self.editor_state())
        self.preview_note.configure(text="Showing: your unsaved edit (not on the keyboard yet)")

    def set_heart(self, kind):
        self.preview.show(self.preview.state, heart=kind)
        self.preview_note.configure(text=f"Showing: {kind} heart concept (preview only)")

    def pick_custom(self):
        c = colorchooser.askcolor(color=hexc(self.custom_rgb), title="Custom colour")
        if c and c[0]:
            self.custom_rgb = tuple(int(v) for v in c[0])
            self.custom_btn.configure(bg=hexc(self.custom_rgb))
            self.color_var.set(CUSTOM_SLOT)
            self.preview_pending()

    def apply(self, state: State | None = None):
        s = state or self.editor_state()
        try:
            r = self.kb.apply(s)
        except Exception as e:
            r = f"error: {e}"
        self.say(f"{r}  ·  writes this hour: {self.kb.guard.used_this_hour}/{self.kb.guard.max_per_hour}")
        if r == "applied":
            self.after(400, self.kb.query)
            self.after(900, lambda: self.check_accepted(s.normalized()))
        return r

    def check_accepted(self, wanted):
        if not self.kb.accepted(wanted):
            self.say("⚠ the keyboard didn't accept that combination - try another "
                     "direction/speed for this effect")

    def say(self, text):
        self.msg.configure(text=text)

    # -- presets / rules --------------------------------------------------
    @staticmethod
    def _load(p, default):
        try:
            return json.loads(p.read_text())
        except Exception:
            return default

    def refresh_presets(self):
        self.preset_list.delete(0, "end")
        for n in self.presets:
            self.preset_list.insert("end", n)
        if hasattr(self, "rule_combo"):
            self.rule_combo.configure(values=list(self.presets))

    def save_preset(self):
        name = self.preset_name.get().strip()
        if not name:
            return self.say("type a preset name first")
        d = asdict(self.editor_state())
        d["custom_rgb"] = list(d["custom_rgb"])
        self.presets[name] = d
        PRESETS_FILE.write_text(json.dumps(self.presets, indent=2))
        self.refresh_presets()
        self.say(f"saved preset '{name}'")

    def _preset_state(self, name) -> State:
        d = dict(self.presets[name])
        d["custom_rgb"] = tuple(d["custom_rgb"])
        return State(**d)

    def load_preset(self):
        sel = self.preset_list.curselection()
        if sel:
            self.load_editor(self._preset_state(self.preset_list.get(sel[0])))
            self.preview_pending()

    def delete_preset(self):
        sel = self.preset_list.curselection()
        if sel:
            self.presets.pop(self.preset_list.get(sel[0]), None)
            PRESETS_FILE.write_text(json.dumps(self.presets, indent=2))
            self.refresh_presets()

    def refresh_rules(self):
        self.rule_list.delete(0, "end")
        for r in self.rules:
            self.rule_list.insert("end", f"{r['process']}  →  {r['preset']}")
        self.rule_combo.configure(values=list(self.presets))

    def add_rule(self):
        if not self.rule_preset.get():
            return self.say("save a preset first, then pick it here")
        self.rules.append({"process": self.rule_proc.get().strip(), "preset": self.rule_preset.get()})
        RULES_FILE.write_text(json.dumps(self.rules, indent=2))
        self.refresh_rules()

    def remove_rule(self):
        sel = self.rule_list.curselection()
        if sel:
            self.rules.pop(sel[0])
            RULES_FILE.write_text(json.dumps(self.rules, indent=2))
            self.refresh_rules()

    def run_rules(self):
        try:
            if self.rules_on.get() and self.rules and self.kb.connected:
                out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True,
                                     text=True, creationflags=0x08000000).stdout.lower()
                running = {line.split('","')[0].strip('"') for line in out.splitlines()}
                hit = next((r for r in self.rules if r["process"].lower() in running
                            and r["preset"] in self.presets), None)
                key = hit["preset"] if hit else None
                if hit and key != self.last_rule:
                    if self.apply(self._preset_state(key)) in ("applied", "already set - no write needed"):
                        self.last_rule = key
                elif not hit:
                    self.last_rule = None
        finally:
            self.after(5000, self.run_rules)


if __name__ == "__main__":
    App().mainloop()
