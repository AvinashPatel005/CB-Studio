"""Render every design in app/designs.py into one gallery image (no device access)."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
from designs import DESIGNS  # noqa: E402
from layout import keys as layout_keys  # noqa: E402

U, PAD, COLS = 22, 14, 3
KW, KH = int(18.5 * U), int(6.4 * U)
CELL_W, CELL_H = KW + PAD * 2, KH + PAD * 2 + 22


def main():
    ks = layout_keys()
    names = list(DESIGNS)
    rows = (len(names) + COLS - 1) // COLS
    img = Image.new("RGB", (CELL_W * COLS, CELL_H * rows), (14, 15, 19))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/HelveticaNeue.ttc", 14, index=1)
    except OSError:
        font = ImageFont.load_default()
    for n, name in enumerate(names):
        ox, oy = (n % COLS) * CELL_W + PAD, (n // COLS) * CELL_H + PAD
        d.text((ox, oy), name, fill=(232, 232, 238), font=font)
        oy += 22
        fn = DESIGNS[name]
        for k in ks:
            x, y, w, r = k["x"], k["y"], k["w"], k["row"]
            rgb = tuple(int(max(0, min(255, v))) for v in fn(x + w / 2, r + 0.5, r, k["label"]))
            d.rounded_rectangle([ox + x * U + 1, oy + y * U + 1, ox + (x + w) * U - 1,
                                 oy + (y + 1) * U - 1], radius=3, fill=rgb)
    out = ROOT / "design_gallery.png"
    img.save(out)
    print(out, len(names), "designs")


if __name__ == "__main__":
    main()
