import re
import unicodedata

STOPWORDS = {
    "و", "در", "به", "از", "که", "این", "آن", "را", "با", "برای", "است", "هست",
    "می", "نمی", "تا", "بر", "هم", "یا", "اگر", "اما", "بلکه", "چون", "پس",
    "هر", "یک", "دو", "شود", "شد", "شده", "باشد", "بود", "بودن", "کردن", "کرد",
    "کند", "می‌شود", "می‌کند", "دارد", "دارند", "داشت", "چه", "چی", "کدام",
    "چگونه", "چرا", "کجا", "کی", "نه", "بله", "نیز", "فقط", "بین", "روی",
    "زیر", "پیش", "پس", "طور", "مورد", "قرار", "حال", "دیگر", "بسیار", "خیلی",
    "چیست", "چیه", "چطور", "بگو", "بده", "بگویید", "توضیح", "توضیح", "تعریف",
    "تفاوت", "فرق", "مثال", "کاربرد", "کاربردی", "اصلی", "مهم", "ساده", "درباره",
    "باره", "نیست", "هستند", "باشد", "کنید", "کنم", "می‌خواهم", "لطفا", "کسی",
    "the", "a", "an", "of", "in", "to", "is", "are", "and", "or", "for", "on",
    "with", "as", "by", "at", "be", "this", "that", "it", "its", "from",
    "می‌گذارد", "می‌گذارد", "گذارد", "گذاشت", "می‌گیرد", "گیرد", "گرفت",
    "می‌دهد", "دهد", "داد", "می‌یابد", "یابد", "یافت", "می‌آید", "آید", "آمد",
    "می‌تواند", "تواند", "توان", "باید", "نباید", "شوند", "کنند", "دهند", "یابند",
    "داریم", "دارید", "دارند", "هستیم", "هستید", "نیز", "همان", "همین", "چنان",
    "چنین", "اینجا", "آنجا", "اکنون", "سپس", "بنابراین", "درنتیجه", "چراکه",
    "برخی", "بعضی", "تمام", "کل", "نوع", "گونه", "حالت", "صورت", "شکل", "مثل",
    "مانند", "نظیر", "علاوه", "همچنین", "دیگر", "اول", "دوم", "سوم", "نکته",
    "جمله", "متن", "جزوه", "بخش", "فصل", "صفحه", "شامل", "عبارت", "استفاده",
    "انجام", "ایجاد", "موجب", "باعث", "سبب", "دلیل", "نتیجه", "توسط", "طریق",
}

def _strip_symbols(text: str) -> str:
    out: list[str] = []
    for ch in text:
        category = unicodedata.category(ch)
        out.append(ch if category[0] in "LN" or ch.isspace() else " ")
    return "".join(out)

def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("\u064a", "\u06cc").replace("\u0643", "\u06a9")
    text = text.replace("\u0640", "")
    text = text.replace("\u200c", "")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()

def tokenize(text: str) -> list[str]:
    prepared = (text or "").replace("\u200c", " ")
    cleaned = _strip_symbols(normalize(prepared).lower())
    return [w for w in cleaned.split() if len(w) > 1 and w not in STOPWORDS]

def token_set(text: str) -> set[str]:
    return set(tokenize(text))

BULLET_SPLIT = re.compile(r"(?<=\s)(?:[0-9۰-۹]{1,2})\s*[.)]\s+|\s[-•·–]\s*")

def split_sentences(text: str, min_len: int = 25) -> list[str]:
    text = normalize(text).replace("\n", " ")
    text = BULLET_SPLIT.sub(" | ", text)
    parts = re.split(r"(?<=[.!?؟؛])\s+|\s{2,}|\s\|\s", text)
    sentences = []
    for part in parts:
        part = part.strip(" -–—•|")
        if len(part) >= min_len:
            sentences.append(part)
    return sentences

BOILERPLATE = re.compile(
    r"(بسم\s*ا+لل?ه|الرحمن\s*الرحیم|^استاد\b|^نام\s|^دانشجو|^دانشگاه\b|^درس\b|^پایان\b|^تشکر\b|Thank\s*you)",
    re.IGNORECASE,
)

def is_junk(sentence: str) -> bool:
    """جمله‌های تیتر/سرصفحه/فهرست چسبیده که برای خلاصه و آزمون بی‌ارزش‌اند"""
    text = (sentence or "").strip()
    if len(text) < 35:
        return True
    if BOILERPLATE.search(text):
        return True
    persian = len(re.findall(r"[\u0600-\u06FF]", text))
    other = len(re.findall(r"[A-Za-z0-9]", text))
    if persian == 0:
        return True
    if other > persian * 0.6:
        return True
    if re.search(r"(\b[0-9۰-۹]{1,2}\s*[.)]\s*){2,}", text):
        return True
    if len(re.findall(r"[\u0600-\u06FF]+", text)) < 5:
        return True
    return False

HEADING_PREFIX = re.compile(
    r"^(?:نتیجه\s*گیری|پیامدهای\s+[^.،؛]{3,40}?|شرایط\s+[^.،؛]{3,40}?|مقدمه|خلاصه|فهرست)\s+",
)

