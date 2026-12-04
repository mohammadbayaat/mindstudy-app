import re
import pymupdf

def make_note(path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_htmlbox(
        pymupdf.Rect(50, 50, 545, 790),
        "<p>صف با سیاست اولین‌ورودی-اولین‌خروجی کار می‌کند و در زمان‌بندی پردازش کاربرد دارد. "
        "پشته با سیاست آخرین‌ورودی-اولین‌خروجی کار می‌کند و در ارزیابی عبارت ریاضی کاربرد دارد. "
        "آرایه مجموعه‌ای از عناصر هم‌نوع است که در خانه‌های پشت‌سرهم حافظه قرار می‌گیرند. "
        "لیست پیوندی از گره‌هایی تشکیل شده که هر گره اشاره‌گری به گره بعدی دارد و درج در آن سریع است. "
        "گراف مجموعه‌ای از رأس‌ها و یال‌هاست و پیمایش سطح‌اول کوتاه‌ترین مسیر را در گراف بدون وزن می‌یابد.</p>",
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
            data={"title": "جزوه پیشرفت"},
            follow_redirects=False,
        )
    return int(re.search(r"doc_id=(\d+)", r.headers["location"]).group(1))

def test_settings_page_renders(auth_client):
    r = auth_client.get("/settings")
    assert r.status_code == 200 and "تغییر رمز عبور" in r.text
    assert "sara@example.com" in r.text

def test_update_profile(auth_client):
    r = auth_client.post(
        "/settings/profile",
        data={"full_name": "سارا محمدی‌نژاد", "email": "new@example.com"},
        follow_redirects=False,
    )
    assert r.status_code == 303 and "saved=profile" in r.headers["location"]

    page = auth_client.get("/settings")
    assert "new@example.com" in page.text and "سارا محمدی‌نژاد" in page.text

def test_update_profile_rejects_invalid_email(auth_client):
    r = auth_client.post(
        "/settings/profile", data={"full_name": "", "email": "not-an-email"}, follow_redirects=False
    )
    assert "error=email" in r.headers["location"]
    assert "sara@example.com" in auth_client.get("/settings").text

def test_email_must_be_unique(auth_client):
    auth_client.get("/logout", follow_redirects=False)
    for username, email in (("user_a", "ua@example.com"), ("user_b", "ub@example.com")):
        auth_client.post(
            "/register",
            data={
                "username": username,
                "email": email,
                "password": "secret12345",
                "confirm_password": "secret12345",
            },
            follow_redirects=False,
        )
        auth_client.post(
            "/login",
            data={"identifier": username, "password": "secret12345"},
            follow_redirects=False,
        )
        if username == "user_a":
            auth_client.get("/logout", follow_redirects=False)

    r = auth_client.post(
        "/settings/profile", data={"full_name": "", "email": "ua@example.com"}, follow_redirects=False
    )
    assert "error=email_taken" in r.headers["location"]

def test_change_password_flow(auth_client):
    r = auth_client.post(
        "/settings/password",
        data={"current_password": "wrong", "new_password": "newsecret123", "confirm_password": "newsecret123"},
        follow_redirects=False,
    )
    assert "error=current" in r.headers["location"]

    r = auth_client.post(
        "/settings/password",
        data={"current_password": "secret12345", "new_password": "newsecret123", "confirm_password": "xnewsecret123"},
        follow_redirects=False,
    )
    assert "error=mismatch" in r.headers["location"]

    r = auth_client.post(
        "/settings/password",
        data={"current_password": "secret12345", "new_password": "123", "confirm_password": "123"},
        follow_redirects=False,
    )
    assert "error=weak" in r.headers["location"]

    r = auth_client.post(
        "/settings/password",
        data={"current_password": "secret12345", "new_password": "newsecret123", "confirm_password": "newsecret123"},
        follow_redirects=False,
    )
    assert "saved=password" in r.headers["location"]

    auth_client.get("/logout", follow_redirects=False)
    assert auth_client.post("/login", data={"identifier": "sara", "password": "secret12345"}).status_code == 401
    r = auth_client.post(
        "/login", data={"identifier": "sara", "password": "newsecret123", "next": "/dashboard"},
        follow_redirects=False,
    )
    assert r.status_code == 303

def test_progress_page_empty_state(auth_client):
    r = auth_client.get("/progress")
    assert r.status_code == 200
    assert "هنوز آزمونی نداده‌اید" in r.text

def test_progress_shows_quiz_stats_and_weak_topics(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "pg.pdf"))
    data = auth_client.post("/api/quiz/generate", json={"document_id": doc_id, "count": 3}).json()
    auth_client.post(f"/api/quiz/{data['quiz_id']}/submit", json={"answers": [None, None, None]})

    r = auth_client.get("/progress")
    assert r.status_code == 200
    assert "روند نمرات" in r.text
    assert "0.0" in r.text or "۰" in r.text
    assert "مباحث ضعیف" in r.text
    assert "chip-warn" in r.text

def test_progress_is_per_user(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "iso.pdf"))
    data = auth_client.post("/api/quiz/generate", json={"document_id": doc_id, "count": 3}).json()
    auth_client.post(f"/api/quiz/{data['quiz_id']}/submit", json={"answers": [0, 0, 0]})

    auth_client.get("/logout", follow_redirects=False)
    auth_client.post(
        "/register",
        data={
            "username": "fresh",
            "email": "fresh@example.com",
            "password": "secret12345",
            "confirm_password": "secret12345",
        },
        follow_redirects=False,
    )
    auth_client.post(
        "/login",
        data={"identifier": "fresh", "password": "secret12345"},
        follow_redirects=False,
    )

    r = auth_client.get("/progress")
    assert "هنوز آزمونی نداده‌اید" in r.text

def test_settings_requires_login(client):
    assert client.get("/settings", follow_redirects=False).status_code == 303
    assert client.get("/progress", follow_redirects=False).status_code == 303
