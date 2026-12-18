"""Persistent settings + clipboard history (JSON files in %APPDATA%\\UzbekLatinHelper)."""
from __future__ import annotations

import json
import locale
import os
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable, List

DATA_NAME = "UzbekLatinHelper"
HISTORY_MIN, HISTORY_MAX = 25, 100


def data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    d = Path(base) / DATA_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def _default_lang() -> str:
    try:
        loc = (locale.getdefaultlocale()[0] or "").lower()
    except Exception:
        loc = ""
    return "ru" if loc.startswith(("ru", "uz")) else "en"


DEFAULTS = {
    "language": _default_lang(),        # ru | en  (applied on next start)
    "theme": "system",                  # system | light | dark
    "autostart": False,
    "start_hidden": True,               # when launched by autostart
    "close_to_tray": True,
    "enabled": True,                    # global on/off (tray)
    # paste
    "paste_mode": "ask",                # ask = always show dialog | auto = convert silently | off
    "paste_layout": "latin",            # latin = only on Latin keyboard layouts | any
    # typing
    "typing_enabled": True,
    "tip_enabled": True,
    "tip_seconds": 3.0,
    "restore_foreign": True,
    "pair_sh": True, "pair_ch": True, "pair_g": True, "pair_o": True,
    # history
    "history_limit": 25,
    "history_persist": True,
    # files
    "out_mode": "same",                 # same folder | custom
    "out_dir": "",
    "out_suffix": "_new",
    "out_original": True,
    "out_pdf": True,
    # ui
    "mascot_anim": True,
}


class Settings:
    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "settings.json"
        self._v = dict(DEFAULTS)
        self._cb: List[Callable[[str, object], None]] = []
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            for k, v in raw.items():
                if k in DEFAULTS and type(v) is type(DEFAULTS[k]):
                    self._v[k] = v
        except Exception:
            pass
        self._v["history_limit"] = max(HISTORY_MIN, min(HISTORY_MAX, int(self._v["history_limit"])))

    def save(self) -> None:
        try:
            self.path.write_text(json.dumps(self._v, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            pass

    def __getattr__(self, k):
        if k.startswith("_") or k not in DEFAULTS:
            raise AttributeError(k)
        return self._v[k]

    def get(self, k):
        return self._v[k]

    def set(self, k: str, v) -> None:
        if k == "history_limit":
            v = max(HISTORY_MIN, min(HISTORY_MAX, int(v)))
        if self._v.get(k) == v:
            return
        self._v[k] = v
        self.save()
        for cb in list(self._cb):
            cb(k, v)

    def on_change(self, cb) -> None:
        self._cb.append(cb)

    def pairs(self):
        from .engine import ALL_PAIRS
        return frozenset(p for p, key in (("sh", "pair_sh"), ("ch", "pair_ch"), ("g", "pair_g"), ("o", "pair_o")) if self._v[key])


class History:
    """Converted texts, newest first. Limit is 25..100 (configurable)."""

    def __init__(self, settings: Settings, path: Path | None = None):
        self.s = settings
        self.path = path or data_dir() / "history.json"
        self.items: List[dict] = []
        self._lock = threading.Lock()
        if settings.history_persist:
            try:
                self.items = json.loads(self.path.read_text(encoding="utf-8"))[: settings.history_limit]
            except Exception:
                self.items = []

    def add(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        with self._lock:
            if self.items and self.items[0]["text"] == text:
                return
            self.items.insert(0, {"t": datetime.now().isoformat(timespec="seconds"), "text": text})
            del self.items[self.s.history_limit:]
            self._save()

    def trim(self) -> None:
        with self._lock:
            del self.items[self.s.history_limit:]
            self._save()

    def remove(self, index: int) -> None:
        with self._lock:
            if 0 <= index < len(self.items):
                del self.items[index]
                self._save()

    def clear(self) -> None:
        with self._lock:
            self.items.clear()
            self._save()

    def _save(self) -> None:
        try:
            if self.s.history_persist:
                self.path.write_text(json.dumps(self.items, ensure_ascii=False), encoding="utf-8")
            elif self.path.exists():
                self.path.unlink()
        except Exception:
            pass
