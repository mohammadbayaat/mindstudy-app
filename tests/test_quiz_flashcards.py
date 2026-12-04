import re
import pymupdf

PAGES = [
    "ساختمان داده صف با سیاست اولین‌ورودی-اولین‌خروجی کار می‌کند و عمل درج در آن enqueue نام دارد. صف در زمان‌بندی پردازش کاربرد دارد و پیمایش سطح‌اول گراف را ممکن می‌کند.",
    "درخت جست‌وجوی دودویی ویژگی دارد که مقدار هر گره از زیردرخت چپ بزرگ‌تر و از زیردرخت راست کوچک‌تر است. پیمایش میان‌ترتیب خروجی مرتب می‌دهد و در حذف گره کاربرد دارد.",
    "مرتب‌سازی ادغامی از مرتبه n log n است و پایدار محسوب می‌شود. مرتب‌سازی حبابی از مرتبه درجه دوم است و برای داده بزرگ مناسب نیست و فقط جنبه آموزشی دارد.",
    "پشته ساختاری با سیاست آخرین‌ورودی-اولین‌خروجی است. عمل push برای افزودن و عمل pop برای حذف از بالای پشته استفاده می‌شود و در ارزیابی عبارت کاربرد دارد.",
]

def make_note(path):
    doc = pymupdf.open()
    for text in PAGES:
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

def upload(client, path):
    with open(path, "rb") as f:
        r = client.post(
            "/notes/upload",
            files={"file": (path.name, f, "application/pdf")},
            data={"title": "جزوه آزمون"},
            follow_redirects=False,
        )
    return int(re.search(r"doc_id=(\d+)", r.headers["location"]).group(1))

def test_generate_quiz_returns_questions_without_answers(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "q.pdf"))
    r = auth_client.post(
        "/api/quiz/generate", json={"document_id": doc_id, "count": 3, "difficulty": "medium"}
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["quiz_id"] > 0
    assert len(data["questions"]) == 3
    for q in data["questions"]:
        assert len(q["options"]) == 4
        assert "correct_index" not in q

def test_grade_quiz_all_correct_gives_full_score(auth_client, tmp_path):
    from sqlalchemy import select

    from database import SessionLocal
    from models import Quiz, QuizQuestion

    doc_id = upload(auth_client, make_note(tmp_path / "g.pdf"))
    data = auth_client.post(
        "/api/quiz/generate", json={"document_id": doc_id, "count": 3}
    ).json()

    with SessionLocal() as db:
        questions = db.scalars(
            select(QuizQuestion)
            .where(QuizQuestion.quiz_id == data["quiz_id"])
            .order_by(QuizQuestion.position)
        ).all()
        correct = [q.correct_index for q in questions]

    r = auth_client.post(f"/api/quiz/{data['quiz_id']}/submit", json={"answers": correct})
    assert r.status_code == 200
    result = r.json()
    assert result["score"] == 100.0
    assert result["correct_count"] == result["total_count"] == 3
    assert all(d["is_correct"] for d in result["details"])

def test_grade_quiz_wrong_and_blank_answers(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "w.pdf"))
    data = auth_client.post("/api/quiz/generate", json={"document_id": doc_id, "count": 3}).json()
    r = auth_client.post(f"/api/quiz/{data['quiz_id']}/submit", json={"answers": [None, None, None]})
    result = r.json()
    assert result["score"] == 0.0
    assert result["correct_count"] == 0
    assert all(d["chosen"] is None for d in result["details"])

def test_quiz_result_page(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "p.pdf"))
    data = auth_client.post("/api/quiz/generate", json={"document_id": doc_id, "count": 3}).json()
    auth_client.post(f"/api/quiz/{data['quiz_id']}/submit", json={"answers": [0, 1, 2]})
    r = auth_client.get(f"/quiz/result/{data['quiz_id']}")
    assert r.status_code == 200 and "بررسی پاسخ‌ها" in r.text

