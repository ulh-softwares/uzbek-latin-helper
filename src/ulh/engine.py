"""Uzbek Latin Helper - conversion and language-detection engine.

Everything in here is pure Python (no Windows / Qt dependencies) so it can be
unit-tested anywhere and re-used by the clipboard layer, the typing layer and
the Office-file converter.

The engine never rewrites a string directly. It returns a list of ``Edit``
(start, end, replacement) objects, which lets the Office converter map the
very same edits back onto formatted runs without touching styles.
"""
from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------
# every character people use instead of the proper "oʻ" / "gʻ" apostrophe
APOS_CHARS = "'`´‘’ʻʼʹ′‵＇ˈ᾿"
APOS_CLS = "[" + re.escape(APOS_CHARS) + "]"
LETTER = r"[^\W\d_]"
TOKEN_RE = re.compile(rf"{LETTER}+(?:{APOS_CLS}{LETTER}+)*")
PAIR_RE = re.compile(rf"sh|ch|g{APOS_CLS}|o{APOS_CLS}", re.I)
CONTRACTION_RE = re.compile(r"[og]'(?:s|d|ll|re|ve)$")
CAMEL_RE = re.compile(r"[a-z][A-Z]")
NEW_LETTERS = "ŞÇĞÖşçğö"
ALL_PAIRS = frozenset({"sh", "ch", "g", "o"})

_VOWELS_CYR = set("аеёиоуэюяўыіъь")
_UZ_ONLY_CYR = set("ўқғҳ")

# Latin -> new alphabet
_PAIR_TARGET = {"sh": ("Ş", "ş"), "ch": ("Ç", "ç"), "g": ("Ğ", "ğ"), "o": ("Ö", "ö")}

# Cyrillic -> new Latin alphabet (lower case)
CYR_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts",
    "ч": "ç", "ш": "ş", "щ": "şç", "ъ": "'", "ы": "i", "ь": "", "э": "e", "ю": "yu",
    "я": "ya", "ў": "ö", "қ": "q", "ғ": "ğ", "ҳ": "h",
    # Ukrainian / Belarusian letters that sometimes slip into pasted text
    "і": "i", "ї": "yi", "є": "ye", "ґ": "g",
}

# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------
_DATA_DIR = Path(__file__).with_name("data")


def _read(name: str) -> frozenset:
    p = _DATA_DIR / name
    if not p.exists():
        return frozenset()
    return frozenset(w for w in p.read_text(encoding="utf-8").split() if w)


class _Lists:
    def __init__(self) -> None:
        self.uz_lat = _read("uz_lat.txt")
        self.uz_cyr = _read("uz_cyr.txt")
        self.en_top = _read("en_top.txt")
        self.foreign_top = _read("foreign_top.txt")
        self.foreign_sh_ch = _read("foreign_sh_ch.txt")
        self.ru_top = _read("ru_top.txt")
        # words that must be converted even if they happen to exist in a foreign dictionary
        self.foreign_protect = (self.foreign_sh_ch | self.en_top) - self.uz_lat
        self.any_foreign = self.en_top | self.foreign_top | self.foreign_sh_ch


@lru_cache(maxsize=1)
def lists() -> _Lists:
    return _Lists()


# --------------------------------------------------------------------------
# Data types
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Edit:
    start: int
    end: int
    repl: str


@dataclass(frozen=True)
class Options:
    pairs: frozenset = ALL_PAIRS          # which Latin pairs to convert: sh, ch, g, o
    convert_cyrillic: bool = True
    convert_latin: bool = True


DEFAULT_OPTIONS = Options()


@dataclass
class Analysis:
    text: str
    lang: str                  # uz_lat | uz_cyr | ru | en | other | none
    confident: bool
    edits: List[Edit] = field(default_factory=list)
    detail: str = ""

    @property
    def converted(self) -> str:
        return apply_edits(self.text, self.edits)

    @property
    def changed(self) -> bool:
        return bool(self.edits)


LANG_NAMES = {
    "ru": {"uz_lat": "узбекский (латиница)", "uz_cyr": "узбекский (кириллица)", "ru": "русский",
           "en": "английский", "other": "другой язык", "none": "—"},
    "en": {"uz_lat": "Uzbek (Latin)", "uz_cyr": "Uzbek (Cyrillic)", "ru": "Russian",
           "en": "English", "other": "other language", "none": "—"},
}


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def norm_apos(s: str) -> str:
    return re.sub(APOS_CLS, "'", s).lower()


def apply_edits(text: str, edits: Iterable[Edit]) -> str:
    out, pos = [], 0
    for e in sorted(edits, key=lambda e: e.start):
        if e.start < pos:
            continue
        out.append(text[pos:e.start])
        out.append(e.repl)
        pos = e.end
    out.append(text[pos:])
    return "".join(out)


