"""Generates assets/icon.png and icon.ico (purple-blue squircle with a white ring)."""
import pathlib
from PIL import Image, ImageDraw, ImageFilter
OUT = pathlib.Path(__file__).resolve().parents[1] / "src" / "ulh" / "assets"
S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
grad = Image.new("RGBA", (S, S))
px = grad.load()
for y in range(S):
    for x in range(S):
        t = (x + y) / (2 * S)
        px[x, y] = (int(124 + (36 - 124) * t), int(92 + (170 - 92) * t), int(255 + (255 - 255) * t), 255)
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle((40, 40, S - 40, S - 40), radius=230, fill=255)
img.paste(grad, (0, 0), mask)
sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(sh)
d.ellipse((232, 252, 792, 812), fill=(20, 10, 80, 120)); d.ellipse((392, 412, 632, 652), fill=(0, 0, 0, 0))
sh = sh.filter(ImageFilter.GaussianBlur(24))
img.alpha_composite(sh)
d = ImageDraw.Draw(img)
d.ellipse((222, 222, 802, 802), fill=(255, 255, 255, 255))
d.ellipse((392, 392, 632, 632), fill=(0, 0, 0, 0))
# punch the hole through to transparency-looking gradient
hole = grad.crop((392, 392, 632, 632))
m2 = Image.new("L", (240, 240), 0); ImageDraw.Draw(m2).ellipse((0, 0, 239, 239), fill=255)
img.paste(hole, (392, 392), m2)
img.resize((256, 256), Image.LANCZOS).save(OUT / "icon.png")
img.save(OUT / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
