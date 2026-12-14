import sys
from pathlib import Path
from PIL import Image

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
ASSETS_DIR = BASE_DIR / "assets"


def ensure_assets() -> tuple[Path, Path, Path]:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    fav_png = ASSETS_DIR / "favicon.png"
    fav_ico = ASSETS_DIR / "favicon.ico"
    mascot_png = ASSETS_DIR / "mascot.png"
    mascot_sleep = ASSETS_DIR / "mascot_sleep.png"

    if fav_png.exists() and not fav_ico.exists():
        im = Image.open(fav_png).convert("RGBA")
        im.save(
            fav_ico,
            format="ICO",
            sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
        )

    if mascot_png.exists() and not mascot_sleep.exists():
        im = Image.open(mascot_png).convert("RGBA")
        w, h = im.size
        if (w, h) == (512, 512):
            closed_eye = im.crop((256, 24, 346, 122)).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            sleep_im = im.copy()
            transparent_patch = Image.new("RGBA", (90, 98), (0, 0, 0, 0))
            sleep_im.paste(transparent_patch, (166, 24))
            sleep_im.paste(closed_eye, (166, 24), closed_eye)
            sleep_im.save(mascot_sleep)
        else:
            im.save(mascot_sleep)

    return fav_ico, mascot_png, mascot_sleep