def _is_cyr(ch: str) -> bool:
    o = ord(ch)
    return 0x0400 <= o <= 0x052F


_LATIN_OK = re.compile(r"[A-Za-zŞÇĞÖşçğö]")


def _script_of(tok: str) -> str:
    c = tok[0]
    if _is_cyr(c):
        return "cyr"
    if c.isascii() or ("\u00c0" <= c <= "\u024f") or c in NEW_LETTERS:
        return "lat"
    return "other"


# --------------------------------------------------------------------------
# Protected spans (URLs, e-mails, domains, paths, @handles, #tags)
# --------------------------------------------------------------------------
_TLDS = (
    "com|org|net|uz|ru|info|io|edu|gov|me|ly|tv|co|uk|kz|kg|tj|tm|az|ua|by|de|fr|biz|app|dev|ai|xyz|"
    "online|site|store|shop|club|top|pro|name|mobi|asia|cc|ws|to|gl|us|eu|su|cn|jp|in|tr|ir|tech|"
    "cloud|link|live|news|blog|page|space|world|team|life|today|agency|media|digital|studio|gle|be|"
    "es|it|nl|pl|cz|ch|se|no|fi|dk|at|ca|au|nz|br|mx|ar|za|kr|id|vn|th|my|sg|hk|tw|ae|sa|il|eg|pk|ge|am"
)
PROTECT_RE = re.compile(
    r"(?:(?:https?|ftp|file)://[^\s<>\"]+)"
    r"|(?:\bwww\.[^\s<>\"]+)"
    r"|(?:[\w.+-]+@[\w-]+(?:\.[\w-]+)+)"
    r"|(?:(?<![\w@/.-])(?:[A-Za-z0-9-]+\.)+(?:" + _TLDS + r")\b(?:[:/?#][^\s<>\"]*)?)"
    r"|(?:\b[A-Za-z]:\\[^\s\"<>|*?]+)"
    r"|(?:(?<![\w/])/(?:[\w.~-]+/)+[\w.~-]*)"
    r"|(?:(?<![\w])@[A-Za-z0-9_.]{2,})"
    r"|(?:(?<![\w])#[^\W\d_][\w]*)",
    re.I,
)


def protected_spans(text: str) -> List[tuple]:
    return [(m.start(), m.end()) for m in PROTECT_RE.finditer(text)]


def _in_spans(pos: int, starts: List[int], spans: List[tuple]) -> bool:
    i = bisect.bisect_right(starts, pos) - 1
    return i >= 0 and spans[i][0] <= pos < spans[i][1]


# --------------------------------------------------------------------------
# Tokens
# --------------------------------------------------------------------------
@dataclass
class Tok:
    start: int
    end: int
    s: str
    script: str

    @property
    def low(self) -> str:
        return norm_apos(self.s)


def tokenize(text: str) -> List[Tok]:
    spans = protected_spans(text)
    starts = [a for a, _ in spans]
    toks = []
    for m in TOKEN_RE.finditer(text):
        if spans and _in_spans(m.start(), starts, spans):
            continue
        a, b = m.start(), m.end()
        # identifiers such as sha256, ch_1, 2sh -> leave alone
        if (a > 0 and (text[a - 1].isdigit() or text[a - 1] == "_")) or (
            b < len(text) and (text[b].isdigit() or text[b] == "_")
        ):
            continue
        toks.append(Tok(a, b, m.group(), _script_of(m.group())))
    return toks


# --------------------------------------------------------------------------
# Latin tokens
# --------------------------------------------------------------------------
def _latin_token_ok(tok: str) -> bool:
    return all(_LATIN_OK.match(c) or c in APOS_CHARS for c in tok)


def _is_foreign_latin_word(low: str) -> bool:
    if len(low) <= 2:                  # initials such as "Sh." / "Ch." are Uzbek abbreviations
        return False
    L = lists()
    return low in L.foreign_protect or low in L.foreign_top and low not in L.uz_lat


def latin_token_edits(tok: str, off: int = 0, opts: Options = DEFAULT_OPTIONS) -> List[Edit]:
    if not opts.convert_latin or not _latin_token_ok(tok):
        return []                      # contains é, ä, ñ, ü ... -> another language
    low = norm_apos(tok)
    L = lists()
    if low not in L.uz_lat:
        if _is_foreign_latin_word(low) or CONTRACTION_RE.search(low):
            return []
        if CAMEL_RE.search(tok):       # PowerShell, SharePoint, McChicken
            return []
    edits = []
    for m in PAIR_RE.finditer(tok):
        g = m.group()
        key = {"s": "sh", "c": "ch", "g": "g", "o": "o"}[g[0].lower()]
        if key not in opts.pairs:
            continue
        if key == "o" and g[0] == "O":
            nxt = tok[m.end():m.end() + 1]
            if nxt.isupper() and any(c.islower() for c in tok):    # O'Brien, O'Connor
                continue
        up = g[0].isupper()
        edits.append(Edit(off + m.start(), off + m.end(), _PAIR_TARGET[key][0 if up else 1]))
    return edits


