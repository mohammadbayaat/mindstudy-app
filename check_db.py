from __future__ import annotations

import os
import sys

REQUIRED_TABLES = {
    "users",
    "documents",
    "document_chunks",
    "chunk_embeddings",
    "chat_messages",
    "summaries",
    "quizzes",
    "quiz_questions",
    "quiz_results",
    "flashcards",
    "study_plans",
    "study_sessions",
}

_COLOR = sys.stdout.isatty()
GREEN, YELLOW, RED, DIM, RESET = (
    ("\033[32m", "\033[33m", "\033[31m", "\033[2m", "\033[0m")
    if _COLOR
    else ("", "", "", "", "")
)

def force_utf8_output() -> None:
    """Windows consoles and pipes default to cp1252, which cannot print Persian text."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def ok(text: str) -> str:
    return f"{GREEN}✅ {text}{RESET}"

def warn(text: str) -> str:
    return f"{YELLOW}⚠️  {text}{RESET}"

def bad(text: str) -> str:
    return f"{RED}❌ {text}{RESET}"

def mask(url: str) -> str:
    if "@" not in url:
        return url
    head, tail = url.split("@", 1)
    if "://" not in head:
        return url
    scheme, creds = head.split("://", 1)
    user = creds.split(":", 1)[0]
    return f"{scheme}://{user}:***@{tail}"

def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    init = "--init" in sys.argv[1:]
    url = args[0] if args else os.environ.get("DATABASE_URL", "sqlite:///./mindstudy.db")

    print("─" * 62)
    print(f"دیتابیس مورد بررسی: {mask(url)}")
    print("─" * 62)

    os.environ["DATABASE_URL"] = url

    try:
        from sqlalchemy import inspect, text
    except ImportError:
        print(bad("SQLAlchemy نصب نیست. اول: pip install -r requirements.txt"))
        return 2

    try:
        from database import engine
    except Exception as exc:  # noqa: BLE001
        print(bad(f"ساخت موتور اتصال شکست خورد: {exc}"))
        print("   اگر آدرس Postgres است، درایور نصب است؟  pip install -r requirements-prod.txt")
        return 2

    dialect = engine.dialect.name
    print(f"نوع دیتابیس: {dialect}")

    try:
        with engine.connect() as conn:
            if dialect == "postgresql":
                version = conn.execute(text("select version()")).scalar_one()
                print(f"نسخه‌ی سرور: {version.split(' on ')[0]}")
            else:
                version = conn.execute(text("select sqlite_version()")).scalar_one()
                print(f"نسخه‌ی SQLite: {version}")
        print(ok("اتصال برقرار شد."))
    except Exception as exc:  # noqa: BLE001
        message = str(exc).splitlines()[0]
        print(bad(f"اتصال برقرار نشد: {message}"))
        print("\nراهِ رفع، به ترتیب احتمال:")
        print("  • پیشوند رشته باید postgresql+psycopg:// باشد (نه postgres:// یا postgresql://)")
        print("  • ?sslmode=require در آخر رشته فراموش نشود")
        print("  • رمز با کاراکتر خاص (@ # / :) → URL-encode کن، مثلاً @ را %40 بنویس")
        print("  • درایور نصب است؟  pip install -r requirements-prod.txt")
        return 1

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    if init:
        try:
            from database import init_db

            added = init_db()
            if added:
                print(f"ستون‌های جاافتاده اضافه شد: {', '.join(added)}")
            inspector = inspect(engine)
            tables = set(inspector.get_table_names())
            print(ok("جدول‌های نبوده ساخته شد (init_db اجرا شد)."))
        except Exception as exc:  # noqa: BLE001
            print(bad(f"init_db شکست خورد: {exc}"))
            return 1

    missing = sorted(REQUIRED_TABLES - tables)
    extra = sorted(tables - REQUIRED_TABLES)
    print(f"\nجدول‌ها: {len(tables)} عدد")
    for name in sorted(tables):
        mark = "✅" if name in REQUIRED_TABLES else "＋"
        print(f"   {mark} {name}")

    if missing:
        print(warn(f"این جدول‌های اصلی موجود نیستند: {', '.join(missing)}"))
        print("   رفع: همین دستور را با --init دوباره اجرا کن.")
    else:
        print(ok("همه‌ی ۱۲ جدول اصلی موجودند."))

    if extra:
        print(f"{DIM}   (جدول‌های اضافی: {', '.join(extra)}){RESET}")

    problems: list[str] = []
    if "users" in tables:
        columns = {c["name"] for c in inspector.get_columns("users")}
        for needed in ("id", "username", "password_hash", "token_version"):
            if needed not in columns:
                problems.append(f"users.{needed}")
    if problems:
        print(warn(f"ستون‌های لازم نیست: {', '.join(problems)}"))
        print("   رفع: همین دستور را با --init اجرا کن (ستون‌ها خودکار اضافه می‌شوند).")

    print("\n" + "─" * 62)
    if not missing and not problems:
        print(ok("این دیتابیس برای MindStudy آماده است."))
        if dialect == "postgresql":
            print("   همین رشته را در Render → Environment به DATABASE_URL بده.")
            print("   اپ در اولین بالا آمدن خودش جدول‌ها را می‌سازد؛ داده‌ها هم بعد از دیپلوی می‌مانند.")
            print(f"{DIM}   نکته: فایل PDF آپلودی روی دیسک Render می‌ماند، نه این دیتابیس.{RESET}")
        return 0

    print(bad("دیتابیس کامل نیست؛ دستور بالا با --init را اجرا کن."))
    return 1

if __name__ == "__main__":
    force_utf8_output()
    sys.exit(main())
