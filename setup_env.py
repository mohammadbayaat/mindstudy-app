"""Create .env from .env.example and store the AI settings safely.

Usage:
    python setup_env.py
    python setup_env.py --key AQ.Ab...            (provider becomes gemini)
    python setup_env.py --key sk-or-v1-...        (provider becomes openai_compat)
    python setup_env.py --provider mock           (back to demo mode)
    python setup_env.py --show                    (print current settings, key masked)
"""

from __future__ import annotations

import argparse
import secrets
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
TEMPLATE = BASE_DIR / ".env.example"
TARGET = BASE_DIR / ".env"

def force_utf8_output() -> None:
    """Windows consoles and pipes default to cp1252, which cannot print Persian text."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


PLACEHOLDER_SECRET = "change-me-to-a-long-random-string"
MASKED_HINT = "•"

PROVIDER_LABELS = {
    "gemini": "Gemini (کلید گوگل)",
    "openai_compat": "سرویس سازگار با OpenAI (مثل OpenRouter)",
    "mock": "حالت دمو (بدون مدل زبانی)",
}


def read_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    return path.read_text(encoding="utf-8").splitlines()


def read_values(lines: list[str]) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, _, value = stripped.partition("=")
        values[name.strip()] = value.strip()
    return values


def set_value(lines: list[str], name: str, value: str) -> list[str]:
    out: list[str] = []
    replaced = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#") or "=" not in stripped:
            out.append(line)
            continue
        key = stripped.partition("=")[0].strip()
        if key == name:
            out.append(f"{name}={value}")
            replaced = True
        else:
            out.append(line)
    if not replaced:
        out.append(f"{name}={value}")
    return out


def tidy_key(raw: str) -> str:
    key = (raw or "").strip().strip('"').strip("'").strip()
    return "".join(key.split())


def masked(key: str) -> str:
    if not key:
        return "(خالی)"
    if len(key) <= 12:
        return key[:2] + MASKED_HINT * 6
    return f"{key[:6]}{MASKED_HINT * 6}{key[-4:]} ({len(key)} کاراکتر)"


def guess_provider(key: str) -> str:
    if key.startswith("sk-or-") or key.startswith("sk-"):
        return "openai_compat"
    return "gemini"


def key_warnings(key: str) -> list[str]:
    problems: list[str] = []
    if not key:
        return problems
    if " " in key:
        problems.append("کلید فاصله دارد؛ فاصله‌ها حذف شدند.")
    if len(key) < 30 and not key.startswith("sk-"):
        problems.append(
            "کلید کوتاه است (کمتر از ۳۰ کاراکتر). احتمالا نسخهٔ ماسک‌شده را کپی کرده‌ای؛ "
            "از جزئیات کلید دکمهٔ Copy key را بزن."
        )
    if not key.startswith(("AIza", "AQ.", "sk-")):
        problems.append(
            "پیشوند کلید ناشناخته است (AIza / AQ. / sk-). اگر مطمئنی کلید درست است، ادامه بده."
        )
    return problems


def prepare(
    lines: list[str],
    key: str,
    provider: str,
    model: str,
    base_url: str = "",
    proxy: str = "",
) -> list[str]:
    values = read_values(lines)

    secret = values.get("SECRET_KEY", "")
    if not secret or secret == PLACEHOLDER_SECRET or len(secret) < 24:
        lines = set_value(lines, "SECRET_KEY", secrets.token_urlsafe(48))

    if provider:
        lines = set_value(lines, "AI_PROVIDER", provider)
    if key:
        lines = set_value(lines, "AI_API_KEY", key)
    if model:
        lines = set_value(lines, "AI_MODEL", model)
    if base_url:
        lines = set_value(lines, "AI_BASE_URL", base_url.rstrip("/"))
    if proxy:
        lines = set_value(lines, "AI_PROXY", proxy.rstrip("/"))
        lines = set_value(lines, "AI_FALLBACK_TO_MOCK", "true")
    return lines


HEADER_MARKERS = ("# This file is private:", "# It is listed in .gitignore")


def write_env(lines: list[str]) -> None:
    header = [
        "# This file is private: it holds the SECRET_KEY and the AI key.",
        "# It is listed in .gitignore, so never commit it to GitHub.",
    ]
    lines = [line for line in lines if not line.startswith(HEADER_MARKERS)]
    while lines and not lines[-1].strip():
        lines.pop()
    while lines and not lines[0].strip():
        lines.pop(0)
    TARGET.write_text("\n".join(header + [""] + lines) + "\n", encoding="utf-8")


def show() -> int:
    if not TARGET.exists():
        print("هنوز فایل .env ساخته نشده است. یک بار این را اجرا کن: python setup_env.py")
        return 1
    values = read_values(read_lines(TARGET))
    provider = values.get("AI_PROVIDER", "mock")
    print(f"فایل        : {TARGET}")
    print(f"موتور       : {provider} — {PROVIDER_LABELS.get(provider, 'ناشناخته')}")
    print(f"مدل         : {values.get('AI_MODEL', '(خالی)')}")
    print(f"کلید        : {masked(values.get('AI_API_KEY', ''))}")
    print(f"پروکسی      : {values.get('AI_PROXY', '').strip() or 'ندارد (اتصال مستقیم)'}")
    print(f"SECRET_KEY  : {'تنظیم شده' if len(values.get('SECRET_KEY', '')) >= 24 else 'پیش‌فرض — باید عوض شود'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    force_utf8_output()
    parser = argparse.ArgumentParser(description="ساخت و به‌روزرسانی فایل .env پروژه MindStudy")
    parser.add_argument("--key", default="", help="کلید API (AIza... یا AQ.Ab... یا sk-or-...)")
    parser.add_argument("--provider", default="", choices=["", "mock", "gemini", "openai_compat"])
    parser.add_argument("--model", default="", help="نام مدل، مثلا gemini-3.8-flash")
    parser.add_argument(
        "--base-url", default="", help="آدرس سرویس سازگار با OpenAI، مثلا https://api.avalai.ir/v1"
    )
    parser.add_argument(
        "--proxy", default="", help="پروکسی HTTP برای شبکه‌های محدود، مثلا http://127.0.0.1:10808"
    )
    parser.add_argument("--show", action="store_true", help="نمایش تنظیمات فعلی (کلید ماسک می‌شود)")
    parser.add_argument("--force", action="store_true", help="ساخت دوباره از .env.example")
    args = parser.parse_args(argv)

    if args.show:
        return show()

    if not TEMPLATE.exists():
        print(f"[خطا] فایل {TEMPLATE.name} پیدا نشد. مطمئن شو در پوشهٔ پروژه هستی.")
        return 1

    key = tidy_key(args.key)
    existed = TARGET.exists() and not args.force
    base_lines = read_lines(TARGET) if existed else read_lines(TEMPLATE)

    for warning in key_warnings(key):
        print(f"[هشدار] {warning}")

    provider = args.provider
    if not provider and key:
        provider = guess_provider(key)

    if args.base_url and not provider:
        provider = "openai_compat"

    lines = prepare(
        base_lines,
        key,
        provider,
        args.model.strip(),
        args.base_url.strip(),
        args.proxy.strip(),
    )
    write_env(lines)
    values = read_values(read_lines(TARGET))

    print("")
    print("فایل .env آماده است:" if not existed else "فایل .env به‌روز شد:")
    print(f"  مسیر        : {TARGET}")
    print(f"  موتور       : {values.get('AI_PROVIDER', 'mock')}")
    print(f"  مدل         : {values.get('AI_MODEL', '(خالی)')}")
    print(f"  کلید        : {masked(values.get('AI_API_KEY', ''))}")
    print(f"  آدرس سرویس : {values.get('AI_BASE_URL', '(پیش‌فرض)')}")
    print(f"  پروکسی      : {values.get('AI_PROXY', '').strip() or 'ندارد (اتصال مستقیم)'}")
    print(f"  SECRET_KEY  : {'تازه ساخته شد' if not existed else 'بدون تغییر'}")
    print("")
    if values.get("AI_PROVIDER") == "mock":
        print("حالت دمو فعال است: برنامه بدون کلید و بدون اینترنت کار می‌کند.")
        print("برای وصل کردن مدل واقعی، همین دستور را با کلید اجرا کن:")
        print("  python setup_env.py --key AQ.Ab...")
    else:
        print("حالا برنامه را ری‌استارت کن و در داشبورد عبارت «Gemini» را ببین.")
    print("این فایل در ویندوز ممکن است در Explorer دیده نشود؛ برای دیدنش:")
    print("  Get-ChildItem -Force .env      (در PowerShell)")
    print("این فایل را در گیت‌هاب نگذار (در .gitignore هست).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
