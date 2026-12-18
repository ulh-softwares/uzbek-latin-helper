"""Thin ctypes layer over the Win32 calls the program needs.

Everything degrades to harmless stubs on non-Windows systems so the engine, the UI and the tests
can be imported anywhere."""
from __future__ import annotations

import ctypes
import os
import sys
import time
from typing import Optional, Tuple

IS_WIN = sys.platform == "win32"
EXTRA = 0x554C4831            # "ULH1": marks keystrokes injected by this program

VK_BACK, VK_TAB, VK_RETURN, VK_ESCAPE, VK_SPACE, VK_INSERT = 0x08, 0x09, 0x0D, 0x1B, 0x20, 0x2D
VK_SHIFT, VK_CONTROL, VK_MENU, VK_CAPITAL, VK_V = 0x10, 0x11, 0x12, 0x14, 0x56

if IS_WIN:
    from ctypes import wintypes as wt

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
    ULONG_PTR = ctypes.c_size_t
    LRESULT = ctypes.c_ssize_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                    ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                    ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]

    class _U(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wt.DWORD), ("u", _U)]

    class GUITHREADINFO(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("flags", wt.DWORD), ("hwndActive", wt.HWND), ("hwndFocus", wt.HWND),
                    ("hwndCapture", wt.HWND), ("hwndMenuOwner", wt.HWND), ("hwndMoveSize", wt.HWND),
                    ("hwndCaret", wt.HWND), ("rcCaret", wt.RECT)]

    user32.GetForegroundWindow.restype = wt.HWND
    user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    user32.GetWindowThreadProcessId.restype = wt.DWORD
    user32.GetKeyboardLayout.argtypes = [wt.DWORD]
    user32.GetKeyboardLayout.restype = ctypes.c_void_p
    user32.GetKeyState.argtypes = [ctypes.c_int]
    user32.GetKeyState.restype = ctypes.c_short
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.ToUnicodeEx.argtypes = [wt.UINT, wt.UINT, ctypes.POINTER(ctypes.c_ubyte), wt.LPWSTR, ctypes.c_int,
                                   wt.UINT, ctypes.c_void_p]
    user32.ToUnicodeEx.restype = ctypes.c_int
    user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wt.UINT
    user32.OpenClipboard.argtypes = [wt.HWND]
    user32.OpenClipboard.restype = wt.BOOL
    user32.CloseClipboard.restype = wt.BOOL
    user32.GetClipboardData.argtypes = [wt.UINT]
    user32.GetClipboardData.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.GetGUIThreadInfo.argtypes = [wt.DWORD, ctypes.POINTER(GUITHREADINFO)]
    user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
    user32.SetForegroundWindow.argtypes = [wt.HWND]
    user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    dwmapi.DwmSetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]


# ---------------------------------------------------------------- layout
_CYR_PRIMARY = {0x19, 0x22, 0x23, 0x02, 0x2F, 0x3F, 0x40, 0x28, 0x50, 0x44, 0x6D, 0x85}
_CYR_LANGID = {0x0843, 0x0C1A, 0x1C1A, 0x201A, 0x281A}   # uz-Cyrl, sr-Cyrl, bs-Cyrl ...


def foreground_hwnd() -> int:
    return int(user32.GetForegroundWindow() or 0) if IS_WIN else 0


def foreground_hkl() -> int:
    if not IS_WIN:
        return 0x0409
    hwnd = user32.GetForegroundWindow()
    tid = user32.GetWindowThreadProcessId(hwnd, None)
    return int(user32.GetKeyboardLayout(tid) or 0)


def is_cyrillic_layout(hkl: int) -> bool:
    langid = hkl & 0xFFFF
    return (langid & 0x3FF) in _CYR_PRIMARY or langid in _CYR_LANGID


def foreground_is_own_process() -> bool:
    if not IS_WIN:
        return False
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    return pid.value == os.getpid()


def vk_to_char(vk: int, scan: int, hkl: int, shift: bool, caps: bool) -> Optional[str]:
    """Character a key would produce on the *foreground* layout, without disturbing dead-key state."""
    if not IS_WIN:
        return None
    ks = (ctypes.c_ubyte * 256)()
    if shift:
        ks[VK_SHIFT] = 0x80
    if caps:
        ks[VK_CAPITAL] = 0x01
    buf = ctypes.create_unicode_buffer(8)
    n = user32.ToUnicodeEx(vk, scan, ks, buf, 8, 0x4, hkl)     # flag 4: do not change keyboard state
    return buf[0] if n == 1 else None


