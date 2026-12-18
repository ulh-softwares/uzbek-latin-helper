"""Global keyboard + mouse hooks (Windows).

Two features live here:

1. Paste interception - Ctrl+V / Shift+Insert. If the clipboard holds text that may need converting,
   the keystroke is swallowed and handed to the UI thread (dialog or silent conversion). Anything
   else (images, files, English / Russian text, Ctrl+Shift+V "plain paste") passes through untouched.
2. Live typing - on a Latin keyboard layout "sh", "ch", "g'" and "o'" are written as Ş, Ç, Ğ, Ö at
   once and a tooltip offers to undo the last replacement. At the end of a word the typed word is
   re-checked; URLs, English words, camelCase names, etc. are put back the way they were typed.

The hook callbacks do almost no work (Windows silently removes a slow low-level hook), and all
Qt interaction happens through signals.
"""
from __future__ import annotations

import ctypes
import logging
import threading
from dataclasses import dataclass
from typing import List, Optional

from PySide6.QtCore import QObject, Signal

from . import winapi as w
from .engine import APOS_CHARS, Options, quick_candidate, typed_target

log = logging.getLogger("ulh.hooks")

WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN, WM_XBUTTONDOWN = 0x201, 0x204, 0x207, 0x20B
LLKHF_INJECTED = 0x10
VK_LSHIFT, VK_RSHIFT, VK_LCTRL, VK_RCTRL, VK_LALT, VK_RALT, VK_LWIN, VK_RWIN = 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C
_MODS = {VK_LSHIFT, VK_RSHIFT, VK_LCTRL, VK_RCTRL, VK_LALT, VK_RALT, VK_LWIN, VK_RWIN, 0x10, 0x11, 0x12}
_TARGET = {"sh": ("Ş", "ş"), "ch": ("Ç", "ç"), "g": ("Ğ", "ğ"), "o": ("Ö", "ö")}


@dataclass
class Unit:
    orig: str
    shown: str
    replaced: bool = False


class HookBridge(QObject):
    paste_requested = Signal(str)               # clipboard text
    tip_requested = Signal(int, int, int, str, str)   # x, y, caret height, new letter, old letters
    tip_hide = Signal()


if w.IS_WIN:
    from ctypes import wintypes as wt

    class KBDLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                    ("dwExtraInfo", ctypes.c_size_t)]

    class MSLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                    ("dwExtraInfo", ctypes.c_size_t)]

    HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)
    w.user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
    w.user32.SetWindowsHookExW.restype = ctypes.c_void_p
    w.user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wt.WPARAM, wt.LPARAM]
    w.user32.CallNextHookEx.restype = ctypes.c_ssize_t
    w.user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
    w.user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
    w.kernel32.GetModuleHandleW.restype = wt.HMODULE
    w.kernel32.GetCurrentThreadId.restype = wt.DWORD


