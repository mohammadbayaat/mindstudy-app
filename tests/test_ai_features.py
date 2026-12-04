import re
import pymupdf

TEXT_PAGES = [
    "ساختمان داده صف با سیاست اولین‌ورودی-اولین‌خروجی کار می‌کند. عملیات enqueue برای افزودن و dequeue برای حذف است. صف در زمان‌بندی پردازش کاربرد دارد.",
    "درخت جست‌وجوی دودویی ویژگی دارد که مقدار هر گره از زیردرخت چپ بزرگ‌تر و از زیردرخت راست کوچک‌تر است. پیمایش میان‌ترتیب خروجی مرتب می‌دهد.",
    "مرتب‌سازی ادغامی از مرتبه n log n است و پایدار محسوب می‌شود. مرتب‌سازی حبابی از مرتبه n مربع است و برای داده بزرگ مناسب نیست.",
]

def make_note(path, pages=TEXT_PAGES):
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_htmlbox(
            pymupdf.Rect(50, 50, 545, 790),
            f"<p>{text}</p>",
            css="@font-face {font-family: v; src: url(Vazirmatn-Medium.ttf);} body{font-family:v; direction:rtl; text-align:right; font-size:12pt;}",
            archive=pymupdf.Archive("assets"),
        )
    doc.save(path)
    doc.close()
    return path

def upload(client, path, title="جزوه تست"):
    with open(path, "rb") as f:
        r = client.post(
            "/notes/upload",
            files={"file": (path.name, f, "application/pdf")},
            data={"title": title},
            follow_redirects=False,
        )
    assert r.status_code == 303, r.text
    return int(re.search(r"doc_id=(\d+)", r.headers["location"]).group(1))

def test_retrieval_finds_relevant_page(auth_client, tmp_path):
    from database import SessionLocal
    from services import rag_service

    doc_id = upload(auth_client, make_note(tmp_path / "ds.pdf"))
    with SessionLocal() as db:
        chunks = rag_service.retrieve(db, doc_id, "صف چیست و enqueue چه کاری می‌کند؟", top_k=2)
    assert chunks
    assert chunks[0].page_number == 1
    assert rag_service.is_grounded(chunks)

def test_retrieval_rejects_irrelevant_question(auth_client, tmp_path):
    from database import SessionLocal
    from services import rag_service

    doc_id = upload(auth_client, make_note(tmp_path / "ds2.pdf"))
    with SessionLocal() as db:
        chunks = rag_service.retrieve(db, doc_id, "قانون اساسی فرانسه چگونه تغییر می‌کند؟")
    assert not rag_service.is_grounded(chunks)

def test_summary_generated_and_cached(auth_client, tmp_path):
    from sqlalchemy import func, select

    from database import SessionLocal
    from models import Summary

    doc_id = upload(auth_client, make_note(tmp_path / "sum.pdf"))

    r = auth_client.post(
        "/api/summarizer/run", json={"document_id": doc_id, "detail_level": "short"}
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert "خلاصه" in data["summary"]
    assert data["cached"] is False
    assert "<h4>" in data["html"]

    r2 = auth_client.post(
        "/api/summarizer/run", json={"document_id": doc_id, "detail_level": "short"}
    )
    assert r2.json()["cached"] is True
    assert r2.json()["summary"] == data["summary"]

    with SessionLocal() as db:
        assert db.scalar(select(func.count(Summary.id))) == 1

    r3 = auth_client.post(
        "/api/summarizer/run",
        json={"document_id": doc_id, "detail_level": "short", "force": True},
    )
    assert r3.status_code == 200 and r3.json()["cached"] is False
    with SessionLocal() as db:
        assert db.scalar(select(func.count(Summary.id))) == 1

def test_summary_page_renders(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "sp.pdf"))
    r = auth_client.get(f"/summarizer?doc_id={doc_id}")
    assert r.status_code == 200 and "خلاصه‌ساز هوشمند" in r.text

def test_ask_grounded_and_history_saved(auth_client, tmp_path):
    from sqlalchemy import func, select

    from database import SessionLocal
    from models import ChatMessage

    doc_id = upload(auth_client, make_note(tmp_path / "ask.pdf"))
    r = auth_client.post(
        "/api/assistant/ask",
        json={"document_id": doc_id, "question": "صف چه سیاستی دارد؟"},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["grounded"] is True
    assert data["answer"].strip()
    assert 1 in data["sources"]

    with SessionLocal() as db:
        assert db.scalar(select(func.count(ChatMessage.id))) == 2

    hist = auth_client.get(f"/api/assistant/history/{doc_id}").json()["messages"]
    assert [m["role"] for m in hist] == ["user", "assistant"]

def test_ask_not_found_is_explicit(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "nf.pdf"))
    r = auth_client.post(
        "/api/assistant/ask",
        json={"document_id": doc_id, "question": "پایتخت استرالیا کجاست؟"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["grounded"] is False
    assert "پیدا نشد" in data["answer"]
    assert data["sources"] == []

def test_clear_history(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "cl.pdf"))
    auth_client.post("/api/assistant/ask", json={"document_id": doc_id, "question": "صف چیست؟"})
    r = auth_client.post(f"/api/assistant/clear/{doc_id}")
    assert r.json()["deleted"] == 2
    assert auth_client.get(f"/api/assistant/history/{doc_id}").json()["messages"] == []

def test_api_requires_auth(client):
    r = client.post("/api/assistant/ask", json={"document_id": 1, "question": "سلام"})
    assert r.status_code == 401
    assert r.headers.get("content-type", "").startswith("application/json")

def test_api_hides_other_users_document(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "own.pdf"))
    auth_client.get("/logout", follow_redirects=False)
    auth_client.post(
        "/register",
        data={
            "username": "other",
            "email": "other@example.com",
            "password": "secret12345",
            "confirm_password": "secret12345",
        },
        follow_redirects=False,
    )
    auth_client.post(
        "/login",
        data={"identifier": "other", "password": "secret12345"},
        follow_redirects=False,
    )

    r = auth_client.post("/api/assistant/ask", json={"document_id": doc_id, "question": "صف چیست؟"})
    assert r.status_code == 404
    r = auth_client.post("/api/summarizer/run", json={"document_id": doc_id})
    assert r.status_code == 404

def test_assistant_page_renders(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "ap.pdf"))
    r = auth_client.get(f"/assistant?doc_id={doc_id}")
    assert r.status_code == 200 and "دستیار گفت‌وگو" in r.text

def test_xss_in_model_output_is_escaped():
    from services.render import md_lite

    html = md_lite("## خلاصه\n<script>alert(1)</script>\n- <img src=x onerror=alert(2)>")
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "<img" not in html