def clean_sentences(text: str, min_len: int = 35, max_len: int = 400) -> list[str]:
    """جمله‌های قابل استفاده برای خلاصه/آزمون/فلش‌کارت"""
    out: list[str] = []
    for sentence in split_sentences(text, min_len=min_len):
        sentence = HEADING_PREFIX.sub("", sentence.strip())
        for piece in split_long_sentence(sentence) if len(sentence) > max_len else [sentence]:
            piece = piece.strip()
            if is_junk(piece) or not (min_len <= len(piece) <= max_len):
                continue
            if any(jaccard(piece, kept) >= 0.7 for kept in out):
                continue
            out.append(piece)
    return out

def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit]
    return cut[: cut.rfind(" ")] + "…" if " " in cut else cut + "…"


_VERB_START = ("می", "نمی")
_VERB_END = ("د", "ند", "یم", "ید", "م")

def is_content_word(token: str) -> bool:
    """واژهٔ محتوایی (نه فعل ربطی/کمکی و نه ایست‌واژه)"""
    if not token or token in STOPWORDS:
        return False
    if len(token) < 2:
        return False
    if token.startswith(_VERB_START) and token.endswith(_VERB_END):
        return False
    if token.endswith(("شود", "شد", "کند", "کرد", "دهد", "یابد", "باشد", "بود", "کرده", "شده")):
        return False
    return True

def content_words(text: str) -> list[str]:
    return [w for w in tokenize(text) if is_content_word(w)]

def jaccard(a: str, b: str) -> float:
    sa, sb = token_set(a), token_set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)

def split_long_sentence(sentence: str, limit: int = 220) -> list[str]:
    """جمله‌های خیلی بلند (بدون نقطه) را روی «،» و «و» می‌شکند"""
    if len(sentence) <= limit:
        return [sentence]
    pieces, current = [], ""
    for part in re.split(r"(?<=،)\s+|\s+و\s+", sentence):
        if not part:
            continue
        candidate = (current + " " + part).strip()
        if len(candidate) > limit and current:
            pieces.append(current)
            current = part
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces

SOFT_SKIP = {"\u0640", "\u200e", "\u200f"}
SOFT_SPACE = {"\u200c"}
SOFT_MAP = {"\u064a": "\u06cc", "\u0643": "\u06a9"}
SENTENCE_BREAK = re.compile(r"[.!?\u061f\u061b\u06d4]\s")
PAGE_MARKER = re.compile(r"^\[\u0635\u0641\u062d\u0647[^\]]*\]\s*")

def _soft(text: str) -> tuple[str, list[int]]:
    # Map a search-friendly string back to indexes in the original text.
    chars: list[str] = []
    index: list[int] = []
    for position, char in enumerate(text):
        if char in SOFT_SKIP:
            continue
        if char in SOFT_SPACE:
            char = " "
        mapped = SOFT_MAP.get(char, char).lower()
        for piece in mapped:
            chars.append(piece)
            index.append(position)
    return "".join(chars), index

def find_spans(text: str, term: str) -> list[tuple[int, int]]:
    needle = re.sub(r"\s+", " ", term or "").strip()
    if not text or not needle:
        return []
    soft, index = _soft(text)
    needle_soft, _ = _soft(needle)
    if not needle_soft:
        return []
    spans: list[tuple[int, int]] = []
    cursor = soft.find(needle_soft)
    while cursor != -1:
        spans.append((index[cursor], index[cursor + len(needle_soft) - 1] + 1))
        cursor = soft.find(needle_soft, cursor + len(needle_soft))
    return spans

def highlight_parts(text: str, term: str) -> list[dict]:
    text = text or ""
    spans = find_spans(text, term)
    if not spans:
        return [{"t": text, "m": False}]
    parts: list[dict] = []
    cursor = 0
    for start, end in spans:
        if start > cursor:
            parts.append({"t": text[cursor:start], "m": False})
        parts.append({"t": text[start:end], "m": True})
        cursor = end
    if cursor < len(text):
        parts.append({"t": text[cursor:], "m": False})
    return parts

def _clip_words(text: str, start: int, end: int) -> tuple[int, int]:
    if start > 0:
        space = text.find(" ", start)
        if 0 <= space < end:
            start = space + 1
    if end < len(text):
        space = text.rfind(" ", start, end)
        if space > start:
            end = space
    return start, end

def snippet(text: str, term: str, max_len: int = 260, lead: int = 60) -> str:
    flat = PAGE_MARKER.sub("", re.sub(r"\s+", " ", text or "").strip())
    if not flat:
        return ""
    spans = find_spans(flat, term)
    if not spans:
        return flat[:max_len] + ("\u2026" if len(flat) > max_len else "")

    match_start, match_end = spans[0]
    start = 0
    for break_match in SENTENCE_BREAK.finditer(flat[:match_start]):
        start = break_match.end()
    tail = SENTENCE_BREAK.search(flat[match_end:])
    end = match_end + tail.start() + 1 if tail else len(flat)

    if end - start > max_len:
        start = max(start, match_start - lead)
        end = min(len(flat), max(match_end, start + max_len))
        start, end = _clip_words(flat, start, end)

    prefix = "\u2026" if start > 0 else ""
    suffix = "\u2026" if end < len(flat) else ""
    return prefix + flat[start:end].strip() + suffix

