"""Generate the RuleForge icon (no reuse of the original RuleForge artwork).

Design: rounded-square gradient badge (blue -> violet) with a white "rule card"
glyph: a stacked list of three bars plus a forge spark accent. Drawn at 4x and
downsampled so the small sizes stay crisp.
"""
from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(HERE, "assets")
os.makedirs(ASSETS, exist_ok=True)

S = 1024
TOP = (64, 132, 255)      # #4084ff
BOTTOM = (124, 76, 255)   # #7c4cff
SPARK = (255, 176, 64)    # amber forge spark


def circular_mask(size: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    return mask


def vertical_gradient(size: int, top, bottom) -> Image.Image:
    grad = Image.new("RGB", (1, size))
    for y in range(size):
        t = y / (size - 1)
        grad.putpixel((0, y), (
            round(top[0] + (bottom[0] - top[0]) * t),
            round(top[1] + (bottom[1] - top[1]) * t),
            round(top[2] + (bottom[2] - top[2]) * t),
        ))
    return grad.resize((size, size))


canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
badge = vertical_gradient(S, TOP, BOTTOM)
badge.putalpha(circular_mask(S))
canvas.alpha_composite(badge)

draw = ImageDraw.Draw(canvas)

# soft inner highlight along the top edge
highlight = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(highlight).ellipse(
    (int(S * 0.06), int(S * 0.03), int(S * 0.94), int(S * 0.60)),
    fill=(255, 255, 255, 26))
canvas.alpha_composite(highlight)

# --- glyph: rule card -------------------------------------------------------
card_x0, card_y0 = int(S * 0.235), int(S * 0.215)
card_x1, card_y1 = int(S * 0.765), int(S * 0.785)
card_r = int(S * 0.075)
draw.rounded_rectangle((card_x0, card_y0, card_x1, card_y1), radius=card_r,
                       outline=(255, 255, 255, 235), width=int(S * 0.038))

bar_h = int(S * 0.052)
bar_r = bar_h // 2
left = card_x0 + int(S * 0.085)
widths = [0.60, 0.44, 0.60]
ys = [card_y0 + int(S * 0.115), card_y0 + int(S * 0.245), card_y0 + int(S * 0.375)]
for width_ratio, y in zip(widths, ys):
    right = left + int((card_x1 - card_x0 - int(S * 0.17)) * width_ratio)
    draw.rounded_rectangle((left, y, right, y + bar_h), radius=bar_r,
                           fill=(255, 255, 255, 240))

# small accent dot on the right of the middle bar (the "match" marker)
dot_y = ys[1] + bar_h // 2
dot_r = int(S * 0.032)
draw.ellipse((card_x1 - int(S * 0.175) - dot_r, dot_y - dot_r,
              card_x1 - int(S * 0.175) + dot_r, dot_y + dot_r),
             fill=(255, 255, 255, 240))

# --- forge spark ------------------------------------------------------------
spark = Image.new("RGBA", (S, S), (0, 0, 0, 0))
sdraw = ImageDraw.Draw(spark)
cx, cy = int(S * 0.795), int(S * 0.205)
outer = int(S * 0.105)
inner = int(S * 0.042)
points = []
for i in range(8):
    angle = (3.141592653589793 / 4) * i
    radius = outer if i % 2 == 0 else inner
    import math
    points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
sdraw.polygon(points, fill=SPARK + (255,))
spark = spark.filter(ImageFilter.GaussianBlur(1.2))
canvas.alpha_composite(spark)

# --- outputs ----------------------------------------------------------------
canvas.resize((256, 256), Image.LANCZOS).save(os.path.join(ASSETS, "icon-256.png"))
sizes = [256, 128, 64, 48, 32, 24, 16]
frames = [canvas.resize((size, size), Image.LANCZOS) for size in sizes]
frames[0].save(os.path.join(ASSETS, "ruleforge.ico"), format="ICO",
               sizes=[(s, s) for s in sizes], append_images=frames[1:])

# preview sheet: every size on dark and light backgrounds
sheet = Image.new("RGB", (760, 300), (18, 24, 35))
x = 24
for size in (256, 128, 64, 48, 32, 24, 16):
    frame = canvas.resize((size, size), Image.LANCZOS)
    sheet.paste(frame, (x, 22), frame)
    x += size + 26
light = Image.new("RGB", (760, 150), (240, 244, 250))
x = 24
for size in (256, 128, 64, 48, 32, 24, 16):
    frame = canvas.resize((size, size), Image.LANCZOS)
    light.paste(frame, (x, 20), frame)
    x += size + 26
sheet.paste(light, (0, 150))
sheet.save(os.path.join(ASSETS, "icon-preview.png"))
print("wrote", os.path.join(ASSETS, "ruleforge.ico"))
