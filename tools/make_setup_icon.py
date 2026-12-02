"""Neutral installer icon: grey rounded square with a white 'download/install' arrow.

Deliberately unbranded so the setup.exe does not look like the RuleForge app.
"""
from __future__ import annotations

import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(HERE, "assets")
os.makedirs(ASSETS, exist_ok=True)

S = 1024
TOP = (110, 119, 133)      # grey
BOTTOM = (48, 56, 70)      # darker grey

mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), radius=int(S * 0.235), fill=255)

grad = Image.new("RGB", (1, S))
for y in range(S):
    t = y / (S - 1)
    grad.putpixel((0, y), tuple(round(TOP[i] + (BOTTOM[i] - TOP[i]) * t) for i in range(3)))
badge = grad.resize((S, S)).convert("RGBA")
badge.putalpha(mask)

canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
canvas.alpha_composite(badge)
draw = ImageDraw.Draw(canvas)

# white down arrow
cx = S // 2
stem_w = int(S * 0.10)
stem_top = int(S * 0.24)
stem_bottom = int(S * 0.55)
draw.rounded_rectangle((cx - stem_w // 2, stem_top, cx + stem_w // 2, stem_bottom),
                       radius=stem_w // 3, fill=(255, 255, 255, 245))
head_w = int(S * 0.15)
draw.polygon([(cx - head_w, stem_bottom - int(S * 0.02)),
              (cx + head_w, stem_bottom - int(S * 0.02)),
              (cx, stem_bottom + int(S * 0.17))], fill=(255, 255, 255, 245))

# tray / baseline
tray_y = int(S * 0.80)
draw.rounded_rectangle((int(S * 0.27), tray_y, int(S * 0.73), tray_y + int(S * 0.055)),
                       radius=int(S * 0.028), fill=(255, 255, 255, 235))

sizes = [256, 128, 64, 48, 32, 24, 16]
frames = [canvas.resize((s, s), Image.LANCZOS) for s in sizes]
frames[0].save(os.path.join(ASSETS, "setup-neutral.ico"), format="ICO",
               sizes=[(s, s) for s in sizes], append_images=frames[1:])
canvas.resize((256, 256), Image.LANCZOS).save(os.path.join(ASSETS, "setup-neutral.png"))
print("wrote assets/setup-neutral.ico")
