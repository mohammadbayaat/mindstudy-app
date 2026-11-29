#!/usr/bin/env bash
# ============================================================
# ============================================================
set -e
cd "$(dirname "$0")"
PORT="${PORT:-8000}"

echo "============================================"
echo "   MindStudy — راه‌اندازی"
echo "============================================"

if ! command -v python3 >/dev/null 2>&1; then
    echo "[خطا] python3 پیدا نشد. نصبش کن و دوباره اجرا کن."
    exit 1
fi
echo "پایتون: $(python3 --version)"

if python3 -c "import fastapi, sqlalchemy, pymupdf" >/dev/null 2>&1; then
    echo "[۱/۳] کتابخانه‌ها روی پایتون سیستم موجودند؛ محیط مجازی لازم نیست."
else
    if [ ! -x ".venv/bin/python" ]; then
        echo "[۱/۳] ساخت محیط مجازی..."
        python3 -m venv .venv
    fi
    # shellcheck disable=SC1091
    source .venv/bin/activate
    if ! python -c "import fastapi, sqlalchemy, pymupdf" >/dev/null 2>&1; then
        echo "[۲/۳] نصب کتابخانه‌ها (چند دقیقه)..."
        python -m pip install --upgrade pip >/dev/null
        python -m pip install -r requirements.txt
    else
        echo "[۲/۳] کتابخانه‌ها از قبل نصب‌اند."
    fi
fi

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
    cp ".env.example" ".env"
    echo "[۳/۳] فایل .env ساخته شد."
else
    echo "[۳/۳] فایل .env موجود است."
fi

IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo
echo "==== آدرس‌ها ===="
echo "  همین دستگاه:      http://localhost:${PORT}"
[ -n "$IP" ] && echo "  گوشی/کامپیوتر دیگر (همان Wi-Fi): http://${IP}:${PORT}"
echo "  (آدرس‌ها ساده‌اند: localhost یک کلمه است؛ هیچ مسیر پیچیده‌ای لازم نیست.)"
echo

echo "============================================"
echo "  سرور در حال اجراست. توقف: Ctrl + C"
echo "============================================"
(
    sleep 4
    if command -v xdg-open >/dev/null 2>&1; then
        xdg-open "http://localhost:${PORT}" >/dev/null 2>&1
    elif command -v open >/dev/null 2>&1; then
        open "http://localhost:${PORT}" >/dev/null 2>&1
    fi
) &

exec python -m uvicorn main:app --host 0.0.0.0 --port "$PORT"
