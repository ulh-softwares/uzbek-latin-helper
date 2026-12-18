"""Simulates the live-typing state machine with a fake keyboard + text field (runs on any OS)."""
import sys, pathlib, types
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from ulh import winapi as w
from ulh.hooks import InputHooks, HookBridge
from ulh.settings import Settings
from PySide6.QtCore import QCoreApplication
QCoreApplication([])

field = []                 # the "text box"
cur = {"ch": ""}
log = {"tips": 0}
w.foreground_hwnd = lambda: 1
w.foreground_hkl = lambda: 0x0409
w.foreground_is_own_process = lambda: False
w.caps_on = lambda: False
w.caret_position = lambda: (10, 10, 16)
w.vk_to_char = lambda vk, scan, hkl, shift, caps: cur["ch"]
w.send_backspace = lambda n=1: [field.pop() for _ in range(n)]
w.send_unicode = lambda t: field.extend(t)
w.tap_vk = lambda vk: field.append(" " if vk == 0x20 else "\n")

s = Settings(pathlib.Path("/tmp/ulh_test_settings.json"))
br = HookBridge(); br.tip_requested.connect(lambda *a: log.__setitem__("tips", log["tips"] + 1))
h = InputHooks(s, br)

def key(ch):
    cur["ch"] = ch
    vk = {" ": 0x20, "\n": 0x0D}.get(ch, ord(ch.upper()) if ch.isalnum() else 0xDE)
    kb = types.SimpleNamespace(vkCode=vk, scanCode=0)
    if not h._on_key(0x100, kb):
        field.append(ch)
    h._on_key(0x101, kb)

def type_(t):
    for c in t: key(c)

fails = 0
def check(typed, expected):
    global fails
    field.clear(); h._reset()
    type_(typed)
    got = "".join(field); ok = got == expected; fails += not ok
    print("OK  " if ok else "FAIL", repr(typed), "->", repr(got), "" if ok else f"(expected {expected!r})")

check("shahar ", "şahar ")
check("Shahar Chiroyli ", "Şahar Çiroyli ")
check("SHAHAR ", "ŞAHAR ")
check("O'zbekiston g'oya ", "Özbekiston ğoya ")
check("should ", "should ")
check("church shop ", "church shop ")
check("www.shop.com ", "www.shop.com ")
check("https://chorsu.uz/sh ", "https://chorsu.uz/sh ")
check("who's ", "who's ")
check("mashhur ", "maşhur ")
# backspace after a replacement removes exactly the replaced letter
field.clear(); h._reset(); type_("sh"); assert "".join(field) == "ş"
h._on_key(0x100, types.SimpleNamespace(vkCode=0x08, scanCode=0)); field.pop()
type_("a "); got = "".join(field); print("OK  " if got == "a " else "FAIL", "backspace ->", repr(got)); fails += got != "a "
# revert via tooltip
field.clear(); h._reset(); type_("sh"); h.revert_last(); type_("ahar "); got = "".join(field)
print("OK  " if got == "shahar " else "FAIL", "revert ->", repr(got)); fails += got != "shahar "
# Cyrillic layout: program sleeps
w.foreground_hkl = lambda: 0x0419
check("shahar ", "shahar ")
print("failures:", fails, "tips shown:", log["tips"]); sys.exit(1 if fails else 0)