class InputHooks(threading.Thread):
    def __init__(self, settings, bridge: HookBridge):
        super().__init__(daemon=True, name="ulh-hooks")
        self.s = settings
        self.bridge = bridge
        self.units: List[Unit] = []
        self.manual = False                  # user reverted a letter in this word -> leave the word alone
        self.hwnd = 0
        self.mods = set()
        self.swallow_up = set()
        self.paste_busy = False
        self.tip_visible = False
        self.tip_rect = (0, 0, 0, 0)         # physical px, set by the UI so clicks on the tip are not "mouse clicks"
        self._lock = threading.RLock()
        self._tid = 0
        self._kb = self._ms = None
        self._procs = []

    # ------------------------------------------------------------ lifecycle
    def run(self) -> None:
        if not w.IS_WIN:
            return
        self._tid = w.kernel32.GetCurrentThreadId()
        kb_proc = HOOKPROC(self._kb_proc)
        ms_proc = HOOKPROC(self._ms_proc)
        self._procs = [kb_proc, ms_proc]       # keep references alive
        hmod = w.kernel32.GetModuleHandleW(None)
        self._kb = w.user32.SetWindowsHookExW(13, kb_proc, hmod, 0)
        self._ms = w.user32.SetWindowsHookExW(14, ms_proc, hmod, 0)
        if not self._kb:
            log.error("keyboard hook failed: %s", ctypes.get_last_error())
        msg = wt.MSG()
        while w.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            w.user32.TranslateMessage(ctypes.byref(msg))
            w.user32.DispatchMessageW(ctypes.byref(msg))
        for h in (self._kb, self._ms):
            if h:
                w.user32.UnhookWindowsHookEx(h)

    def stop(self) -> None:
        if w.IS_WIN and self._tid:
            w.user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)     # WM_QUIT

    def paste_done(self) -> None:
        self.paste_busy = False

    # ------------------------------------------------------------ raw callbacks
    def _kb_proc(self, n_code, w_param, l_param):
        try:
            if n_code == 0:
                kb = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if not (kb.flags & LLKHF_INJECTED) and kb.dwExtraInfo != w.EXTRA:
                    if self._on_key(w_param, kb):
                        return 1
        except Exception:                      # never let an exception escape into the OS
            log.exception("keyboard hook error")
        return w.user32.CallNextHookEx(None, n_code, w_param, l_param)

    def _ms_proc(self, n_code, w_param, l_param):
        try:
            if n_code == 0 and w_param in (WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN, WM_XBUTTONDOWN):
                pt = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents.pt
                l, t, r, b = self.tip_rect
                inside = self.tip_visible and l <= pt.x <= r and t <= pt.y <= b
                if not inside:
                    self._reset(hide=True)
        except Exception:
            log.exception("mouse hook error")
        return w.user32.CallNextHookEx(None, n_code, w_param, l_param)

    # ------------------------------------------------------------ key handling
    def _on_key(self, w_param, kb) -> bool:
        vk = kb.vkCode
        down = w_param in (WM_KEYDOWN, WM_SYSKEYDOWN)

        if vk in _MODS:
            (self.mods.add if down else self.mods.discard)(vk)
            if down and vk in (VK_LCTRL, VK_RCTRL, VK_LALT, VK_RALT, VK_LWIN, VK_RWIN, 0x11, 0x12):
                self._reset(hide=True)
            return False
        if not down:
            if vk in self.swallow_up:
                self.swallow_up.discard(vk)
                return True
            return False
        if not self.s.enabled:
            return False

        ctrl = bool(self.mods & {VK_LCTRL, VK_RCTRL, 0x11})
        alt = bool(self.mods & {VK_LALT, VK_RALT, 0x12})
        shift = bool(self.mods & {VK_LSHIFT, VK_RSHIFT, 0x10})
        win = bool(self.mods & {VK_LWIN, VK_RWIN})

        # ---------- paste
        if (vk == w.VK_V and ctrl and not shift and not alt and not win) or \
           (vk == w.VK_INSERT and shift and not ctrl and not alt and not win):
            return self._on_paste(vk)

        if ctrl or alt or win:
            return False
        if w.foreground_is_own_process():
            self._reset(hide=True)
            return False
        return self._on_typing(vk, kb.scanCode, shift)

    # ---------- paste interception
    def _on_paste(self, vk: int) -> bool:
        if self.s.paste_mode == "off" or self.paste_busy:
            return False
        if w.foreground_is_own_process():
            return False
        if self.s.paste_layout == "latin" and w.is_cyrillic_layout(w.foreground_hkl()):
            return False
        text = w.read_clipboard_text()
        if not text or not quick_candidate(text[:300_000]):
            return False
        self.paste_busy = True
        self.swallow_up.add(vk)
        self._reset(hide=True)
        self.bridge.paste_requested.emit(text)
        return True

    # ---------- live typing
    def _opts(self) -> Options:
        return Options(pairs=self.s.pairs())

    def _reset(self, hide: bool = False) -> None:
        with self._lock:
            self.units = []
            self.manual = False
        if hide and self.tip_visible:
            self.tip_visible = False
            self.bridge.tip_hide.emit()

    def _on_typing(self, vk: int, scan: int, shift: bool) -> bool:
        if not self.s.typing_enabled:
            return False
        hwnd = w.foreground_hwnd()
        if hwnd != self.hwnd:
            self.hwnd = hwnd
            self._reset(hide=True)
        hkl = w.foreground_hkl()
        if w.is_cyrillic_layout(hkl):          # the program "sleeps" on Cyrillic layouts
            self._reset(hide=True)
            return False

        with self._lock:
            if vk == w.VK_BACK:
                if self.units:
                    self.units.pop()
                self._hide_tip()
                return False
            if vk in (w.VK_SPACE, w.VK_RETURN, w.VK_TAB):
                swallowed = self._word_end(vk)
                self.units, self.manual = [], False
                self._hide_tip()
                return swallowed
            if vk == w.VK_ESCAPE or 0x21 <= vk <= 0x2F or 0x70 <= vk <= 0x87 or vk in (0x5D, 0xE5):
                self._reset(hide=True)
                return False

            ch = w.vk_to_char(vk, scan, hkl, shift, w.caps_on())
            if ch is None or not ch.isprintable():
                self._reset(hide=True)
                return False

            last = self.units[-1] if self.units else None
            if last and not last.replaced:
                new = key = None
                lo = last.orig.lower()
                if ch in "hH" and lo in ("s", "c") and (("sh" if lo == "s" else "ch") in self.s.pairs()):
                    key = "sh" if lo == "s" else "ch"
                elif ch in APOS_CHARS and lo in ("o", "g") and lo in self.s.pairs():
                    key = lo
                if key:
                    new = _TARGET[key][0 if last.orig.isupper() else 1]
                    w.send_backspace(1)
                    w.send_unicode(new)
                    old = last.orig + ch
                    last.orig, last.shown, last.replaced = old, new, True
                    self.swallow_up.add(vk)
                    self._show_tip(new, old)
                    return True

            self.units.append(Unit(ch, ch))
            self._hide_tip()
            return False

    def _word_end(self, vk: int) -> bool:
        """Called under the lock when space / enter / tab is pressed. Undo replacements that the engine
        says do not belong (URLs, English words, identifiers ...)."""
        if not self.units or self.manual or not self.s.restore_foreign:
            return False
        if not any(u.replaced for u in self.units):
            return False
        orig = "".join(u.orig for u in self.units)
        shown = "".join(u.shown for u in self.units)
        target = typed_target(orig, self._opts())
        if target == shown:
            return False
        w.send_backspace(len(shown))
        w.send_unicode(target)
        w.tap_vk(vk)
        self.swallow_up.add(vk)
        return True

    # ---------- tooltip
    def _show_tip(self, new: str, old: str) -> None:
        if not self.s.tip_enabled:
            return
        x, y, h = w.caret_position()
        self.tip_visible = True
        self.bridge.tip_requested.emit(x, y, h, new, old)

    def _hide_tip(self) -> None:
        if self.tip_visible:
            self.tip_visible = False
            self.bridge.tip_hide.emit()

    def revert_last(self) -> None:
        """Called from the UI thread when the tooltip button is clicked."""
        with self._lock:
            if not self.units or not self.units[-1].replaced:
                return
            u = self.units[-1]
            w.send_backspace(1)
            w.send_unicode(u.orig)
            self.units[-1:] = [Unit(c, c) for c in u.orig]
            self.manual = True
            self.tip_visible = False
