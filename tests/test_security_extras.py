from datetime import date

import pymupdf
import re
from sqlalchemy import create_engine, inspect, text

REGISTER = {
    "username": "sara",
    "email": "sara@example.com",
    "password": "secret12345",
    "confirm_password": "secret12345",
    "full_name": "سارا",
}

def make_note(path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_htmlbox(
        pymupdf.Rect(50, 50, 545, 790),
        "<p>صف با سیاست اولین‌ورودی-اولین‌خروجی کار می‌کند و در زمان‌بندی پردازش کاربرد دارد. "
        "پشته با سیاست آخرین‌ورودی-اولین‌خروجی کار می‌کند و در ارزیابی عبارت کاربرد دارد. "
        "آرایه مجموعه‌ای از عناصر هم‌نوع است که در خانه‌های پشت‌سرهم حافظه قرار می‌گیرند. "
        "گراف مجموعه‌ای از رأس‌ها و یال‌هاست و پیمایش سطح‌اول کوتاه‌ترین مسیر را می‌یابد.</p>",
        css="@font-face {font-family: v; src: url(Vazirmatn-Medium.ttf);} body{font-family:v; direction:rtl; text-align:right; font-size:12pt;}",
        archive=pymupdf.Archive("assets"),
    )
    doc.save(path)
    doc.close()
    return path

def upload(client, path):
    with open(path, "rb") as f:
        r = client.post(
            "/notes/upload",
            files={"file": (path.name, f, "application/pdf")},
            data={"title": "جزوه جست‌وجو"},
            follow_redirects=False,
        )
    return int(re.search(r"doc_id=(\d+)", r.headers["location"]).group(1))

def test_login_is_rate_limited(auth_client):
    from services.rate_limit import LOGIN_PER_IDENTIFIER

    auth_client.get("/logout", follow_redirects=False)
    statuses = []
    for _ in range(LOGIN_PER_IDENTIFIER + 1):
        r = auth_client.post(
            "/login", data={"identifier": "sara", "password": "wrong-password", "next": "/dashboard"}
        )
        statuses.append(r.status_code)

    assert statuses[:LOGIN_PER_IDENTIFIER] == [401] * LOGIN_PER_IDENTIFIER
    assert statuses[-1] == 429
    assert "تلاش‌های ناموفق زیاد" in r.text

def test_successful_login_resets_attempt_counter(auth_client):
    auth_client.get("/logout", follow_redirects=False)
    for _ in range(3):
        auth_client.post("/login", data={"identifier": "sara", "password": "wrong"})

    r = auth_client.post(
        "/login",
        data={"identifier": "sara", "password": "secret12345", "next": "/dashboard"},
        follow_redirects=False,
    )
    assert r.status_code == 303

    auth_client.get("/logout", follow_redirects=False)
    r = auth_client.post("/login", data={"identifier": "sara", "password": "wrong"})
    assert r.status_code == 401

def test_register_is_rate_limited(client):
    from services.rate_limit import REGISTER_PER_IP

    for index in range(REGISTER_PER_IP):
        client.post(
            "/register",
            data={
                "username": f"user{index}",
                "email": f"u{index}@example.com",
                "password": "123",
                "confirm_password": "123",
            },
        )
    r = client.post("/register", data=REGISTER)
    assert r.status_code == 429
    assert "تعداد ثبت‌نام‌های این دستگاه زیاد بود" in r.text

def test_password_change_invalidates_old_tokens(auth_client):
    from fastapi.testclient import TestClient

    from main import app

    old_cookie = auth_client.cookies.get("mindstudy_token")
    assert old_cookie

    r = auth_client.post(
        "/settings/password",
        data={
            "current_password": "secret12345",
            "new_password": "brand-new-pass",
            "confirm_password": "brand-new-pass",
        },
        follow_redirects=False,
    )
    assert "saved=password" in r.headers["location"]

    with TestClient(app) as fresh:
        fresh.cookies.set("mindstudy_token", old_cookie)
        assert fresh.get("/dashboard", follow_redirects=False).status_code == 303

    assert auth_client.get("/dashboard").status_code == 200

def test_token_version_increments(auth_client):
    from sqlalchemy import select

    from database import SessionLocal
    from models import User

    with SessionLocal() as db:
        before = db.scalars(select(User).where(User.username == "sara")).one().token_version

    auth_client.post(
        "/settings/password",
        data={
            "current_password": "secret12345",
            "new_password": "another-pass-123",
            "confirm_password": "another-pass-123",
        },
        follow_redirects=False,
    )
    with SessionLocal() as db:
        after = db.scalars(select(User).where(User.username == "sara")).one().token_version
    assert after == before + 1

# ------------------------------------------------------------ CSRF
def test_cross_origin_post_is_blocked(client):
    r = client.post(
        "/login",
        data={"identifier": "x", "password": "y"},
        headers={"Origin": "http://evil.example.com"},
    )
    assert r.status_code == 403
    assert "منبع نامعتبر" in r.text

def test_same_origin_post_is_allowed(client):
    r = client.post(
        "/login",
        data={"identifier": "nobody", "password": "nothing"},
        headers={"Origin": "http://testserver"},
    )
    assert r.status_code == 401

def test_ensure_columns_adds_missing_column(tmp_path):
    from database import ensure_columns

    db_path = tmp_path / "legacy.db"
    legacy = create_engine(f"sqlite:///{db_path}")
    with legacy.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(50), "
                "email VARCHAR(255), password_hash VARCHAR(255), full_name VARCHAR(120), "
                "created_at DATETIME)"
            )
        )

    added = ensure_columns(legacy)
    assert "users.token_version" in added

    columns = {c["name"] for c in inspect(legacy).get_columns("users")}
    assert "token_version" in columns

    assert ensure_columns(legacy) == []

