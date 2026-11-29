import re
import unicodedata
from pathlib import Path

import pymupdf

from config import settings

PERSIAN_RANGE = ("\u0600", "\u06ff")
MIN_TEXT_CHARS = 50
SUSPICIOUS_RATIO = 0.03

class PDFError(Exception):
    pass

def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u064a", "\u06cc")
    text = text.replace("\u0643", "\u06a9")
    text = text.replace("\u0640", "")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()

def validate_header(path: Path) -> None:
    with path.open("rb") as f:
        if f.read(5) != b"%PDF-":
            raise PDFError("فایل انتخاب‌شده یک PDF معتبر نیست.")

RTL_RANGES = ((0x0590, 0x08FF), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))

def _is_rtl(ch: str) -> bool:
    code = ord(ch)
    return any(lo <= code <= hi for lo, hi in RTL_RANGES)

def _is_ltr(ch: str) -> bool:
    return ("a" <= ch.lower() <= "z") or ("0" <= ch <= "9")

def _split_direction_runs(text: str) -> list[list[str]]:
    runs: list[list[str]] = []
    current = "n"
    for ch in text:
        kind = "rtl" if _is_rtl(ch) else "ltr" if _is_ltr(ch) else "n"
        if kind == "n":
            if not runs:
                runs.append(["n", ch])
            else:
                runs[-1][1] += ch
            continue
        if kind == current:
            runs[-1][1] += ch
        else:
            runs.append([kind, ch])
            current = kind
    return runs

def fix_mixed_direction(line: str) -> str:
    if not any(_is_ltr(ch) and ch.lower().isalpha() for ch in line):
        return line

    runs = _split_direction_runs(line)
    if len(runs) < 2:
        return line

    persian = sum(1 for run in runs if run[0] == "rtl" for _ in run[1])
    if persian == 0:
        return line

    pieces = [run[1].strip() for run in reversed(runs)]
    return re.sub(r"\s+", " ", " ".join(p for p in pieces if p)).strip()

def _extract_line_text(line: dict) -> str:
    spans = [sp for sp in line.get("spans", []) if sp.get("text")]
    if not spans:
        return ""
    spans.sort(key=lambda sp: sp["bbox"][0])
    raw = "".join(sp["text"] for sp in spans)
    return fix_mixed_direction(re.sub(r"\s+", " ", raw).strip())

def _line_chars(line: dict) -> list[tuple[str, float, float]]:
    chars: list[tuple[str, float, float]] = []
    for span in line.get("spans", []):
        for ch in span.get("chars", []):
            char = ch.get("c") or ""
            if char:
                bbox = ch["bbox"]
                chars.append((char, float(bbox[0]), float(bbox[3] - bbox[1])))
    return chars

def _fix_lam_alef(chars: list[tuple[str, float, float]]) -> list[tuple[str, float, float]]:
    items = list(chars)
    for index in range(len(items) - 1):
        first, second = items[index], items[index + 1]
        if {first[0], second[0]} != {"ل", "ا"} or first[0] == second[0]:
            continue
        height = max(first[2], second[2]) or 12.0
        ratio = abs(first[1] - second[1]) / height
        before = items[index - 1][0] if index else " "
        after = items[index + 2][0] if index + 2 < len(items) else " "
        if before != " " and 0.40 <= ratio <= 0.80 and (after == " " or _is_rtl(after)):
            items[index] = (first[0], second[1], first[2])
            items[index + 1] = (second[0], first[1], second[2])
    return items

def _polish_spacing(text: str) -> str:
    text = re.sub(r"\s+([،؛:!؟?.])", r"\1", text)
    text = re.sub(r"([،؛:])(?=[^\s\d])", r"\1 ", text)
    text = re.sub(r"\.(?=[^\s\d])", ". ", text)
    text = re.sub(r"([\u0600-\u06FF])([A-Za-z0-9])", r"\1 \2", text)
    text = re.sub(r"([A-Za-z0-9])([\u0600-\u06FF])", r"\1 \2", text)
    return re.sub(r"\s+", " ", text).strip()

