from __future__ import annotations

import re
from datetime import date, timedelta

MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]

WEEKDAYS = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]

_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

def to_fa_digits(text: str) -> str:
    return str(text).translate(_FA_DIGITS)

def is_leap_jalali(jy: int) -> bool:
    return ((jy + 12) % 33) % 4 == 1

def month_length(jy: int, jm: int) -> int:
    if jm <= 6:
        return 31
    if jm <= 11:
        return 30
    return 30 if is_leap_jalali(jy) else 29

def gregorian_to_jalali(g: date) -> tuple[int, int, int]:
    gy, gm, gd = g.year, g.month, g.day
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666 + (365 * gy) + ((gy2 + 3) // 4) - ((gy2 + 99) // 100)
        + ((gy2 + 399) // 400) + gd + g_d_m[gm - 1]
    )
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + (days // 31)
        jd = 1 + (days % 31)
    else:
        jm = 7 + ((days - 186) // 30)
        jd = 1 + ((days - 186) % 30)
    return jy, jm, jd

def jalali_to_gregorian(jy: int, jm: int, jd: int) -> date:
    if not (1 <= jm <= 12):
        raise ValueError("ماه شمسی باید بین ۱ تا ۱۲ باشد")
    if not (1 <= jd <= month_length(jy, jm)):
        raise ValueError("روز انتخاب‌شده در این ماه وجود ندارد")
    jy2 = jy + 1595
    days = -355668 + (365 * jy2) + ((jy2 // 33) * 8) + (((jy2 % 33) + 3) // 4) + jd
    days += (jm - 1) * 31 if jm < 7 else ((jm - 7) * 30 + 186)
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0
    sal_a = [0, 31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gm < 13 and gd > sal_a[gm]:
        gd -= sal_a[gm]
        gm += 1
    return date(gy, gm, gd)

def today_jalali() -> tuple[int, int, int]:
    return gregorian_to_jalali(date.today())

def format_jalali(value: date | None, style: str = "numeric") -> str:
    if value is None:
        return ""
    jy, jm, jd = gregorian_to_jalali(value)
    if style == "long":
        return f"{to_fa_digits(jd)} {MONTHS[jm - 1]} {to_fa_digits(jy)}"
    if style == "short":
        return to_fa_digits(f"{jd:02d}/{jm:02d}")
    if style == "with_weekday":
        return f"{WEEKDAYS[value.weekday()]} {to_fa_digits(jd)} {MONTHS[jm - 1]} {to_fa_digits(jy)}"
    return to_fa_digits(f"{jy}/{jm:02d}/{jd:02d}")

def format_jalali_datetime(value, sep: str = " — ") -> str:
    if value is None:
        return ""
    return f"{format_jalali(value.date() if hasattr(value, 'date') else value)}{sep}{to_fa_digits(value.strftime('%H:%M'))}"

def weekday_fa(value: date) -> str:
    return WEEKDAYS[value.weekday()]

_NUM = r"[0-9۰-۹]+"
_PATTERN = re.compile(rf"^\s*({_NUM})\s*[/\-.]\s*({_NUM})\s*[/\-.]\s*({_NUM})\s*$")

def _digits(text: str) -> str:
    return text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))

def parse_jalali(text: str) -> date:
    match = _PATTERN.match(_digits(text or ""))
    if not match:
        raise ValueError("قالب تاریخ شمسی درست نیست (نمونه: ۱۴۰۵/۰۹/۰۴)")
    jy, jm, jd = (int(part) for part in match.groups())
    if not (1200 <= jy <= 1700):
        raise ValueError("سال شمسی خارج از محدوده است")
    return jalali_to_gregorian(jy, jm, jd)

def days_between(start: date, end: date) -> int:
    return (end - start).days

def add_days(value: date, days: int) -> date:
    return value + timedelta(days=days)