def test_content_search_finds_page_and_snippet(auth_client, tmp_path):
    upload(auth_client, make_note(tmp_path / "search.pdf"))
    r = auth_client.get("/notes?q=صف")
    assert r.status_code == 200
    assert "یافته‌ها در متن جزوه‌ها" in r.text
    assert "صفحه" in r.text
    assert 'class="hit"' in r.text

def test_content_search_no_match_message(auth_client, tmp_path):
    upload(auth_client, make_note(tmp_path / "search2.pdf"))
    r = auth_client.get("/notes?q=زیست‌شناسی مولکولی")
    assert "هیچ متنی داخل جزوه‌ها" in r.text

def test_content_search_is_per_user(auth_client, tmp_path):
    upload(auth_client, make_note(tmp_path / "search3.pdf"))
    auth_client.get("/logout", follow_redirects=False)
    auth_client.post(
        "/register",
        data={
            "username": "searcher2",
            "email": "searcher2@example.com",
            "password": "secret12345",
            "confirm_password": "secret12345",
        },
        follow_redirects=False,
    )
    auth_client.post(
        "/login",
        data={"identifier": "searcher2", "password": "secret12345"},
        follow_redirects=False,
    )

    assert 'class="hit"' not in auth_client.get("/notes?q=صف").text

def test_dashboard_shows_today_sessions(auth_client):
    auth_client.post(
        "/planner/create",
        data={
            "title": "مطالعه امروز",
            "document_id": "",
            "daily_minutes": "45",
            "exam_date": date.today().isoformat(),
        },
        follow_redirects=False,
    )
    r = auth_client.get("/dashboard")
    assert "برنامه امروز" in r.text
    assert "مطالعه امروز" in r.text

def test_dashboard_clean_without_plan(auth_client):
    r = auth_client.get("/dashboard")
    assert "برنامه امروز" not in r.text

def test_health_reports_database(client):
    data = client.get("/health").json()
    assert data["status"] == "ok"
    assert data["database"] == "ok"
    assert data["version"] == "1.0.0"

def test_requests_are_logged(client):
    from pathlib import Path

    client.get("/health")
    log_path = Path("logs/app.log")
    assert log_path.exists()
    content = log_path.read_text(encoding="utf-8")
    assert "/health" in content

def test_suspicious_ratio_detects_broken_extraction():
    from services.pdf_service import suspicious_ratio

    clean = "ساختمان داده روشی برای ذخیره داده‌ها است و درخت دودویی دو فرزند دارد."
    assert suspicious_ratio(clean) < 0.03
    assert suspicious_ratio("پیمایش درخت با Ѱн و ѫн انجام می‌شود") > 0.03
    assert suspicious_ratio("") == 0.0

def test_analyze_pdf_flags_broken_mapping():
    from pathlib import Path

    import pytest

    pytest.importorskip("weasyprint", reason="weasyprint نصب نیست؛ تست ساخت PDF نمونه رد می‌شود")

    from assets.make_demo_pdf import build
    from services.pdf_service import analyze_pdf

    path = build()
    info = analyze_pdf(Path(path))
    assert info["page_count"] == 3
    assert info["partial"] is False

