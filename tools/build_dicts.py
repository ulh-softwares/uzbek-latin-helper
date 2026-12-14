import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

RU_SOURCES = [
    "https://raw.githubusercontent.com/hingston/russian/master/100000-russian-words.txt",
]
EN_SOURCES = [
    "https://raw.githubusercontent.com/dwyl/english-words/master/words_alpha.txt",
]

RU_RE = re.compile(r"^[а-яё]{2,}$")
EN_RE = re.compile(r"^[a-z]{2,}$")


def fetch_wordlist(urls: list[str], pattern: re.Pattern, out_path: Path, limit: int = 250_000) -> int:
    words: set[str] = set()
    if out_path.exists():
        for line in out_path.read_text("utf-8", errors="ignore").splitlines():
            w = line.strip().lower()
            if pattern.match(w):
                words.add(w)

    for url in urls:
        print(f"Downloading: {url}")
        req = urllib.request.Request(url, headers={"User-Agent": "UzbekLatinHelper/2.0.1"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
        for line in raw.splitlines():
            w = line.strip().lower()
            if pattern.match(w):
                words.add(w)
            if len(words) >= limit:
                break

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    sorted_words = sorted(words)
    out_path.write_text("\n".join(sorted_words) + "\n", encoding="utf-8")
    print(f"Saved {len(sorted_words)} words -> {out_path}")
    return len(sorted_words)


def main() -> None:
    fetch_wordlist(RU_SOURCES, RU_RE, DATA_DIR / "ru_words.txt")
    fetch_wordlist(EN_SOURCES, EN_RE, DATA_DIR / "en_words.txt")


if __name__ == "__main__":
    main()