def _rebuild_line_from_chars(chars: list[tuple[str, float, float]]) -> str:
    pairs = [(c, x) for c, x, _h in _fix_lam_alef(chars) if c]
    if not pairs:
        return ""

    visible = [c for c, _k in pairs if not c.isspace()]
    if not visible:
        return ""
    rtl_count = sum(1 for c in visible if _is_rtl(c))
    rtl_line = rtl_count * 2 >= len(visible)

    ordered = sorted(pairs, key=lambda item: -item[1] if rtl_line else item[1])

    out: list[str] = []
    buffer: list[tuple[str, float]] = []

    def flush() -> None:
        if not buffer:
            return
        buffer.sort(key=lambda item: item[1] if rtl_line else -item[1])
        out.append("".join(c for c, _k in buffer))
        buffer.clear()

    for char, x in ordered:
        is_rtl_char = _is_rtl(char)
        if rtl_line:
            if is_rtl_char:
                flush()
                out.append(char)
            else:
                buffer.append((char, x))
        else:
            if is_rtl_char:
                buffer.append((char, x))
            else:
                flush()
                out.append(char)
    flush()

    return _polish_spacing("".join(out))

def extract_page_text(page) -> str:
    lines: list[str] = []
    try:
        data = page.get_text("rawdict")
    except Exception:
        data = {}

    for block in data.get("blocks", []):
        for line in block.get("lines", []):
            chars = _line_chars(line)
            text = _rebuild_line_from_chars(chars) if chars else _extract_line_text(line)
            if text:
                lines.append(text)

    if lines:
        return "\n".join(lines)

    fallback = page.get_text("dict")
    for block in fallback.get("blocks", []):
        for line in block.get("lines", []):
            text = _extract_line_text(line)
            if text:
                lines.append(text)
    return "\n".join(lines)

def extract_pages(path: Path) -> list[tuple[int, str]]:
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise PDFError("خواندن فایل PDF ناموفق بود. ممکن است فایل خراب یا رمزدار باشد.") from exc

    try:
        if doc.page_count > settings.max_pages:
            raise PDFError(
                f"تعداد صفحات فایل ({doc.page_count}) بیشتر از حد مجاز ({settings.max_pages}) است."
            )
        pages: list[tuple[int, str]] = []
        for index, page in enumerate(doc, start=1):
            text = clean_text(extract_page_text(page))
            lines = [line.strip() for line in text.splitlines()]
            cleaned = "\n".join(line for line in lines if line)
            pages.append((index, cleaned))
        return pages
    finally:
        doc.close()

def suspicious_ratio(text: str) -> float:
    letters = 0
    odd = 0
    for ch in text:
        if not ch.isalpha():
            continue
        letters += 1
        code = ord(ch)
        is_persian = 0x0600 <= code <= 0x06FF or 0xFB50 <= code <= 0xFEFF
        is_latin = ch.isascii()
        if not (is_persian or is_latin):
            odd += 1
    return (odd / letters) if letters else 0.0

def analyze_pdf(path: Path) -> dict:
    validate_header(path)
    pages = extract_pages(path)
    total_chars = sum(len(text) for _, text in pages)
    if total_chars < MIN_TEXT_CHARS:
        raise PDFError(
            "متنی از این فایل استخراج نشد. احتمالا PDF اسکن‌شده (تصویری) است "
            "و فعلا OCR پشتیبانی نمی‌شود."
        )
    full_text = "\n".join(text for _, text in pages)
    return {
        "pages": pages,
        "page_count": len(pages),
        "char_count": total_chars,
        "partial": suspicious_ratio(full_text) > SUSPICIOUS_RATIO,
    }

def chunk_pages(pages: list[tuple[int, str]]) -> list[dict]:
    size = settings.chunk_size
    overlap = min(settings.chunk_overlap, size // 2)
    chunks: list[dict] = []

    for page_number, text in pages:
        if not text.strip():
            continue
        start = 0
        while start < len(text):
            end = start + size
            piece = text[start:end].strip()
            if piece:
                chunks.append(
                    {"page_number": page_number, "char_start": start, "content": piece}
                )
            if end >= len(text):
                break
            start = end - overlap

    return chunks

def save_upload(data: bytes, stored_filename: str) -> Path:
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    path = upload_dir / stored_filename
    path.write_bytes(data)
    return path

def delete_file(stored_filename: str) -> None:
    path = Path(settings.upload_dir) / stored_filename
    path.unlink(missing_ok=True)
