import re
from .detector import LanguageDetector

APOSTROPHES = r"[`'‘’ʻʼʹˈ′]"

URL_OR_EMAIL_RE = re.compile(
    r"(?:https?://|ftp://|www\.)[^\s<>\"'\)\]]+"
    r"|\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"
    r"|\b(?:[a-zA-Z0-9-]+\.)+(?:uz|ru|com|org|net|io|dev|edu|gov|info|biz|me|tv|kz|kg|tj|uk|de|fr)\b(?:/[^\s<>\"'\)\]]*)?",
    re.IGNORECASE,
)

CYR_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ж": "j", "з": "z",
    "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x",
    "ц": "ts", "ч": "ç", "ш": "ş", "щ": "ş", "ъ": "’", "ы": "i", "ь": "",
    "э": "e", "ю": "yu", "я": "ya", "ё": "yo", "қ": "q", "ғ": "ğ", "ҳ": "h", "ў": "ö",
    "А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Ж": "J", "З": "Z",
    "И": "I", "Й": "Y", "К": "K", "Л": "L", "М": "M", "Н": "N", "О": "O",
    "П": "P", "Р": "R", "С": "S", "Т": "T", "У": "U", "Ф": "F", "Х": "X",
    "Ц": "Ts", "Ч": "Ç", "Ш": "Ş", "Щ": "Ş", "Ъ": "’", "Ы": "I", "Ь": "",
    "Э": "E", "Ю": "Yu", "Я": "Ya", "Ё": "Yo", "Қ": "Q", "Ғ": "Ğ", "Ҳ": "H", "Ў": "Ö",
}

TOKEN_RE = re.compile(r"([a-zA-Zа-яА-ЯёЁқғҳўҚҒҲЎŞşÇçĞğÖö`'‘’ʻʼʹˈ′]+)")


def _apply_old_latin_to_new_token(tok: str) -> str:
    tok = re.sub(rf"G{APOSTROPHES}", "Ğ", tok)
    tok = re.sub(rf"g{APOSTROPHES}", "ğ", tok)
    tok = re.sub(rf"O{APOSTROPHES}", "Ö", tok)
    tok = re.sub(rf"o{APOSTROPHES}", "ö", tok)
    tok = re.sub(r"SH|Sh", "Ş", tok)
    tok = re.sub(r"sH|sh", "ş", tok)
    tok = re.sub(r"CH|Ch", "Ç", tok)
    tok = re.sub(r"cH|ch", "ç", tok)
    return tok


def _cyr_to_new_latin_token(tok: str) -> str:
    out = []
    for i, ch in enumerate(tok):
        if ch in ("е", "Е"):
            prev = tok[i - 1] if i > 0 else ""
            is_start_or_vowel = (i == 0) or (prev.lower() in "аоуэиеёюяўъь")
            if is_start_or_vowel:
                out.append("Ye" if ch == "Е" else "ye")
            else:
                out.append("E" if ch == "Е" else "e")
            continue
        mapped = CYR_MAP.get(ch, ch)
        if ch.isupper() and len(mapped) > 1 and tok.isupper():
            mapped = mapped.upper()
        out.append(mapped)
    return "".join(out)


def to_new_alphabet(text: str, detector: LanguageDetector | None = None, skip_foreign: bool = True) -> str:
    if not text:
        return text
    det = detector or LanguageDetector()
    urls: list[str] = []

    def _mask_url(m: re.Match) -> str:
        urls.append(m.group(0))
        return f"\x00URL{len(urls) - 1}\x00"

    masked = URL_OR_EMAIL_RE.sub(_mask_url, text)

    def _convert_token(m: re.Match) -> str:
        tok = m.group(0)
        has_cyr = any("\u0400" <= c <= "\u04ff" for c in tok)
        if has_cyr:
            if skip_foreign and det.is_russian_word(tok):
                return tok
            return _cyr_to_new_latin_token(tok)
        else:
            if skip_foreign and det.is_english_or_foreign_latin_word(tok):
                return tok
            return _apply_old_latin_to_new_token(tok)

    converted = TOKEN_RE.sub(_convert_token, masked)
    for idx, url in enumerate(urls):
        converted = converted.replace(f"\x00URL{idx}\x00", url)
    return converted


def to_old_alphabet(text: str) -> str:
    if not text:
        return text
    urls: list[str] = []

    def _mask_url(m: re.Match) -> str:
        urls.append(m.group(0))
        return f"\x00URL{len(urls) - 1}\x00"

    masked = URL_OR_EMAIL_RE.sub(_mask_url, text)

    def _replace_word(m: re.Match) -> str:
        w = m.group(0)
        is_all_upper = w.isupper() and len(w) > 1
        res = []
        for ch in w:
            if ch == "Ş":
                res.append("SH" if is_all_upper else "Sh")
            elif ch == "ş":
                res.append("sh")
            elif ch == "Ç":
                res.append("CH" if is_all_upper else "Ch")
            elif ch == "ç":
                res.append("ch")
            elif ch == "Ğ":
                res.append("G‘")
            elif ch == "ğ":
                res.append("g‘")
            elif ch == "Ö":
                res.append("O‘")
            elif ch == "ö":
                res.append("o‘")
            else:
                res.append(ch)
        return "".join(res)

    out = TOKEN_RE.sub(_replace_word, masked)
    for idx, url in enumerate(urls):
        out = out.replace(f"\x00URL{idx}\x00", url)
    return out
