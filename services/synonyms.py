from __future__ import annotations

import re

from services import text_utils

SYNONYM_WEIGHT = 0.8

GROUPS: tuple[tuple[str, ...], ...] = (
    ("صف", "نوبت", "صف انتظار", "queue", "fifo"),
    ("پشته", "استک", "stack", "lifo"),
    ("درخت", "سلسله‌مراتبی", "شجره", "tree", "سلسله مراتبی"),
    ("گراف", "شبکه", "graph"),
    ("آرایه", "array", "بردار ایندکس‌دار"),
    ("لیست پیوندی", "لیست پیوسته", "linked list", "پیوندی"),
    ("جدول درهم‌سازی", "هش", "hash", "درهم‌سازی"),
    ("گره", "node", "رأس", "vertex"),
    ("یال", "edge", "قوس"),
    ("ریشه", "root"),
    ("برگ", "leaf", "برگی"),
    ("فرزند", "بچه", "شاخه", "child"),
    ("زیردرخت", "subtree", "زیر درخت"),
    ("الگوریتم", "روش", "رویه", "algorithm", "الگوریتمی"),
    ("مرتب‌سازی", "چیدن", "سورت", "sort", "sorting", "مرتب کردن", "ترتیب دادن"),
    ("مرتب‌سازی ادغامی", "ادغامی", "merge sort", "ادغام"),
    ("مرتب‌سازی حبابی", "حبابی", "bubble sort"),
    ("جست‌وجو", "جستجو", "پیدا کردن", "یافتن", "search", "بازیابی"),
    ("درج", "افزودن", "وارد کردن", "insert", "اضافه کردن"),
    ("حذف", "پاک کردن", "برداشتن", "delete", "remove"),
    ("پیمایش", "گشتن", "دوره کردن", "traverse", "پیمایش کردن", "بازدید"),
    ("بازگشتی", "رکورسیو", "recursive", "بازگشت"),
    ("تکرار", "حلقه", "loop", "iterative", "تکراری"),
    ("پیچیدگی", "هزینه", "زمان اجرا", "complexity", "هزینه‌ی زمانی"),
    ("مرتبه", "order", "big-o", "مرتبه‌ی رشد"),
    ("بهینه", "کارا", "بهینه‌سازی", "optimal", "کارآمد"),
    ("حافظه", "memory", "ذخیره‌سازی", "فضای حافظه"),
    ("داده", "اطلاعات", "data"),
    ("ویژگی", "خصوصیت", "مشخصه", "property", "attribute"),
    ("کاربرد", "کاربردها", "application", "مورد استفاده"),
    ("مثال", "نمونه", "example"),
    ("تفاوت", "فرق", "distinction", "تمایز"),
    ("مزیت", "برتری", "advantage", "حسن"),
    ("عیب", "ایراد", "معایب", "disadvantage", "نقص"),
    ("تعریف", "معرفی", "definition", "یعنی چه"),
    ("آرایه", "array"),
    ("صف", "queue"),
    ("درخت جست‌وجوی دودویی", "bst", "binary search tree", "درخت جستجو"),
    ("درخت دودویی", "binary tree", "دودویی"),
    ("پویا", "dynamic", "دینامیک"),
    ("ایستا", "static", "ثابت"),
)

PHRASES: dict[str, tuple[str, ...]] = {
    "ساختمان داده": ("data structure", "ساختار داده"),
    "چیدن داده": ("مرتب‌سازی", "sort"),
    "چیدن داده‌ها": ("مرتب‌سازی", "sort"),
    "نوبت دهی": ("صف", "نوبت"),
    "نوبت‌دهی": ("صف", "نوبت"),
    "سطح به سطح": ("bfs", "پیمایش سطح اول"),
    "عمق اول": ("dfs", "پیمایش عمق اول"),
}

_PUNCT = re.compile(r"[.,،؛;:!?؟()\[\]{}\"'«»\-–—…]")

def _normalize(text: str) -> str:
    clean = text_utils.normalize(text or "")
    clean = _PUNCT.sub(" ", clean)
    return re.sub(r"\s+", " ", clean).strip()

def _key(term: str) -> str:
    return _normalize(term).replace(" ", "")

def _build_index() -> dict[str, tuple[str, ...]]:
    index: dict[str, tuple[str, ...]] = {}
    for group in GROUPS:
        keys = [_key(term) for term in group]
        for term in group:
            k = _key(term)
            others = tuple(t for t in group if _key(t) != k)
            merged = tuple(dict.fromkeys(index.get(k, ()) + others))
            index[k] = merged
    return index

_INDEX = _build_index()

def expand(token: str) -> dict[str, float]:
    key = _key(token)
    if not key:
        return {}
    found = _INDEX.get(key, ())
    if not found:
        for suffix in ("های", "ها", "ای"):
            if key.endswith(suffix) and len(key) - len(suffix) >= 2:
                found = _INDEX.get(key[: -len(suffix)], ())
                if found:
                    break
    return {term: SYNONYM_WEIGHT for term in found}

def phrase_expansions(query: str) -> set[str]:
    clean = _normalize(query)
    flat = clean.replace(" ", "")
    found: set[str] = set()
    for phrase, replacements in PHRASES.items():
        key = _key(phrase)
        if key and (key in flat or _normalize(phrase) in clean):
            found.update(replacements)
    return found

def expand_query(query: str) -> tuple[list[str], dict[str, float]]:
    tokens = text_utils.tokenize(query)
    synonyms: dict[str, float] = {}
    for token in tokens:
        for term, weight in expand(token).items():
            if _key(term) not in {_key(t) for t in tokens}:
                synonyms[term] = max(synonyms.get(term, 0.0), weight)

    for phrase in phrase_expansions(query):
        for token in text_utils.tokenize(phrase):
            if _key(token) not in {_key(t) for t in tokens}:
                synonyms[token] = max(synonyms.get(token, 0.0), SYNONYM_WEIGHT)
    return tokens, synonyms

def group_of(term: str) -> tuple[str, ...]:
    return tuple(_INDEX.get(_key(term), ()))
