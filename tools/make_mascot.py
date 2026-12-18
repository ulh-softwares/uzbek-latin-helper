"""Builds animation assets from assets_src/mascot.png (the sprite sheet supplied by the author).

* eye_open.png / eye_wink.png - the two eyeballs, cut out of the sheet
* body_000.png ... body_NNN.png - the fluffy body; frames 1..N are a smooth "hello" wave:
  the hand region is bent around the wrist with a soft-weighted rotation field (no cut-outs, so
  there are no holes or seams and the fur stays continuous).
* layout.json - where the eyes sit relative to the body canvas (taken from the original app)"""
import json, math, pathlib, sys
import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "assets_src" / "mascot.png"
OUT = ROOT / "src" / "ulh" / "assets" / "mascot"
OUT.mkdir(parents=True, exist_ok=True)

im = Image.open(SRC).convert("RGBA")
alpha = np.array(im)[:, :, 3]
lab, n = ndimage.label(alpha > 20)
objs = []
for i in range(1, n + 1):
    ys, xs = np.where(lab == i)
    if len(ys) > 1000:
        objs.append((i, xs.min(), xs.max(), ys.min(), ys.max()))
eyes = sorted([o for o in objs if o[4] < 120], key=lambda o: o[1])      # two small blobs at the top
body = [o for o in objs if o[4] >= 120][0]
pad = 4
def cut(o):
    _, x0, x1, y0, y1 = o
    return im.crop((x0 - pad, y0 - pad, x1 + pad + 1, y1 + pad + 1)), ((x0 + x1) / 2, (y0 + y1) / 2)
(eye_open, c_open), (eye_wink, c_wink) = cut(eyes[0]), cut(eyes[1])
eye_open.save(OUT / "eye_open.png"); eye_wink.save(OUT / "eye_wink.png")

# ring geometry: the enclosed transparent hole gives the centre, the opaque extent the diameter
hole_lab, hn = ndimage.label(alpha < 20)
best = None
for i in range(1, hn + 1):
    ys, xs = np.where(hole_lab == i)
    if ys.min() > 0 and xs.min() > 0 and ys.max() < alpha.shape[0] - 1 and xs.max() < alpha.shape[1] - 1:
        if best is None or len(ys) > best[0]:
            best = (len(ys), xs.mean(), ys.mean())
_, cx, cy = best
row = np.where(alpha[int(cy)] > 20)[0]
ring_right = row.max()
R = ring_right - cx                      # outer radius measured on the right side (left side is covered by the hand)
D = 2 * R

# eye positions measured from the author's current app screenshot (in units of ring diameter)
eye1 = (cx + D * -0.43, cy + D * -0.48)
eye2 = (cx + D * -0.14, cy + D * -0.64)

W, H = 470, 500
canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
body_img = im.crop((0, 0, 512, 512)).copy()
# remove the two eye blobs from the body layer
arr = np.array(body_img)
# keep only the body component (+ a soft fringe); drops the eye blobs AND their faint contact shadows
keep = ndimage.binary_dilation(lab == body[0], iterations=5)
arr[..., 3] = np.where(keep & (arr[..., 3] >= 10), arr[..., 3], 0)   # also drops near-invisible specks
body_arr = arr.astype(np.float32)
body_arr[..., :3] *= body_arr[..., 3:4] / 255.0          # premultiply for clean resampling

pivot = (118.0, 285.0)                                    # wrist
def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

yy, xx = np.mgrid[0:512, 0:512].astype(np.float32)
dist = np.hypot(xx - pivot[0], yy - pivot[1])
weight = smooth(28, 95, dist) * (1 - smooth(112, 150, xx)) * (1 - smooth(310, 350, yy))   # 1 on the hand, 0 on body/feet

def render(angle_deg):
    th = np.deg2rad(angle_deg) * weight                  # per-pixel rotation angle (inverse map)
    dx, dy = xx - pivot[0], yy - pivot[1]
    sx = pivot[0] + dx * np.cos(th) + dy * np.sin(th)
    sy = pivot[1] - dx * np.sin(th) + dy * np.cos(th)
    out = np.stack([ndimage.map_coordinates(body_arr[..., c], [sy, sx], order=1, mode="constant") for c in range(4)], -1)
    a = out[..., 3:4]
    rgb = np.where(a > 0.5, out[..., :3] / np.maximum(a, 1) * 255.0, 0)
    res = np.concatenate([rgb, a], -1).clip(0, 255).astype(np.uint8)
    return Image.fromarray(res, "RGBA").crop((0, 0, W, H))

SCALE = 0.72                                              # shipped size (px) - crisp enough up to ~2x display
def save(img, name):
    img = img.resize((int(W * SCALE), int(H * SCALE)), Image.LANCZOS)
    img.save(OUT / name, optimize=True)

save(render(0), "body_000.png")
FR = 24
for k in range(FR):
    t = k / (FR - 1)
    angle = 16 * math.sin(math.pi * t) * math.sin(4 * math.pi * t)       # two waves, eased in and out
    save(render(angle), f"body_{k + 1:03d}.png")

layout = {"canvas": [int(W * SCALE), int(H * SCALE)], "scale": SCALE, "frames": FR,
          "eye1": [round(eye1[0] * SCALE, 1), round(eye1[1] * SCALE, 1)],
          "eye2": [round(eye2[0] * SCALE, 1), round(eye2[1] * SCALE, 1)],
          "eye_size": [round(eye_open.width * SCALE, 1), round(eye_open.height * SCALE, 1)],
          "feet_y": round(body[4] * SCALE, 1), "center": [round(cx * SCALE, 1), round(cy * SCALE, 1)]}
(OUT / "layout.json").write_text(json.dumps(layout, indent=1))
print(layout)
