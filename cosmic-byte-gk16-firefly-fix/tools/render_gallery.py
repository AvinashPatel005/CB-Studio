"""Render every design in app/designs.py into one gallery image (no device access)."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
from app import ROWS  # noqa: E402
from designs import DESIGNS  # noqa: E402

U, PAD, COLS = 22, 14, 3
KW, KH = int(18.5 * U), int(6.4 * U)
CELL_W, CELL_H = KW + PAD * 2, KH + PAD * 2 + 22


def keys():
    out, y = [], 0
    for r, row in enumerate(ROWS):
        x, yy = 0.0, y + (0.4 if r >= 1 else 0)
        for k in row:
            if k is None:
                x += 1
                continue
            label, w = k
            if label is None:
                x += w
                continue
            out.append((x, yy, w, r, label))
            x += w
        y += 1
    return out


def main():
    ks = keys()
    names = list(DESIGNS)
    rows = (len(names) + COLS - 1) // COLS
    img = Image.new("RGB", (CELL_W * COLS, CELL_H * rows), (14, 15, 19))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("segoeuib.ttf", 14)
    except OSError:
        font = ImageFont.load_default()
    for n, name in enumerate(names):
        ox, oy = (n % COLS) * CELL_W + PAD, (n // COLS) * CELL_H + PAD
        d.text((ox, oy), name, fill=(232, 232, 238), font=font)
        oy += 22
        fn = DESIGNS[name]
        for x, y, w, r, label in ks:
            cx, cy = x + w / 2, y + 0.5
            rgb = tuple(int(max(0, min(255, v))) for v in fn(cx, cy - 0.4 * (r >= 1), r, label))
            d.rounded_rectangle([ox + x * U + 1, oy + y * U + 1, ox + (x + w) * U - 1,
                                 oy + (y + 1) * U - 1], radius=3, fill=rgb)
    out = ROOT / "design_gallery.png"
    img.save(out)
    print(out, len(names), "designs")


if __name__ == "__main__":
    main()