# --------------------------------------------------------------------------
# Cyrillic tokens
# --------------------------------------------------------------------------
def cyr_token_edits(tok: str, off: int = 0) -> List[Edit]:
    edits = []
    letters = [c for c in tok if c.isalpha()]
    all_caps = len(letters) > 1 and all(c.isupper() for c in letters)
    n = len(tok)
    for i, ch in enumerate(tok):
        low = ch.lower()
        rep = CYR_MAP.get(low)
        if rep is None:
            continue
        prev = tok[i - 1].lower() if i else ""
        if low == "е":
            rep = "ye" if (i == 0 or prev in _VOWELS_CYR) else "e"
        elif low == "ц":
            rep = "ts" if (i == 0 or prev in _VOWELS_CYR) else "s"
        if ch.isupper() and rep:
            if len(rep) == 1:
                rep = rep.upper()
            else:
                nxt = tok[i + 1] if i + 1 < n else ""
                rep = rep.upper() if (all_caps or nxt.isupper()) else rep[0].upper() + rep[1:]
        if rep != ch:
            edits.append(Edit(off + i, off + i + 1, rep))
    return edits


# --------------------------------------------------------------------------
# Language classification
# --------------------------------------------------------------------------
_UZ_SUF_LAT = ("lar", "ning", "dan", "lik", "chi", "miz", "gan", "moq", "siz", "roq", "larni", "larga",
               "lardan", "ligi", "lari", "dagi", "imiz", "ingiz", "yapti", "ayotgan", "ganlar", "maydi")
_UZ_SUF_CYR = ("лар", "нинг", "дан", "лик", "чи", "миз", "ган", "моқ", "сиз", "рок", "ларни", "ларга",
               "лардан", "лиги", "лари", "даги", "имиз", "ингиз", "япти", "аётган")
_RU_BRIDGE = frozenset("о в и с к у а я на по из за от до не но да ни об во со ко что как для при про без над под или".split())
_RU_END = ("ого", "ему", "ение", "ться", "ость", "ский", "ская", "ское", "ные", "ных", "ией", "ется", "ются")


@dataclass
class _Cls:
    kind: str          # uz | foreign | unknown
    confident: bool
    sub: str = ""      # en / other / ru
    u: float = 0.0
    f: float = 0.0


def _decide(u: float, f: float, sub: str) -> _Cls:
    if u == 0 and f == 0:
        return _Cls("unknown", False, "", u, f)
    if u > 0 and u >= 2 * f:
        return _Cls("uz", True, "", u, f)
    if f > 0 and f >= 2 * u:
        return _Cls("foreign", True, sub, u, f)
    if u > f:
        return _Cls("uz", False, "", u, f)
    if f > u:
        return _Cls("foreign", False, sub, u, f)
    return _Cls("unknown", False, "", u, f)


def _classify_latin(toks: Sequence[Tok]) -> _Cls:
    L = lists()
    u = f = en = other = 0.0
    for t in toks:
        low = t.low
        if low in ("sh", "ch"):          # initials: no language evidence either way
            continue
        if not _latin_token_ok(t.s):
            f += 0.5
            other += 0.5
            continue
        in_en = low in L.en_top
        in_ot = low in L.foreign_top or low in L.foreign_sh_ch
        if low in L.uz_lat:
            if in_en or in_ot:
                u += .75
                f += .25
            else:
                u += 1
        elif re.search(rf"[og]{APOS_CLS}{LETTER}", t.s, re.I) and not CONTRACTION_RE.search(low):
            u += 2
        elif in_en:
            f += 1
            en += 1
        elif in_ot:
            f += 1
            other += 1
        elif len(low) > 2 and re.search(r"q(?!u)", low):
            u += 1
        elif len(low) >= 6 and low.endswith(_UZ_SUF_LAT):
            u += .75
    return _decide(u, f, "en" if en >= other else "other")


def _is_ru_token(low: str) -> bool:
    L = lists()
    if any(c in _UZ_ONLY_CYR for c in low):
        return False
    if "ы" in low or "щ" in low:
        return True
    return low in L.ru_top and low not in L.uz_cyr


