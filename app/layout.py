"""TKL key layout of the CB-GK-16, shared by the app and the tools."""
from __future__ import annotations

# (label, width in key units); None = 1-unit gap, (None, w) = gap of width w.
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


def keys() -> list[dict]:
    """Every key: label, row, and top-left x / y and width in key units.
    Rows below the F-row sit 0.4 units lower, as on the real board."""
    out = []
    for r, row in enumerate(ROWS):
        x, y = 0.0, r + (0.4 if r >= 1 else 0)
        for k in row:
            if k is None:
                x += 1
                continue
            label, w = k
            if label is not None:
                out.append({"label": label, "row": r, "x": x, "y": y, "w": w})
            x += w
    return out