def test_500_error_returns_persian_page_and_logs():
    from pathlib import Path

    from fastapi.testclient import TestClient

    from main import app

    def boom():
        raise RuntimeError("خطای شبیه‌سازی‌شده برای تست")

    route = app.add_api_route("/_test_boom", boom)

    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/_test_boom")
        assert r.status_code == 500
        assert "خطای غیرمنتظره‌ای رخ داد" in r.text
        assert "RuntimeError" not in r.text

        log_text = Path("logs/app.log").read_text(encoding="utf-8")
        assert "خطای شبیه‌سازی‌شده برای تست" in log_text
        assert "unhandled error on GET /_test_boom" in log_text
    finally:
        app.router.routes[:] = [
            r for r in app.router.routes if getattr(r, "path", None) != "/_test_boom"
        ]

def test_api_500_returns_json():
    from fastapi.testclient import TestClient

    from main import app

    def boom():
        raise RuntimeError("api failure")

    route = app.add_api_route("/api/_test_boom", boom)
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/api/_test_boom")
        assert r.status_code == 500
        assert r.json()["detail"] == "خطای داخلی سرور رخ داد."
    finally:
        app.router.routes[:] = [
            r for r in app.router.routes if getattr(r, "path", None) != "/api/_test_boom"
        ]


def test_forgot_password_is_generic_and_page_loads(client):
    page = client.get("/forgot-password")
    assert page.status_code == 200
    assert "ایمیل" in page.text

    unknown = client.post("/forgot-password", data={"email": "ghost@example.com"})
    assert unknown.status_code == 200
    # هیچ سرنخی دربارهٔ وجود یا نبود حساب داده نمی‌شود
    assert "اگر این ایمیل در سیستم ثبت شده باشد" in unknown.text


def test_password_reset_flow_works_and_token_is_single_use(client):
    from sqlalchemy import select

    from database import SessionLocal
    from models import User
    from security import create_reset_token

    client.post(
        "/register",
        data={
            "username": "reset1",
            "email": "reset1@example.com",
            "password": "secret12345",
            "confirm_password": "secret12345",
        },
        follow_redirects=False,
    )
    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.username == "reset1")).first()
        user_id, version = user.id, user.token_version
    token = create_reset_token(user_id, version)

    page = client.get(f"/reset-password?token={token}")
    assert page.status_code == 200
    assert "رمز جدید" in page.text

    done = client.post(
        "/reset-password",
        data={"token": token, "password": "brandnew12345", "confirm_password": "brandnew12345"},
        follow_redirects=False,
    )
    assert done.status_code == 303
    assert done.headers["location"] == "/login?reset=1"

    old = client.post(
        "/login", data={"identifier": "reset1", "password": "secret12345"}, follow_redirects=False
    )
    assert old.status_code == 401

    new = client.post(
        "/login", data={"identifier": "reset1", "password": "brandnew12345"}, follow_redirects=False
    )
    assert new.status_code == 303
    assert new.headers["location"] == "/dashboard"

    replay = client.post(
        "/reset-password",
        data={"token": token, "password": "another12345", "confirm_password": "another12345"},
        follow_redirects=False,
    )
    assert replay.status_code == 400


def test_reset_password_rejects_bad_token(client):
    assert client.get("/reset-password?token=garbage").status_code == 400

    bad = client.post(
        "/reset-password",
        data={"token": "garbage", "password": "whatever123", "confirm_password": "whatever123"},
        follow_redirects=False,
    )
    assert bad.status_code == 400
    assert "نامعتبر" in bad.text


def test_reset_password_validates_password_rules(client):
    from sqlalchemy import select

    from database import SessionLocal
    from models import User
    from security import create_reset_token

    client.post(
        "/register",
        data={
            "username": "reset2",
            "email": "reset2@example.com",
            "password": "secret12345",
            "confirm_password": "secret12345",
        },
        follow_redirects=False,
    )
    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.username == "reset2")).first()
        token = create_reset_token(user.id, user.token_version)

    short = client.post(
        "/reset-password",
        data={"token": token, "password": "short", "confirm_password": "short"},
        follow_redirects=False,
    )
    assert short.status_code == 400
    assert "۸" in short.text

    mismatch = client.post(
        "/reset-password",
        data={"token": token, "password": "longenough1", "confirm_password": "longenough2"},
        follow_redirects=False,
    )
    assert mismatch.status_code == 400