def _classify_cyr(toks: Sequence[Tok]) -> _Cls:
    L = lists()
    u = f = 0.0
    for t in toks:
        low = t.s.lower()
        if any(c in _UZ_ONLY_CYR for c in low):
            u += 3
        elif low in L.uz_cyr:
            if low in L.ru_top:
                u += .75
                f += .25
            else:
                u += 1
        elif "ы" in low or "щ" in low:
            f += 2
        elif low in L.ru_top:
            f += 1
        elif len(low) >= 6 and low.endswith(_RU_END):
            f += .75
        elif len(low) >= 6 and low.endswith(_UZ_SUF_CYR):
            u += .75
    return _decide(u, f, "ru")


def _russian_runs(toks: Sequence[Tok]) -> set:
    """Indices of Cyrillic tokens that belong to a Russian phrase embedded in Uzbek text.
    A run needs >= 2 consecutive Russian words (or a word with ы / щ). A single Russian-looking
    word is treated as an Uzbek loan-word and transliterated."""
    flags = [_is_ru_token(t.s.lower()) for t in toks]
    for _ in range(2):                       # let "о", "в", "на" ... join a neighbouring Russian word
        for i, t in enumerate(toks):
            if not flags[i] and t.s.lower() in _RU_BRIDGE:
                if (i > 0 and flags[i - 1]) or (i + 1 < len(toks) and flags[i + 1]):
                    flags[i] = True
    protected, i = set(), 0
    while i < len(toks):
        if flags[i]:
            j = i
            while j + 1 < len(toks) and flags[j + 1]:
                j += 1
            run = range(i, j + 1)
            if len(run) >= 2 or any(("ы" in toks[k].s.lower() or "щ" in toks[k].s.lower()) for k in run):
                protected.update(run)
            i = j + 1
        else:
            i += 1
    return protected


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------
def analyze(text: str, force: bool = False, opts: Options = DEFAULT_OPTIONS, limit: int = 400_000) -> Analysis:
    """Detect the language of ``text`` and compute the edits that move it to the new alphabet.

    ``force=True`` skips the text-level language gate (used when the user explicitly confirms), but
    word-level protection (URLs, foreign words, camelCase, Russian phrases ...) still applies."""
    if len(text) > limit:
        text = text[:limit]
    toks = tokenize(text)
    lat = [t for t in toks if t.script == "lat"]
    cyr = [t for t in toks if t.script == "cyr"]
    if not lat and not cyr:
        return Analysis(text, "none", True)

    lat_cls = _classify_latin(lat) if lat else None
    cyr_cls = _classify_cyr(cyr) if cyr else None
    lat_letters = sum(len(t.s) for t in lat)
    cyr_letters = sum(len(t.s) for t in cyr)

    edits: List[Edit] = []
    confident = True

    if lat and opts.convert_latin and lat_cls is not None:
        if force or lat_cls.kind in ("uz", "unknown"):
            for t in lat:
                edits.extend(latin_token_edits(t.s, t.start, opts))
            if lat_cls.kind != "uz" or not lat_cls.confident:
                confident = confident and force
    if cyr and opts.convert_cyrillic and cyr_cls is not None:
        if force or cyr_cls.kind in ("uz", "unknown"):
            prot = _russian_runs(cyr)
            for i, t in enumerate(cyr):
                if i in prot:
                    continue
                edits.extend(cyr_token_edits(t.s, t.start))
            if cyr_cls.kind != "uz" or not cyr_cls.confident:
                confident = confident and force

    # report language of the dominant script
    if cyr_letters >= lat_letters and cyr_cls is not None:
        lang = "uz_cyr" if cyr_cls.kind in ("uz", "unknown") else "ru"
        det = f"cyr u={cyr_cls.u:.1f} f={cyr_cls.f:.1f}"
    else:
        c = lat_cls
        lang = "uz_lat" if c.kind in ("uz", "unknown") else (c.sub or "en")
        det = f"lat u={c.u:.1f} f={c.f:.1f}"
    if force and lang in ("en", "other", "ru"):
        pass
    return Analysis(text, lang, confident, edits, det)


def convert_text(text: str, force: bool = False, opts: Options = DEFAULT_OPTIONS) -> str:
    a = analyze(text, force=force, opts=opts)
    return a.converted if a.edits else text


def typed_target(chunk: str, opts: Options = DEFAULT_OPTIONS) -> str:
    """What a whitespace-delimited chunk *should* look like after live typing. Used by the typing
    layer to undo replacements inside URLs, English words, camelCase names and so on."""
    toks = tokenize(chunk)
    edits: List[Edit] = []
    for t in toks:
        if t.script == "lat":
            edits.extend(latin_token_edits(t.s, t.start, opts))
    return apply_edits(chunk, edits)


def quick_candidate(text: str) -> bool:
    """Cheap pre-check used inside the keyboard hook (must stay fast)."""
    return bool(_QUICK_RE.search(text))


_QUICK_RE = re.compile(rf"(?i)sh|ch|[go]{APOS_CLS}[a-z]|[шчғўқҳъ]|[а-яё]")
