from pathlib import Path

import pymupdf

def make_pdf(path: Path, pages: int = 2) -> Path:
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text(
            (72, 100),
            f"Page {i + 1}: A binary tree is a tree data structure in which each node has at most two children. "
            "Inorder traversal visits left subtree, then root, then right subtree.",
            fontsize=11,
        )
    doc.save(path)
    doc.close()
    return path

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

def test_health_reports_network_escape_hatches(client):
    engine = client.get("/health").json()["ai_engine"]
    assert "proxy" in engine and "fallback" in engine

def test_private_page_redirects_anonymous(client):
    r = client.get("/dashboard", follow_redirects=False)
    assert r.status_code == 303
    assert "/login" in r.headers["location"]

def test_register_login_logout(client):
    r = client.post(
        "/register",
        data={
            "username": "ali",
            "email": "ali@example.com",
            "password": "secret12345",
            "confirm_password": "secret12345",
            "full_name": "علی",
        },
        follow_redirects=False,
    )
    assert r.status_code == 303 and r.headers["location"] == "/login?registered=1"
    assert "mindstudy_token" not in r.headers.get("set-cookie", "")

    # ثبت‌نام لاگین نمی‌کند: داشبورد باید به صفحهٔ ورود برگرداند
    r = client.get("/dashboard", follow_redirects=False)
    assert r.status_code == 303 and "/login" in r.headers["location"]

    page = client.get("/login?registered=1")
    assert "حساب شما ساخته شد" in page.text

    r = client.post(
        "/login",
        data={"identifier": "ali", "password": "secret12345", "next": "/dashboard"},
        follow_redirects=False,
    )
    assert r.status_code == 303 and r.headers["location"] == "/dashboard"

    r = client.get("/dashboard")
    assert r.status_code == 200 and "علی" in r.text

    r = client.get("/logout", follow_redirects=False)
    assert r.status_code == 303
    r = client.get("/dashboard", follow_redirects=False)
    assert r.status_code == 303

def test_duplicate_register_rejected(auth_client):
    r = auth_client.post(
        "/register",
        data={
            "username": "sara",
            "email": "other@example.com",
            "password": "secret12345",
            "confirm_password": "secret12345",
        },
    )
    assert r.status_code == 400 and "قبلا ثبت شده" in r.text

def test_wrong_password_rejected(client):
    client.post(
        "/register",
        data={
            "username": "reza",
            "email": "reza@example.com",
            "password": "secret12345",
            "confirm_password": "secret12345",
        },
        follow_redirects=False,
    )
    client.get("/logout", follow_redirects=False)
    r = client.post("/login", data={"identifier": "reza", "password": "wrong-pass", "next": "/dashboard"})
    assert r.status_code == 401 and "اشتباه" in r.text

def test_password_is_hashed(auth_client):
    from sqlalchemy import select

    from database import SessionLocal
    from models import User

    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.username == "sara")).one()
        assert user.password_hash != "secret12345"
        assert user.password_hash.startswith("$2b$")

def test_upload_pdf_and_list(auth_client, tmp_path):
    pdf = make_pdf(tmp_path / "note.pdf", pages=2)
    with pdf.open("rb") as f:
        r = auth_client.post(
            "/notes/upload",
            files={"file": ("note.pdf", f, "application/pdf")},
            data={"title": "ساختمان داده"},
            follow_redirects=False,
        )
    assert r.status_code == 303
    assert "uploaded=1" in r.headers["location"]

    page = auth_client.get("/notes")
    assert "ساختمان داده" in page.text

    doc_id = int(r.headers["location"].split("doc_id=")[1])
    detail = auth_client.get(f"/notes?doc_id={doc_id}")
    assert "پیش‌نمایش متن" in detail.text
    assert "Page 1" in detail.text

def test_reject_non_pdf(auth_client):
    r = auth_client.post(
        "/notes/upload",
        files={"file": ("evil.pdf", b"not a real pdf", "application/pdf")},
        follow_redirects=False,
    )
    assert r.status_code == 303 and "error=pdf" in r.headers["location"]

def test_uploaded_text_is_chunked_and_stored(auth_client, tmp_path):
    from sqlalchemy import func, select

    from database import SessionLocal
    from models import DocumentChunk

    pdf = make_pdf(tmp_path / "note2.pdf")
    with pdf.open("rb") as f:
        auth_client.post("/notes/upload", files={"file": ("note2.pdf", f, "application/pdf")})
    with SessionLocal() as db:
        count = db.scalar(select(func.count(DocumentChunk.id)))
        assert count >= 1

def test_user_cannot_touch_other_users_document(auth_client, tmp_path):
    pdf = make_pdf(tmp_path / "mine.pdf")
    with pdf.open("rb") as f:
        r = auth_client.post(
            "/notes/upload", files={"file": ("mine.pdf", f, "application/pdf")}, follow_redirects=False
        )
    doc_id = int(r.headers["location"].split("doc_id=")[1])

    auth_client.get("/logout", follow_redirects=False)
    auth_client.post(
        "/register",
        data={
            "username": "hacker",
            "email": "hacker@example.com",
            "password": "secret12345",
            "confirm_password": "secret12345",
        },
        follow_redirects=False,
    )
    auth_client.post(
        "/login",
        data={"identifier": "hacker", "password": "secret12345"},
        follow_redirects=False,
    )

    r = auth_client.post(f"/notes/{doc_id}/delete", follow_redirects=False)
    assert r.status_code == 404

    r = auth_client.get(f"/notes?doc_id={doc_id}")
    assert "mine.pdf" not in r.text

def test_delete_document_removes_file(auth_client, tmp_path):
    from sqlalchemy import select

    from config import settings
    from database import SessionLocal
    from models import Document

    pdf = make_pdf(tmp_path / "del.pdf")
    with pdf.open("rb") as f:
        r = auth_client.post(
            "/notes/upload", files={"file": ("del.pdf", f, "application/pdf")}, follow_redirects=False
        )
    doc_id = int(r.headers["location"].split("doc_id=")[1])
    with SessionLocal() as db:
        stored = db.scalars(select(Document).where(Document.id == doc_id)).one().stored_filename
    path = Path(settings.upload_dir) / stored
    assert path.exists()

    r = auth_client.post(f"/notes/{doc_id}/delete", follow_redirects=False)
    assert r.status_code == 303
    assert not path.exists()

def test_mixed_rtl_ltr_line_order_is_fixed():
    from services.pdf_service import fix_mixed_direction

    scrambled = " هزینهO(n)  است، اما درج یا حذف در میانه آرایهO(1)  در آرایه از مرتبهi دسترسی به عنصر"
    fixed = fix_mixed_direction(scrambled)
    assert fixed.startswith("دسترسی به عنصر i")
    assert "از مرتبه O(1) است" in fixed
    assert fixed.rstrip().endswith("هزینه")

def test_pure_persian_line_untouched():
    from services.pdf_service import fix_mixed_direction

    line = "درخت گرافی بدون دور و همبند است."
    assert fix_mixed_direction(line) == line

def test_tokenizer_handles_zwnj_and_punctuation():
    from services.text_utils import token_set

    assert token_set("پیمایش میان‌ترتیب چیست؟") == token_set("پیمایش میان ترتیب")


def test_root_answers_200_for_anonymous_visitors(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "ورود" in response.text


def test_root_goes_to_dashboard_when_logged_in(auth_client):
    response = auth_client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/dashboard"