def test_quiz_json_parser_is_strict():
    from services.quiz_service import parse_questions

    assert parse_questions("این پاسخ JSON نیست") == []
    assert parse_questions('{"questions": []}') == []
    bad = '{"questions": [{"question": "سؤال تستی معتبر است؟", "options": ["a", "a", "b", "c"], "correct_index": 0}]}'
    assert parse_questions(bad) == []
    good = (
        '```json\n{"questions": [{"question": "سؤال تستی معتبر است؟", '
        '"options": ["الف", "ب", "ج", "د"], "correct_index": 2, "explanation": "چون"}]}\n```'
    )
    parsed = parse_questions(good)
    assert len(parsed) == 1 and parsed[0].correct_index == 2

def test_quiz_of_other_user_document_is_404(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "o.pdf"))
    auth_client.get("/logout", follow_redirects=False)
    auth_client.post(
        "/register",
        data={
            "username": "third",
            "email": "third@example.com",
            "password": "secret12345",
            "confirm_password": "secret12345",
        },
        follow_redirects=False,
    )
    auth_client.post(
        "/login",
        data={"identifier": "third", "password": "secret12345"},
        follow_redirects=False,
    )

    assert auth_client.post("/api/quiz/generate", json={"document_id": doc_id}).status_code == 404

def test_quiz_page_requires_login(client):
    assert client.get("/quiz", follow_redirects=False).status_code == 303

def test_generate_flashcards(auth_client, tmp_path):
    from sqlalchemy import func, select

    from database import SessionLocal
    from models import Flashcard

    doc_id = upload(auth_client, make_note(tmp_path / "f.pdf"))
    r = auth_client.post("/api/flashcards/generate", json={"document_id": doc_id, "count": 4})
    assert r.status_code == 200, r.text
    assert r.json()["created"] >= 1

    with SessionLocal() as db:
        count = db.scalar(select(func.count(Flashcard.id)))
    assert count >= 1

def test_manual_flashcard_create_toggle_delete(auth_client, tmp_path):
    from sqlalchemy import select

    from database import SessionLocal
    from models import Flashcard

    doc_id = upload(auth_client, make_note(tmp_path / "m.pdf"))
    r = auth_client.post(
        "/flashcards/add",
        data={"document_id": doc_id, "front": "صف چیست؟", "back": "ساختار FIFO"},
        follow_redirects=False,
    )
    assert r.status_code == 303

    with SessionLocal() as db:
        card = db.scalars(select(Flashcard)).one()
        card_id = card.id

    auth_client.post(f"/flashcards/{card_id}/toggle", follow_redirects=False)
    with SessionLocal() as db:
        assert db.scalars(select(Flashcard).where(Flashcard.id == card_id)).one().is_difficult is True

    auth_client.post(f"/flashcards/{card_id}/delete", follow_redirects=False)
    with SessionLocal() as db:
        assert db.scalars(select(Flashcard)).first() is None

def test_flashcard_access_is_per_user(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "x.pdf"))
    auth_client.post(
        "/flashcards/add", data={"document_id": doc_id, "front": "سؤال من", "back": "پاسخ"}
    )
    auth_client.get("/logout", follow_redirects=False)
    auth_client.post(
        "/register",
        data={
            "username": "fourth",
            "email": "fourth@example.com",
            "password": "secret12345",
            "confirm_password": "secret12345",
        },
        follow_redirects=False,
    )
    auth_client.post(
        "/login",
        data={"identifier": "fourth", "password": "secret12345"},
        follow_redirects=False,
    )

    r = auth_client.post("/flashcards/1/toggle", follow_redirects=False)
    assert r.status_code == 404
    page = auth_client.get("/flashcards")
    assert "سؤال من" not in page.text

def test_flashcards_page_renders(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "r.pdf"))
    r = auth_client.get(f"/flashcards?doc_id={doc_id}")
    assert r.status_code == 200 and "فلش‌کارت هوشمند" in r.text
