# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec: bundles every ulh.* module explicitly, so the build does not depend on
# command-line flags such as --paths.
import os
from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(SPECPATH)
SRC = os.path.join(ROOT, "src")

# collect_submodules needs the package on sys.path while the spec runs:
import sys
sys.path.insert(0, SRC)
hidden = collect_submodules("ulh")

a = Analysis(
    [os.path.join(ROOT, "run.py")],
    pathex=[SRC],
    binaries=[],
    datas=[
        (os.path.join(SRC, "ulh", "data"), os.path.join("ulh", "data")),
        (os.path.join(SRC, "ulh", "assets"), os.path.join("ulh", "assets")),
    ],
    hiddenimports=hidden + ["lxml.etree", "lxml._elementpath"],
    excludes=["tkinter", "numpy", "scipy"],
    noarchive=False,
)
_bundled = {m[0] for m in a.pure}
_missing = sorted(set(hidden + ["ulh.app"]) - _bundled)
if _missing:
    raise SystemExit("BUILD ERROR: modules missing from the bundle: %s (is src/ulh/app.py in the repository?)" % _missing)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="UzbekLatinHelper",
    console=False,
    icon=os.path.join(SRC, "ulh", "assets", "icon.ico"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="UzbekLatinHelper")
