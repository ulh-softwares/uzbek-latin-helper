import json
import sys
from dataclasses import dataclass, asdict
from pathlib import Path

APP_DIR = Path.home() / ".uzbek_latin_helper"
SETTINGS_FILE = APP_DIR / "settings.json"
HISTORY_FILE = APP_DIR / "clipboard_history.json"


@dataclass
class AppSettings:
    language: str = "uz"
    theme: str = "system"
    paste_mode: str = "dialog"
    paste_popup_enabled: bool = True
    clipboard_limit: int = 25
    autostart: bool = False


def load_settings() -> AppSettings:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    if SETTINGS_FILE.exists():
        try:
            data = json.loads(SETTINGS_FILE.read_text("utf-8"))
            s = AppSettings(**{k: v for k, v in data.items() if k in AppSettings.__dataclass_fields__})
            s.clipboard_limit = max(25, min(100, int(s.clipboard_limit)))
            return s
        except Exception:
            pass
    return AppSettings()


def save_settings(s: AppSettings) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    s.clipboard_limit = max(25, min(100, int(s.clipboard_limit)))
    SETTINGS_FILE.write_text(json.dumps(asdict(s), ensure_ascii=False, indent=2), "utf-8")


def set_windows_autostart(enabled: bool) -> None:
    if sys.platform != "win32":
        return
    try:
        import winreg
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                exe = f'"{sys.executable}" "{Path(__file__).resolve().parent.parent / "main.py"}"'
                if getattr(sys, "frozen", False):
                    exe = f'"{sys.executable}"'
                winreg.SetValueEx(key, "UzbekLatinHelper", 0, winreg.REG_SZ, exe)
            else:
                try:
                    winreg.DeleteValue(key, "UzbekLatinHelper")
                except FileNotFoundError:
                    pass
    except Exception:
        pass