def caps_on() -> bool:
    return bool(IS_WIN and (user32.GetKeyState(VK_CAPITAL) & 1))


def key_physically_down(vk: int) -> bool:
    return bool(IS_WIN and (user32.GetAsyncKeyState(vk) & 0x8000))


# ---------------------------------------------------------------- sending
def _kb(vk=0, scan=0, flags=0):
    i = INPUT()
    i.type = 1
    i.ki = KEYBDINPUT(vk, scan, flags, 0, EXTRA)
    return i


def _send(items) -> None:
    if not IS_WIN or not items:
        return
    arr = (INPUT * len(items))(*items)
    user32.SendInput(len(items), arr, ctypes.sizeof(INPUT))


def send_unicode(text: str) -> None:
    data = text.encode("utf-16-le")
    units = [int.from_bytes(data[i:i + 2], "little") for i in range(0, len(data), 2)]
    items = []
    for u in units:
        items.append(_kb(0, u, 0x0004))
        items.append(_kb(0, u, 0x0004 | 0x0002))
    _send(items)


def send_backspace(n: int = 1) -> None:
    items = []
    for _ in range(n):
        items.append(_kb(VK_BACK, 0, 0))
        items.append(_kb(VK_BACK, 0, 0x0002))
    _send(items)


def tap_vk(vk: int) -> None:
    _send([_kb(vk, 0, 0), _kb(vk, 0, 0x0002)])


def send_ctrl_v() -> None:
    items = []
    ctrl_held = key_physically_down(VK_CONTROL)
    if not ctrl_held:
        items.append(_kb(VK_CONTROL, 0, 0))
    items += [_kb(VK_V, 0, 0), _kb(VK_V, 0, 0x0002)]
    if not ctrl_held:
        items.append(_kb(VK_CONTROL, 0, 0x0002))
    _send(items)


# ---------------------------------------------------------------- clipboard / windows
def read_clipboard_text() -> Optional[str]:
    if not IS_WIN:
        return None
    for _ in range(6):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.01)
    else:
        return None
    try:
        h = user32.GetClipboardData(13)           # CF_UNICODETEXT
        if not h:
            return None
        p = kernel32.GlobalLock(h)
        if not p:
            return None
        try:
            return ctypes.wstring_at(p)
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def caret_position() -> Tuple[int, int, int]:
    """(x, y_top, height) of the text caret in physical screen pixels; falls back to the mouse pointer."""
    if IS_WIN:
        gti = GUITHREADINFO()
        gti.cbSize = ctypes.sizeof(GUITHREADINFO)
        tid = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
        if user32.GetGUIThreadInfo(tid, ctypes.byref(gti)) and gti.hwndCaret:
            pt = wt.POINT(gti.rcCaret.left, gti.rcCaret.top)
            user32.ClientToScreen(gti.hwndCaret, ctypes.byref(pt))
            return pt.x, pt.y, max(gti.rcCaret.bottom - gti.rcCaret.top, 16)
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y, 20
    return 100, 100, 20


def set_foreground(hwnd: int) -> None:
    if IS_WIN and hwnd:
        user32.SetForegroundWindow(hwnd)


def make_noactivate(hwnd: int) -> None:
    """Tool-tip style window: clickable but never steals keyboard focus."""
    if not IS_WIN:
        return
    GWL_EXSTYLE, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW = -20, 0x08000000, 0x00000080
    ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)


def set_dark_titlebar(hwnd: int, dark: bool) -> None:
    if not IS_WIN:
        return
    v = ctypes.c_int(1 if dark else 0)
    for attr in (20, 19):                         # DWMWA_USE_IMMERSIVE_DARK_MODE (new / old id)
        dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))


# ---------------------------------------------------------------- autostart
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_NAME = "UzbekLatinHelper"


def autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --autostart'
    pyw = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{pyw}" -m ulh --autostart'


def get_autostart() -> bool:
    if not IS_WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
            winreg.QueryValueEx(k, _RUN_NAME)
            return True
    except OSError:
        return False


def set_autostart(on: bool) -> None:
    if not IS_WIN:
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, _RUN_NAME, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(k, _RUN_NAME)
            except OSError:
                pass
