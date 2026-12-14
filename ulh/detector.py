import re
import sys
from pathlib import Path

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
DATA_DIR = BASE_DIR / "data"

CORE_RU_WORDS = {
    "и", "в", "во", "не", "что", "он", "на", "я", "с", "со", "как", "а", "то", "все", "она",
    "так", "его", "но", "да", "ты", "к", "у", "же", "вы", "за", "бы", "по", "только", "ее",
    "мне", "было", "вот", "от", "меня", "еще", "нет", "о", "из", "ему", "теперь", "когда",
    "даже", "ну", "вдруг", "ли", "если", "уже", "или", "ни", "быть", "был", "него", "до",
    "вас", "нибудь", "опять", "уж", "вам", "ведь", "там", "потом", "себя", "ничего", "ей",
    "может", "они", "тут", "где", "есть", "надо", "ней", "для", "мы", "тебя", "их", "чем",
    "была", "сам", "чтоб", "без", "будто", "чего", "раз", "тоже", "себе", "под", "будет",
    "ж", "тогда", "кто", "этот", "того", "потому", "этого", "какой", "совсем", "ним", "здесь",
    "этом", "один", "почти", "мой", "тем", "чтобы", "нее", "сейчас", "были", "куда", "зачем",
    "всех", "никогда", "можно", "при", "наконец", "два", "об", "другой", "хоть", "после",
    "над", "больше", "тот", "через", "эти", "нас", "про", "всего", "них", "какая", "много",
    "разве", "три", "эту", "моя", "впрочем", "хорошо", "свою", "этой", "перед", "иногда",
    "лучше", "чуть", "том", "нельзя", "такой", "им", "более", "всегда", "конечно", "всю",
    "между", "также", "любые", "формы", "буквы", "другими", "символами", "др", "текст",
    "результат", "привет", "пока", "спасибо", "пожалуйста", "программа", "файл", "папка",
    "окно", "система", "настройки", "язык", "буфер", "обмена", "копировать", "вставить",
    "работа", "время", "человек", "день", "жизнь", "слово", "город", "страна", "дом",
    "компания", "вопрос", "номер", "часть", "место", "случай", "способ", "пример",
}

CORE_EN_WORDS = {
    "the", "be", "to", "of", "and", "a", "in", "that", "have", "i", "it", "for", "not", "on",
    "with", "he", "as", "you", "do", "at", "this", "but", "his", "by", "from", "they", "we",
    "say", "her", "she", "or", "an", "will", "my", "one", "all", "would", "there", "their",
    "what", "so", "up", "out", "if", "about", "who", "get", "which", "go", "me", "when",
    "make", "can", "like", "time", "no", "just", "him", "know", "take", "people", "into",
    "year", "your", "good", "some", "could", "them", "see", "other", "than", "then", "now",
    "look", "only", "come", "its", "over", "think", "also", "back", "after", "use", "two",
    "how", "our", "work", "first", "well", "way", "even", "new", "want", "because", "any",
    "these", "give", "day", "most", "us", "shop", "show", "share", "short", "should", "she",
    "shift", "shell", "shield", "shine", "ship", "shirt", "shock", "shoe", "shoot", "shot",
    "shoulder", "shout", "check", "chat", "change", "channel", "chapter", "chart", "cheap",
    "cheese", "chef", "chemical", "cherry", "chest", "chicken", "chief", "child", "children",
    "choice", "choose", "church", "english", "finish", "fish", "fresh", "flash", "crash",
    "cash", "wash", "wish", "push", "brush", "rush", "bush", "dish", "fashion", "machine",
    "search", "research", "teach", "teacher", "reach", "beach", "each", "much", "such",
    "rich", "which", "watch", "match", "catch", "patch", "switch", "kitchen", "march",
    "lunch", "branch", "touch", "speech", "school", "schedule", "scheme", "chrome",
    "character", "archive", "technology", "helper", "upload", "file", "settings", "website",
}

UZ_CYR_SPECIFIC = set("қғҳўҚҒҲЎ")
RU_CYR_SPECIFIC = set("ыщЫЩ")
FOREIGN_LATIN_SPECIFIC = set("äüößéèêëàâáíîïóôúûñçãõłžćśźńřěůýþðæøå")

UZ_LATIN_MARKERS = re.compile(
    r"(lar|lari|larni|larda|lardan|ning|dagi|gan|moqda|yapman|yapsiz|miz|siz|uş|iş|aş|çilik|lik|g‘|o‘|g'|o')",
    re.IGNORECASE,
)


def _load_optional_wordlist(path: Path, base: set[str]) -> set[str]:
    words = set(base)
    if path.exists():
        try:
            for line in path.read_text("utf-8", errors="ignore").splitlines():
                w = line.strip().lower()
                if w:
                    words.add(w)
        except Exception:
            pass
    return words


class LanguageDetector:
    def __init__(self) -> None:
        self.ru_words = _load_optional_wordlist(DATA_DIR / "ru_words.txt", CORE_RU_WORDS)
        self.en_words = _load_optional_wordlist(DATA_DIR / "en_words.txt", CORE_EN_WORDS)

    def is_russian_word(self, word: str) -> bool:
        clean = word.lower().strip(".,!?;:\"'()[]{}«»—–-")
        if not clean:
            return False
        if any(c in UZ_CYR_SPECIFIC for c in clean):
            return False
        if any(c in RU_CYR_SPECIFIC for c in clean):
            return True
        return clean in self.ru_words

    def is_english_or_foreign_latin_word(self, word: str) -> bool:
        clean = word.lower().strip(".,!?;:\"'()[]{}«»—–-")
        if not clean:
            return False
        if any(c in FOREIGN_LATIN_SPECIFIC for c in clean):
            return True
        if clean in self.en_words:
            return True
        if re.search(r"(tion|sion|igh|ough|ee|oo|ck|wh)", clean) and not UZ_LATIN_MARKERS.search(clean):
            return True
        return False

    def classify_text(self, text: str) -> str:
        if not text or not text.strip():
            return "other"

        has_uz_cyr = any(c in UZ_CYR_SPECIFIC for c in text)
        has_ru_only = any(c in RU_CYR_SPECIFIC for c in text)
        cyr_tokens = re.findall(r"[а-яА-ЯёЁқғҳўҚҒҲЎ]+", text)
        lat_tokens = re.findall(r"[a-zA-ZŞşÇçĞğÖö'`‘’ʻʼ]+", text)

        if len(cyr_tokens) >= len(lat_tokens) and cyr_tokens:
            if has_uz_cyr:
                return "uz_cyr"
            if has_ru_only:
                return "ru"
            ru_hits = sum(1 for t in cyr_tokens if t.lower() in self.ru_words)
            if ru_hits / max(1, len(cyr_tokens)) >= 0.35:
                return "ru"
            return "uz_cyr" if not ru_hits else "ru"

        if lat_tokens:
            if any(c in "ŞşÇçĞğÖö" for c in text):
                return "uz_new_lat"
            en_hits = sum(1 for t in lat_tokens if self.is_english_or_foreign_latin_word(t))
            if en_hits / max(1, len(lat_tokens)) >= 0.40:
                return "en"
            if re.search(r"(sh|ch|[go][`'\u2018\u2019\u02bb\u02bc])", text, re.IGNORECASE):
                return "uz_old_lat"
            return "other"

        return "other"

    def should_show_paste_preview(self, text: str) -> bool:
        return self.classify_text(text) in ("uz_cyr", "uz_old_lat")
