import ctypes
import re
import time
from ctypes import wintypes
from bs4 import BeautifulSoup
from PySide6.QtCore import QObject, Signal, QTimer

import keyboard
import win32api
import win32clipboard
import win32con

from .detector import LanguageDetector
from .translit import to_new_alphabet, to_old_alphabet, URL_OR_EMAIL_RE
from .uia_caret import UIACaretInspector

user32 = ctypes.windll.user32

CYRILLIC_HKLS = {0x0419, 0x0843, 0x0422, 0x0423, 0x043F}


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", RECT),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def get_active_layout_info() -> tuple[int, str, bool]:
    hwnd = user32.GetForegroundWindow()
    tid = user32.GetWindowThreadProcessId(hwnd, None)
    hkl = user32.GetKeyboardLayout(tid)
    lang_id = hkl & 0xFFFF
    primary = lang_id & 0x3FF

    if lang_id == 0x0443:
        return lang_id, "UZB (Lotin)", False
    if lang_id == 0x0843:
        return lang_id, "UZB (Kirill)", True
    if primary == 0x19:
        return lang_id, "RUS", True
    if primary == 0x09:
        return lang_id, "ENG", False
    if lang_id in CYRILLIC_HKLS:
        return lang_id, "CYR", True
    return lang_id, f"LAT ({lang_id:04X})", False


def get_caret_or_cursor_screen_pos() -> tuple[int, int]:
    hwnd = user32.GetForegroundWindow()
    tid = user32.GetWindowThreadProcessId(hwnd, None)
    gti = GUITHREADINFO()
    gti.cbSize = ctypes.sizeof(GUITHREADINFO)
    if user32.GetGUIThreadInfo(tid, ctypes.byref(gti)) and gti.hwndCaret:
        pt = POINT(gti.rcCaret.right, gti.rcCaret.top)
        user32.ClientToScreen(gti.hwndCaret, ctypes.byref(pt))
        if pt.x > 0 and pt.y > 0:
            return pt.x, pt.y
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def _build_cf_html(html_body: str) -> bytes:
    prefix = "<html><body><!--StartFragment-->"
    suffix = "<!--EndFragment--></body></html>"
    full = prefix + html_body + suffix
    header_tpl = (
        "Version:0.9\r\n"
        "StartHTML:{start_html:010d}\r\n"
        "EndHTML:{end_html:010d}\r\n"
        "StartFragment:{start_frag:010d}\r\n"
        "EndFragment:{end_frag:010d}\r\n"
    )
    dummy = header_tpl.format(start_html=0, end_html=0, start_frag=0, end_frag=0).encode("utf-8")
    body_bytes = full.encode("utf-8")
    start_html = len(dummy)
    start_frag = start_html + len(prefix.encode("utf-8"))
    end_frag = start_frag + len(html_body.encode("utf-8"))
    end_html = start_html + len(body_bytes)
    header = header_tpl.format(
        start_html=start_html, end_html=end_html, start_frag=start_frag, end_frag=end_frag
    ).encode("utf-8")
    return header + body_bytes


def transform_clipboard_rich_text(to_new: bool, detector: LanguageDetector) -> str | None:
    cf_html_id = win32clipboard.RegisterClipboardFormat("HTML Format")
    plain_text = ""
    raw_html = None

    win32clipboard.OpenClipboard()
    try:
        if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
            plain_text = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT) or ""
        if win32clipboard.IsClipboardFormatAvailable(cf_html_id):
            raw_html = win32clipboard.GetClipboardData(cf_html_id)
    finally:
        win32clipboard.CloseClipboard()

    if not plain_text:
        return None

    fn = (lambda s: to_new_alphabet(s, detector, skip_foreign=True)) if to_new else to_old_alphabet
    new_plain = fn(plain_text)

    new_cf_html = None
    if raw_html:
        try:
            html_str = raw_html.decode("utf-8", errors="replace") if isinstance(raw_html, bytes) else str(raw_html)
            m = re.search(r"<!--StartFragment-->(.*)<!--EndFragment-->", html_str, re.DOTALL)
            frag = m.group(1) if m else html_str
            soup = BeautifulSoup(frag, "html.parser")
            for node in soup.find_all(string=True):
                if node.parent and node.parent.name not in ("script", "style"):
                    node.replace_with(fn(str(node)))
            new_cf_html = _build_cf_html(str(soup))
        except Exception:
            new_cf_html = None

    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32clipboard.CF_UNICODETEXT, new_plain)
        if new_cf_html:
            win32clipboard.SetClipboardData(cf_html_id, new_cf_html)
    finally:
        win32clipboard.CloseClipboard()

    return new_plain


