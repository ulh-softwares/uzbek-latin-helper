"""Fails with a readable list when the repository is missing project files."""
import pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
REQUIRED = """
run.py ulh.spec requirements.txt build.bat installer/ulh.iss
src/ulh/__init__.py src/ulh/__main__.py src/ulh/app.py src/ulh/engine.py src/ulh/hooks.py src/ulh/i18n.py
src/ulh/office.py src/ulh/settings.py src/ulh/winapi.py
src/ulh/ui/__init__.py src/ulh/ui/main_window.py src/ulh/ui/mascot.py src/ulh/ui/pages.py
src/ulh/ui/paste_dialog.py src/ulh/ui/theme.py src/ulh/ui/typing_tip.py
src/ulh/data/uz_lat.txt src/ulh/data/uz_cyr.txt src/ulh/data/en_top.txt src/ulh/data/foreign_top.txt
src/ulh/data/foreign_sh_ch.txt src/ulh/data/ru_top.txt
src/ulh/assets/icon.png src/ulh/assets/icon.ico src/ulh/assets/check.png
src/ulh/assets/mascot/layout.json src/ulh/assets/mascot/eye_open.png src/ulh/assets/mascot/eye_wink.png
src/ulh/assets/mascot/body_000.png src/ulh/assets/mascot/body_024.png
""".split()
missing = [p for p in REQUIRED if not (ROOT / p).is_file()]
if missing:
    print("MISSING FILES IN THE REPOSITORY (%d):" % len(missing))
    for p in missing:
        print("  -", p)
    print("\nUpload the complete project (use `git push`, not single-file web uploads).")
    sys.exit(1)
print("all %d required files present" % len(REQUIRED))
