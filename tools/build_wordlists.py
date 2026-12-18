"""Builds the compact word lists used by the language-detection / foreign-word
protection layer. Run once at development time (needs:  pip install wordfreq).
The generated files in src/ulh/data are shipped with the program, so end users
need neither wordfreq nor internet access."""
import re, pathlib
from wordfreq import top_n_list

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "ulh" / "data"
OUT.mkdir(parents=True, exist_ok=True)
APOS = "'`´‘’ʻʼʹ′‵＇ˈ"

def norm_lat(w: str) -> str:
    return re.sub("[" + re.escape(APOS) + "]", "'", w.lower())

# ---------- Uzbek seed (Latin) + derived Cyrillic ----------
uz_lat = sorted({norm_lat(w) for w in (ROOT / "tools" / "uz_lat_words.txt").read_text(encoding="utf-8").split()})

def lat_to_cyr(w: str) -> str:
    out, i = [], 0
    two = {"sh": "ш", "ch": "ч", "o'": "ў", "g'": "ғ"}
    one = dict(zip("abdfgijklmnoprstuvxzqh", "абдфгижклмнопрстувхзқҳ"))
    one.update({"y": "й", "e": "е", "'": "ъ"})
    while i < len(w):
        p = w[i:i + 2]
        if p in two:
            out.append(two[p]); i += 2; continue
        if w[i] == "y" and i + 1 < len(w) and w[i + 1] in "ouae" and w[i + 1:i + 3] not in ("o'",):
            out.append({"o": "ё", "u": "ю", "a": "я", "e": "е"}[w[i + 1]]); i += 2; continue
        c = w[i]
        if c == "e" and (i == 0):
            out.append("э")
        else:
            out.append(one.get(c, c))
        i += 1
    return "".join(out)

uz_cyr = sorted({lat_to_cyr(w) for w in uz_lat if re.fullmatch(r"[a-z']+", w)})
(OUT / "uz_lat.txt").write_text("\n".join(uz_lat), encoding="utf-8")
(OUT / "uz_cyr.txt").write_text("\n".join(uz_cyr), encoding="utf-8")

# ---------- foreign Latin ----------
alpha = re.compile(r"^[a-zà-žß]+$")
sh_ch = re.compile(r"sh|ch")
apos_og = re.compile(r"[og]'")
en_top = [w for w in top_n_list("en", 30000) if re.fullmatch(r"[a-z]{2,}", w)]
others = {"de": 40000, "fr": 40000, "es": 40000, "it": 40000, "pt": 40000, "nl": 30000,
          "pl": 30000, "cs": 30000, "sv": 30000}
foreign_sh_ch, foreign_top = set(), set()
for lang, n in {"en": 80000, **others}.items():
    lst = top_n_list(lang, n)
    for w in lst:
        if (alpha.match(w) and sh_ch.search(w)) or ("'" in w and apos_og.search(w) and re.fullmatch(r"[a-z']+", w)):
            foreign_sh_ch.add(w)
    if lang != "en":
        foreign_top.update(w for w in lst[:6000] if re.fullmatch(r"[a-z]{3,}", w))
(OUT / "en_top.txt").write_text("\n".join(en_top), encoding="utf-8")
(OUT / "foreign_sh_ch.txt").write_text("\n".join(sorted(foreign_sh_ch)), encoding="utf-8")
(OUT / "foreign_top.txt").write_text("\n".join(sorted(foreign_top)), encoding="utf-8")

# ---------- Russian ----------
ru = [w for w in top_n_list("ru", 60000) if re.fullmatch(r"[а-яё]{2,}", w)]
(OUT / "ru_top.txt").write_text("\n".join(ru), encoding="utf-8")

for p in sorted(OUT.glob("*.txt")):
    print(p.name, len(p.read_text(encoding="utf-8").split()), "words,", p.stat().st_size // 1024, "KB")
