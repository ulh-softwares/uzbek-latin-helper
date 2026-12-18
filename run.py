import os
import sys
import traceback

_SELFTEST_MODULES = ["ulh.app", "ulh.engine", "ulh.office", "ulh.winapi", "ulh.hooks", "ulh.settings", "ulh.i18n",
                     "ulh.ui.theme", "ulh.ui.mascot", "ulh.ui.typing_tip", "ulh.ui.paste_dialog", "ulh.ui.pages",
                     "ulh.ui.main_window"]


def _report(text: str) -> None:
    """Show + save a startup error (the program has no console)."""
    try:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        folder = os.path.join(base, "UzbekLatinHelper")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "startup_error.txt"), "w", encoding="utf-8") as f:
            f.write(text)
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, text[-1800:], "Uzbek Latin Helper - startup error", 0x10)
        except Exception:
            pass


if not getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

try:
    import importlib
    from ulh.app import main
    if "--selftest" in sys.argv:                       # used by the build to make sure nothing is missing
        for m in _SELFTEST_MODULES:
            importlib.import_module(m)
        from ulh.engine import lists
        L = lists()
        assert len(L.ru_top) > 1000 and len(L.en_top) > 1000 and len(L.uz_lat) > 100, "word lists missing"
        from ulh.ui import mascot
        assert (mascot.ASSETS / "layout.json").exists(), "mascot assets missing"
        raise SystemExit(0)
except SystemExit:
    raise
except BaseException:
    root = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    listing = []
    for sub in ("ulh", os.path.join("_internal", "ulh")):
        p = os.path.join(root, sub)
        if os.path.isdir(p):
            listing.append(f"{p}: {sorted(os.listdir(p))[:40]}")
    _report("Startup failed:\n" + traceback.format_exc() + "\nfrozen=%s\nroot=%s\n%s\nsys.path=%s\n" % (
        getattr(sys, "frozen", False), root, "\n".join(listing), sys.path))
    raise SystemExit(1)

raise SystemExit(main())
