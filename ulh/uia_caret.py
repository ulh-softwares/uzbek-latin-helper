import ctypes
import re
from dataclasses import dataclass

from .detector import LanguageDetector
from .translit import URL_OR_EMAIL_RE

try:
    import comtypes
    import comtypes.client
    from comtypes.gen import UIAutomationClient as UIA
    HAS_UIA = True
except Exception:
    try:
        import comtypes.client
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as UIA
        HAS_UIA = True
    except Exception:
        UIA = None
        HAS_UIA = False


APOSTROPHES_SET = {"'", "`", "\u2018", "\u2019", "\u02bb", "\u02bc", "\u02b9", "\u02c8"}


@dataclass
class CaretCandidate:
    source_chars: str
    target_chars: str
    to_new: bool
    x: int
    y: int


def _match_token_before_caret(tail: str, word_before: str, detector: LanguageDetector) -> tuple[str, str, bool] | None:
    if not tail:
        return None
    if word_before and (URL_OR_EMAIL_RE.search(word_before) or word_before.startswith(("http", "www."))):
        return None

    if len(tail) >= 2:
        last2 = tail[-2:]
        if last2 in ("Sh", "SH"):
            if word_before and detector.is_english_or_foreign_latin_word(word_before):
                return None
            return last2, "Ş", True
        if last2 == "sh":
            if word_before and detector.is_english_or_foreign_latin_word(word_before):
                return None
            return last2, "ş", True
        if last2 in ("Ch", "CH"):
            if word_before and detector.is_english_or_foreign_latin_word(word_before):
                return None
            return last2, "Ç", True
        if last2 == "ch":
            if word_before and detector.is_english_or_foreign_latin_word(word_before):
                return None
            return last2, "ç", True
        if last2[0] in ("G", "g", "O", "o") and last2[1] in APOSTROPHES_SET:
            target = {"G": "Ğ", "g": "ğ", "O": "Ö", "o": "ö"}[last2[0]]
            return last2, target, True

    last1 = tail[-1]
    rev_map = {
        "Ş": "Sh", "ş": "sh",
        "Ç": "Ch", "ç": "ch",
        "Ğ": "G\u2018", "ğ": "g\u2018",
        "Ö": "O\u2018", "ö": "o\u2018",
    }
    if last1 in rev_map:
        return last1, rev_map[last1], False

    return None


class UIACaretInspector:
    def __init__(self, detector: LanguageDetector) -> None:
        self.detector = detector
        self._uia = None

    def _ensure_uia(self):
        if not HAS_UIA:
            return None
        if self._uia is None:
            try:
                comtypes.CoInitialize()
            except Exception:
                pass
            self._uia = comtypes.client.CreateObject(
                "{ff48dba4-60ef-4201-aa87-54103eef594e}",
                interface=UIA.IUIAutomation,
            )
        return self._uia

    def inspect_caret(self) -> CaretCandidate | None:
        uia = self._ensure_uia()
        if uia is None:
            return None

        try:
            elem = uia.GetFocusedElement()
            if not elem:
                return None

            caret_range = None
            try:
                tp2 = elem.GetCurrentPatternAs(UIA.UIA_TextPattern2Id, UIA.IUIAutomationTextPattern2)
                if tp2:
                    is_active = ctypes.c_int(0)
                    caret_range = tp2.GetCaretRange(ctypes.byref(is_active))
            except Exception:
                caret_range = None

            if caret_range is None:
                try:
                    tp = elem.GetCurrentPatternAs(UIA.UIA_TextPatternId, UIA.IUIAutomationTextPattern)
                    if tp:
                        sel = tp.GetSelection()
                        if sel and sel.Length > 0:
                            caret_range = sel.GetElement(0)
                except Exception:
                    caret_range = None

            if caret_range is None:
                return None

            probe = caret_range.Clone()
            probe.MoveEndpointByUnit(
                UIA.TextPatternRangeEndpoint_Start,
                UIA.TextUnit_Character,
                -40,
            )
            left_text = probe.GetText(40) or ""
            if not left_text:
                return None

            tail = left_text[-2:] if len(left_text) >= 2 else left_text[-1:]
            word_match = re.search(r"([^\s]+)$", left_text)
            word_before = word_match.group(1) if word_match else ""

            matched = _match_token_before_caret(tail, word_before, self.detector)
            if not matched:
                return None

            src, dst, to_new = matched
            rects = caret_range.GetBoundingRectangles()
            if rects and len(rects) >= 4:
                x = int(rects[0])
                y = int(rects[1])
            else:
                rect = elem.CurrentBoundingRectangle
                x = int(rect.left + 20)
                y = int(rect.top + 20)

            return CaretCandidate(source_chars=src, target_chars=dst, to_new=to_new, x=x, y=y)
        except Exception:
            return None
