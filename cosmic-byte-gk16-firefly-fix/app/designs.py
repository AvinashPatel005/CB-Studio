"""Static per-key designs. Each design maps (cx, cy, row, label) -> (r, g, b).

cx: key centre in key units from the left (0..18.5), cy: row centre (0.5..6.3),
row: 0 = F-row .. 5 = space row, label: printed key label.
"""
from __future__ import annotations

import colorsys
import math


def _lerp(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def _grad(stops, t):
    """stops: list of (pos, rgb) with pos 0..1."""
    t = max(0.0, min(1.0, t))
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if t <= p1:
            return _lerp(c0, c1, (t - p0) / (p1 - p0 or 1))
    return stops[-1][1]


def _hsv(h, s=1, v=1):
    r, g, b = colorsys.hsv_to_rgb(h % 1, s, v)
    return (r * 255, g * 255, b * 255)


HEART = {1: {"3", "4", "7", "8"}, 2: {"W", "E", "R", "T", "Y", "U", "I"},
         3: {"D", "F", "G", "H", "J"}, 4: {"V", "B"}, 5: {"Space"}}
GAMING = {"W", "A", "S", "D", "Shift", "Ctrl", "Space", "Q", "E", "R", "F",
          "1", "2", "3", "4", "Tab", "▲", "◄", "▼", "►"}


def synthwave(cx, cy, row, label):
    # Diagonal neon: hot pink bottom-left -> purple -> electric cyan top-right.
    t = (cx / 18.5) * 0.65 + (1 - cy / 6.3) * 0.35
    return _grad([(0, (255, 0, 120)), (0.5, (140, 0, 255)), (1, (0, 220, 255))], t)


def sunset(cx, cy, row, label):
    # Sky from deep purple (top) through magenta and orange to gold (bottom).
    return _grad([(0, (90, 0, 200)), (0.35, (255, 0, 140)), (0.7, (255, 80, 0)),
                  (1, (255, 190, 0))], cy / 6.3)


def aurora(cx, cy, row, label):
    # Northern lights: wavy green/teal/violet bands over a dark sky.
    band = math.sin(cx * 0.55 + cy * 0.9)
    t = 0.5 + 0.5 * band
    c = _grad([(0, (0, 255, 120)), (0.5, (0, 170, 255)), (1, (170, 0, 255))], t)
    fade = 0.35 + 0.65 * (1 - cy / 6.3)
    return tuple(v * fade for v in c)


def fire(cx, cy, row, label):
    # Flames: white-yellow at the bottom rows, red tips at the top, with flicker.
    t = 1 - cy / 6.3 + 0.12 * math.sin(cx * 1.7)
    return _grad([(0, (255, 230, 120)), (0.35, (255, 140, 0)), (0.75, (255, 20, 0)),
                  (1, (90, 0, 0))], t)


def love_night(cx, cy, row, label):
    # Hot pink heart on a deep night-blue sky with a few "stars" on the F-row.
    if label in HEART.get(row, ()):
        return (255, 0, 160)
    if row == 0 and label in {"F1", "F4", "F7", "F10", "Pau"}:
        return (200, 200, 255)
    return _grad([(0, (10, 0, 60)), (1, (40, 0, 120))], cy / 6.3)


def love_white(cx, cy, row, label):
    # Same hot pink heart, every other key white.
    if label in HEART.get(row, ()):
        return (255, 0, 160)
    return (255, 255, 255)


def love_inverse(cx, cy, row, label):
    # White heart, every other key hot pink.
    if label in HEART.get(row, ()):
        return (255, 255, 255)
    return (255, 0, 160)


PHOTO_HEART = {1: {"2", "3", "4", "7", "8", "9"},
               2: {"Q", "W", "E", "R", "T", "Y", "U", "I", "O"},
               3: {"S", "D", "F", "G", "H", "J", "K"},
               4: {"C", "V", "B", "N"},
               5: {"Space"}}


def github_upload(cx, cy, row, label):
    # The very first heart (as in the original photo), purple, on very dim white.
    if label in PHOTO_HEART.get(row, ()):
        return (160, 0, 255)
    return (30, 30, 30)


def rainbow(cx, cy, row, label):
    # Classic per-key rainbow, angled slightly.
    return _hsv(cx / 21 + cy / 30)


def gamer(cx, cy, row, label):
    # Gaming keys in red, everything else dim purple, F-row cyan.
    if label in GAMING:
        return (255, 0, 30)
    if row == 0:
        return (0, 180, 255)
    return (40, 0, 90)


def pink_purple(cx, cy, row, label):
    # Soft vertical fade from hot pink (left) to violet (right).
    return _grad([(0, (255, 0, 160)), (1, (120, 0, 255))], cx / 18.5)


# ---------------------------------------------------------------- more designs
ARROWS = {"▲", "◄", "▼", "►"}
NAV = {"Ins", "Hom", "PgU", "Del", "End", "PgD", "Prt", "Scr", "Pau"}
MODS = {"Shift", "Ctrl", "Alt", "Win", "Fn", "App", "Tab", "Caps", "Enter", "Back", "Esc", "Space"}
LETTERS = set("QWERTYUIOPASDFGHJKLZXCVBNM")
DIGITS = set("1234567890")


def ocean(cx, cy, row, label):
    # Deep sea: foam-white top row fading into turquoise and navy depths.
    t = cy / 6.3 + 0.08 * math.sin(cx * 1.1)
    return _grad([(0, (180, 255, 255)), (0.3, (0, 220, 255)), (0.65, (0, 90, 255)),
                  (1, (0, 10, 90))], t)


def vaporwave(cx, cy, row, label):
    # Pastel stripes per row: pink, lilac, sky, mint, peach.
    cols = [(255, 110, 200), (200, 120, 255), (120, 180, 255), (100, 255, 200),
            (255, 180, 120), (255, 110, 200)]
    return cols[row % len(cols)]


def cyberpunk(cx, cy, row, label):
    # Neon yellow letters on deep magenta, cyan modifiers.
    if label in LETTERS:
        return (255, 230, 0)
    if label in MODS or label in ARROWS:
        return (0, 240, 255)
    return (200, 0, 120)


def matrix(cx, cy, row, label):
    # Green "code rain": random-looking brightness columns.
    v = 0.25 + 0.75 * (0.5 + 0.5 * math.sin(cx * 2.3 + cy * 0.7) * math.cos(cx * 0.9))
    return (0, 255 * v, 40 * v)


def galaxy(cx, cy, row, label):
    # Spiral galaxy: bright pink-white core in the middle, violet arms, dark edges.
    d = math.hypot((cx - 9) / 9, (cy - 3) / 3)
    ang = math.atan2(cy - 3, (cx - 9) / 3)
    arm = 0.5 + 0.5 * math.sin(ang * 2 + d * 6)
    core = max(0, 1 - d * 2)
    base = _lerp((40, 0, 140), (220, 0, 255), arm)
    base = _lerp(base, (0, 120, 255), max(0, d - 0.7))
    return _lerp(base, (255, 210, 255), core)


def ice(cx, cy, row, label):
    # Frozen: white centre, icy blue edges.
    d = abs(cx - 9) / 9
    return _grad([(0, (230, 250, 255)), (0.6, (80, 200, 255)), (1, (0, 80, 255))], d)


def lava(cx, cy, row, label):
    # Lava lamp blobs: orange/red with dark crust.
    v = math.sin(cx * 0.8) * math.cos(cy * 1.3) + math.sin((cx + cy) * 0.5)
    t = 0.5 + 0.25 * v
    return _grad([(0, (60, 0, 0)), (0.5, (255, 30, 0)), (1, (255, 180, 0))], t)


def toxic(cx, cy, row, label):
    # Radioactive green to acid yellow, purple modifiers.
    if label in MODS:
        return (150, 0, 255)
    return _grad([(0, (0, 255, 0)), (1, (230, 255, 0))], cx / 18.5)


def ukraine_style_split(cx, cy, row, label):
    # Two-tone split: top half sky blue, bottom half sunflower yellow.
    return (0, 120, 255) if cy < 3.2 else (255, 210, 0)


def india(cx, cy, row, label):
    # Saffron / white / green bands with a blue centre (G H), Tiranga style.
    if label in {"G", "H"}:
        return (0, 40, 255)
    if cy < 2.3:
        return (255, 110, 0)
    if cy < 4.3:
        return (255, 255, 255)
    return (0, 200, 40)


def candy(cx, cy, row, label):
    # Checkerboard of bubblegum pink and mint.
    return (255, 80, 180) if (int(cx) + row) % 2 == 0 else (80, 255, 200)


def peach(cx, cy, row, label):
    # Warm peach to rose gold.
    return _grad([(0, (255, 160, 90)), (1, (255, 60, 120))], (cx / 18.5 + cy / 6.3) / 2)


def mint_choc(cx, cy, row, label):
    # Mint keys with "choc chip" dark brown spots.
    return (60, 20, 0) if math.sin(cx * 3.1 + row * 2.2) > 0.75 else (60, 255, 170)


def bloody(cx, cy, row, label):
    # Dark red with white WASD.
    if label in {"W", "A", "S", "D"}:
        return (255, 255, 255)
    return _grad([(0, (255, 0, 0)), (1, (80, 0, 0))], cy / 6.3)


def valorant(cx, cy, row, label):
    # Valorant-ish palette: red-coral with off-white ability keys.
    if label in {"Q", "E", "C", "X", "W", "A", "S", "D", "Space", "Shift", "Ctrl"}:
        return (255, 240, 230)
    return (255, 40, 60)


def typist(cx, cy, row, label):
    # Home row highlighted: F and J brightest, rest soft white.
    if label in {"F", "J"}:
        return (255, 0, 160)
    if row == 3 and label in LETTERS | {";"}:
        return (180, 120, 255)
    return (90, 90, 110)


def zones(cx, cy, row, label):
    # Functional colour zones: letters, digits, mods, F-row, nav, arrows.
    if label in ARROWS:
        return (255, 0, 0)
    if label in NAV:
        return (255, 140, 0)
    if row == 0:
        return (0, 200, 255)
    if label in DIGITS:
        return (255, 0, 200)
    if label in MODS:
        return (140, 0, 255)
    return (255, 255, 255)


def heart_rainbow(cx, cy, row, label):
    # Rainbow heart on black.
    if label in HEART.get(row, ()):
        return _hsv(cx / 12)
    return (0, 0, 0)


def heart_outline(cx, cy, row, label):
    # Only the heart's border keys lit (hollow heart), soft purple background.
    border = {1: {"3", "4", "7", "8"}, 2: {"W", "I"}, 3: {"D", "J"}, 4: {"V", "B"}, 5: {"Space"}}
    if label in border.get(row, ()):
        return (255, 0, 160)
    return (25, 0, 50)


def two_hearts(cx, cy, row, label):
    # Two small hearts: pink on the left, purple on the right.
    left = {1: {"2", "4"}, 2: {"Q", "W", "E", "R"}, 3: {"S", "D", "F"}, 4: {"X", "C"}}
    right = {1: {"8", "0"}, 2: {"U", "I", "O", "P"}, 3: {"J", "K", "L"}, 4: {"M", ","}}
    if label in left.get(row, ()):
        return (255, 0, 160)
    if label in right.get(row, ()):
        return (150, 0, 255)
    return (0, 0, 0)


def smile(cx, cy, row, label):
    # Yellow smiley face: eyes on E and I, smile across X-C-V-B-N-M-, with corners.
    eyes = {2: {"E", "I"}}
    mouth = {3: {"S", "K"}, 4: {"X", "C", "V", "B", "N", "M"}}
    if label in eyes.get(row, ()) or label in mouth.get(row, ()):
        return (0, 0, 0)
    if 1 <= row <= 4 and 1.5 <= cx <= 11:
        return (255, 200, 0)
    return (0, 0, 0)


def creeper(cx, cy, row, label):
    # Green face with a dark pixel-art pattern (blocky game style).
    face = {2: {"W", "E", "U", "I"}, 3: {"F", "G", "H"}, 4: {"C", "V", "B", "N"}}
    if label in face.get(row, ()):
        return (0, 30, 0)
    shade = 0.6 + 0.4 * (0.5 + 0.5 * math.sin(cx * 4.7 + row * 3.1))
    return (40 * shade, 255 * shade, 40 * shade)


def police(cx, cy, row, label):
    # Left half red, right half blue.
    return (255, 0, 0) if cx < 9.25 else (0, 40, 255)


def golden(cx, cy, row, label):
    # Luxury: gold everywhere, white Esc / Enter / Space accents.
    if label in {"Esc", "Enter", "Space"}:
        return (255, 255, 255)
    return _grad([(0, (255, 200, 40)), (1, (255, 120, 0))], cy / 6.3)


def stealth(cx, cy, row, label):
    # Very dim deep red everywhere except WASD + arrows for night gaming.
    if label in {"W", "A", "S", "D"} | ARROWS:
        return (255, 0, 0)
    return (25, 0, 0)


def cotton_candy(cx, cy, row, label):
    # Diagonal pastel pink <-> baby blue.
    t = 0.5 + 0.5 * math.sin((cx + cy * 1.5) * 0.45)
    return _lerp((255, 120, 210), (110, 200, 255), t)


def northern_sky(cx, cy, row, label):
    # Dark sky with bright "star" keys scattered.
    if math.sin(cx * 7.3 + row * 11.1) > 0.85:
        return (255, 255, 220)
    return _grad([(0, (0, 0, 70)), (1, (40, 0, 90))], cy / 6.3)


DESIGNS = {
    "Synthwave": synthwave,
    "Sunset": sunset,
    "Aurora": aurora,
    "Fire": fire,
    "Love at night": love_night,
    "Love at night v2 (white)": love_white,
    "Love at night v3 (inverse)": love_inverse,
    "GitHub upload": github_upload,
    "Pink to purple": pink_purple,
    "Rainbow": rainbow,
    "Gamer (WASD)": gamer,
    # --- hearts & cute
    "Rainbow heart": heart_rainbow,
    "Two hearts": two_hearts,
    "Cotton candy": cotton_candy,
    "Candy checkers": candy,
    "Peach": peach,
    "Mint choc chip": mint_choc,
    # --- vibes
    "Ocean": ocean,
    "Vaporwave": vaporwave,
    "Cyberpunk": cyberpunk,
    "Matrix": matrix,
    "Galaxy": galaxy,
    "Ice": ice,
    "Lava lamp": lava,
    "Toxic": toxic,
    "Starry night": northern_sky,
    "Golden": golden,
    "Tiranga": india,
    "Sky & sun split": ukraine_style_split,
    "Red / blue split": police,
    # --- gaming & work
    "Valorant-ish": valorant,
    "Bloody WASD": bloody,
    "Stealth night": stealth,
    "Block face": creeper,
    "Typist home row": typist,
    "Colour zones": zones,
}