class BackgroundInputMonitor(QObject):
    layout_changed = Signal(str, bool)
    letter_tooltip_requested = Signal(str, str, int, int)
    selection_tooltip_requested = Signal(int, int)
    paste_preview_requested = Signal(str)
    text_converted_for_history = Signal(str)
    _nav_caret_trigger = Signal()

    def __init__(self, detector: LanguageDetector, parent=None) -> None:
        super().__init__(parent)
        self.detector = detector
        self.uia_inspector = UIACaretInspector(detector)
        self.typed_buffer = ""
        self.last_hkl = None
        self.suppress_hook = False
        self.paste_mode = "dialog"
        self.paste_popup_enabled = True
        self._lbtn_was_down = False

        self._caret_check_timer = QTimer(self)
        self._caret_check_timer.setSingleShot(True)
        self._caret_check_timer.setInterval(95)
        self._caret_check_timer.timeout.connect(self._check_uia_caret)
        self._nav_caret_trigger.connect(self._caret_check_timer.start)

        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll_tick)
        self._poll_timer.start(85)

        self._hook_started = False

    def start(self) -> None:
        if self._hook_started:
            return
        self._hook_started = True
        keyboard.hook(self._on_key_event)
        keyboard.add_hotkey("ctrl+v", self._on_ctrl_v, suppress=True)
        keyboard.add_hotkey("ctrl+a", self._on_ctrl_a, suppress=False)

    def stop(self) -> None:
        if self._hook_started:
            keyboard.unhook_all()
            self._hook_started = False

    def _poll_tick(self) -> None:
        lang_id, label, is_cyr = get_active_layout_info()
        if self.last_hkl is None:
            self.last_hkl = lang_id
            self.layout_changed.emit(label, is_cyr)
        elif lang_id != self.last_hkl:
            self.last_hkl = lang_id
            self.typed_buffer = ""
            self.layout_changed.emit(label, is_cyr)

        is_down = bool(win32api.GetAsyncKeyState(win32con.VK_LBUTTON) & 0x8000)
        if self._lbtn_was_down and not is_down and not is_cyr:
            self._caret_check_timer.start()
        self._lbtn_was_down = is_down

    def _check_uia_caret(self) -> None:
        _, _, is_cyr = get_active_layout_info()
        if is_cyr:
            return
        cand = self.uia_inspector.inspect_caret()
        if cand:
            self.letter_tooltip_requested.emit(cand.source_chars, cand.target_chars, cand.x, cand.y)

    def _is_in_url(self) -> bool:
        tail = self.typed_buffer.split()[-1] if self.typed_buffer.split() else ""
        return bool(URL_OR_EMAIL_RE.search(tail) or tail.startswith(("http", "www.")))

    def _on_key_event(self, event: keyboard.KeyboardEvent) -> None:
        if self.suppress_hook or event.event_type != keyboard.KEY_DOWN:
            return
        _, _, is_cyr = get_active_layout_info()
        if is_cyr:
            return

        name = event.name
        if name in ("left", "right", "up", "down", "home", "end"):
            self._nav_caret_trigger.emit()
            return
        if name == "backspace":
            self.typed_buffer = self.typed_buffer[:-1]
            return
        if name in ("space", "enter", "tab"):
            self.typed_buffer += " " if name == "space" else "\n"
            self.typed_buffer = self.typed_buffer[-120:]
            return
        if len(name) == 1:
            self.typed_buffer += name
            self.typed_buffer = self.typed_buffer[-120:]
            self._check_live_pair()

    def _check_live_pair(self) -> None:
        if self._is_in_url():
            return
        word = self.typed_buffer.split()[-1] if self.typed_buffer.split() else ""
        if word and self.detector.is_english_or_foreign_latin_word(word):
            return

        tail2 = self.typed_buffer[-2:]
        pairs = {
            "sh": ("ş", "sh"), "Sh": ("Ş", "Sh"), "SH": ("Ş", "SH"),
            "ch": ("ç", "ch"), "Ch": ("Ç", "Ch"), "CH": ("Ç", "CH"),
        }
        apostrophes = ("'", "`", "‘", "’", "ʻ", "ʼ")
        if tail2 in pairs:
            new_ch, old_ch = pairs[tail2]
            self._replace_last_n(2, new_ch, old_ch)
            return
        if len(tail2) == 2 and tail2[1] in apostrophes and tail2[0] in ("g", "G", "o", "O"):
            mapping = {"g": ("ğ", "g‘"), "G": ("Ğ", "G‘"), "o": ("ö", "o‘"), "O": ("Ö", "O‘")}
            new_ch, old_ch = mapping[tail2[0]]
            self._replace_last_n(2, new_ch, old_ch)

    def _replace_last_n(self, n: int, new_ch: str, old_ch: str) -> None:
        self.suppress_hook = True
        try:
            for _ in range(n):
                keyboard.send("backspace")
            keyboard.write(new_ch)
            self.typed_buffer = self.typed_buffer[:-n] + new_ch
            x, y = get_caret_or_cursor_screen_pos()
            self.letter_tooltip_requested.emit(new_ch, old_ch, x, y)
        finally:
            self.suppress_hook = False

    def replace_before_caret(self, current_chars: str, new_chars: str) -> None:
        self.suppress_hook = True
        try:
            for _ in range(len(current_chars)):
                keyboard.send("backspace")
            keyboard.write(new_chars)
        finally:
            self.suppress_hook = False

    def _on_ctrl_a(self) -> None:
        _, _, is_cyr = get_active_layout_info()
        if is_cyr:
            return
        x, y = get_caret_or_cursor_screen_pos()
        self.selection_tooltip_requested.emit(x, y)

    def _on_ctrl_v(self) -> None:
        text = ""
        try:
            win32clipboard.OpenClipboard()
            if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                text = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT) or ""
        except Exception:
            text = ""
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass

        if text and self.detector.should_show_paste_preview(text):
            if self.paste_mode == "auto":
                converted = transform_clipboard_rich_text(True, self.detector)
                if converted:
                    self.text_converted_for_history.emit(converted)
                self._send_raw_paste()
                return
            if self.paste_popup_enabled:
                self.paste_preview_requested.emit(text)
                return

        self._send_raw_paste()

    def _send_raw_paste(self) -> None:
        self.suppress_hook = True
        try:
            keyboard.send("ctrl+v")
        finally:
            time.sleep(0.05)
            self.suppress_hook = False
