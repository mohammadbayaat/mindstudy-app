from datetime import date, timedelta

import re
import pymupdf

def make_note(path):
    doc = pymupdf.open()
    for text in [
        "درخت دودویی ساختاری است که هر گره آن حداکثر دو فرزند دارد و در جست‌وجو کاربرد دارد.",
        "درخت‌های جست‌وجوی دودویی مقدارها را مرتب نگه می‌دارند و پیمایش میان‌ترتیب خروجی صعودی می‌دهد.",
        "صف با سیاست اولین‌ورودی-اولین‌خروجی کار می‌کند و در زمان‌بندی پردازش استفاده می‌شود.",
        "مرتب‌سازی ادغامی از مرتبه n log n است و در همه حالت‌ها پایدار محسوب می‌شود.",
    ]:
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
            data={"title": "جزوه برنامه"},
            follow_redirects=False,
        )
    return int(re.search(r"doc_id=(\d+)", r.headers["location"]).group(1))

def test_schedule_covers_all_pages_before_exam():
    from services.planner_service import build_schedule

    start = date(2026, 1, 1)
    exam = start + timedelta(days=9)
    sessions = build_schedule("ساختمان داده", total_pages=30, daily_minutes=60,
                              start=start, exam_date=exam)

    assert sessions
    assert all(start <= s.scheduled_date <= exam for s in sessions)
    assert sessions[-1].title.endswith("30")
    assert len(sessions) >= 2
    assert sum(s.duration_minutes for s in sessions) >= 90

def test_schedule_without_exam_date_uses_one_week():
    from services.planner_service import build_schedule

    start = date(2026, 3, 1)
    sessions = build_schedule("درس بدون آزمون", 10, 60, start, None)
    assert 1 <= len(sessions) <= 7
    assert sessions[0].scheduled_date == start

def test_schedule_compresses_when_exam_is_soon():
    from services.planner_service import build_schedule

    start = date(2026, 5, 1)
    exam = start + timedelta(days=1)
    sessions = build_schedule("جزوه بزرگ", 60, 30, start, exam)
    assert len(sessions) <= 2
    assert max(s.duration_minutes for s in sessions) > 30

def test_create_plan_and_toggle_session(auth_client, tmp_path):
    from sqlalchemy import func, select

    from database import SessionLocal
    from models import StudyPlan, StudySession

    doc_id = upload(auth_client, make_note(tmp_path / "plan.pdf"))
    today = date.today().isoformat()
    r = auth_client.post(
        "/planner/create",
        data={"title": "میان‌ترم ساختمان داده", "document_id": str(doc_id),
              "daily_minutes": "45", "exam_date": today},
        follow_redirects=False,
    )
    assert r.status_code == 303 and "created=1" in r.headers["location"]

    with SessionLocal() as db:
        assert db.scalar(select(func.count(StudyPlan.id))) == 1
        total = db.scalar(select(func.count(StudySession.id)))
        assert total >= 1
        session_id = db.scalars(select(StudySession)).first().id

    page = auth_client.get("/planner")
    assert page.status_code == 200 and "میان‌ترم ساختمان داده" in page.text
    assert "بدون جزوه" in page.text and "با انتخاب جزوه" in page.text

    auth_client.post(f"/planner/session/{session_id}/toggle", follow_redirects=False)
    with SessionLocal() as db:
        assert db.get(StudySession, session_id).is_done is True

    auth_client.post(f"/planner/session/{session_id}/toggle", follow_redirects=False)
    with SessionLocal() as db:
        assert db.get(StudySession, session_id).is_done is False

def test_plan_rejects_past_exam_date(auth_client):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    r = auth_client.post(
        "/planner/create",
        data={"title": "برنامه گذشته", "document_id": "", "daily_minutes": "60", "exam_date": yesterday},
        follow_redirects=False,
    )
    assert "error=past" in r.headers["location"]

def test_plan_delete_cascades_sessions(auth_client):
    from sqlalchemy import func, select

    from database import SessionLocal
    from models import StudyPlan, StudySession

    auth_client.post(
        "/planner/create",
        data={"title": "برنامه حذف‌شدنی", "document_id": "", "daily_minutes": "30", "exam_date": ""},
        follow_redirects=False,
    )
    with SessionLocal() as db:
        plan_id = db.scalars(select(StudyPlan)).one().id
        assert db.scalar(select(func.count(StudySession.id))) >= 1

    auth_client.post(f"/planner/{plan_id}/delete", follow_redirects=False)
    with SessionLocal() as db:
        assert db.scalar(select(func.count(StudyPlan.id))) == 0
        assert db.scalar(select(func.count(StudySession.id))) == 0

def test_planner_is_per_user(auth_client):
    auth_client.post(
        "/planner/create",
        data={"title": "برنامه خصوصی", "document_id": "", "daily_minutes": "30", "exam_date": ""},
        follow_redirects=False,
    )
    auth_client.get("/logout", follow_redirects=False)
    auth_client.post(
        "/register",
        data={"username": "planner2", "email": "planner2@example.com",
              "password": "secret12345", "confirm_password": "secret12345"},
        follow_redirects=False,
    )
    auth_client.post(
        "/login",
        data={"identifier": "planner2", "password": "secret12345"},
        follow_redirects=False,
    )

    page = auth_client.get("/planner")
    assert "برنامه خصوصی" not in page.text
    assert auth_client.post("/planner/1/delete", follow_redirects=False).status_code == 404

def test_progress_shows_study_minutes(auth_client):
    auth_client.post(
        "/planner/create",
        data={"title": "برنامه پیشرفت", "document_id": "", "daily_minutes": "60", "exam_date": ""},
        follow_redirects=False,
    )
    page = auth_client.get("/progress")
    assert "زمان مطالعه برنامه‌ریزی‌شده" in page.text

def test_retrieval_matches_plural_forms(auth_client, tmp_path):
    from database import SessionLocal
    from services import rag_service

    doc_id = upload(auth_client, make_note(tmp_path / "plur.pdf"))
    with SessionLocal() as db:
        chunks = rag_service.retrieve(db, doc_id, "درخت‌های جست‌وجو چه ویژگی دارند؟", top_k=2)
    assert chunks
    assert rag_service.is_grounded(chunks)
    assert chunks[0].page_number in (1, 2)

def test_summary_export_downloads_text(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "exp.pdf"))
    assert auth_client.get(f"/summarizer/export?doc_id={doc_id}").status_code == 404

    auth_client.post("/api/summarizer/run", json={"document_id": doc_id, "detail_level": "short"})
    r = auth_client.get(f"/summarizer/export?doc_id={doc_id}&level=short")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    assert "خلاصه جزوه" in r.text
    assert "MindStudy" in r.text

def test_summary_export_is_per_user(auth_client, tmp_path):
    doc_id = upload(auth_client, make_note(tmp_path / "exp2.pdf"))
    auth_client.post("/api/summarizer/run", json={"document_id": doc_id, "detail_level": "short"})
    auth_client.get("/logout", follow_redirects=False)
    auth_client.post(
        "/register",
        data={"username": "export2", "email": "export2@example.com",
              "password": "secret12345", "confirm_password": "secret12345"},
        follow_redirects=False,
    )
    auth_client.post(
        "/login",
        data={"identifier": "export2", "password": "secret12345"},
        follow_redirects=False,
    )

    assert auth_client.get(f"/summarizer/export?doc_id={doc_id}").status_code == 404

def test_schedule_without_document_uses_daily_minutes_each_day():
    from services.planner_service import build_schedule

    start = date(2026, 2, 1)
    exam = start + timedelta(days=9)
    sessions = build_schedule("درس بدون جزوه", 0, 60, start, exam)

    assert len(sessions) == 10
    assert all(s.duration_minutes == 60 for s in sessions)
    assert sessions[0].scheduled_date == start
    assert sessions[-1].scheduled_date == exam
    assert [s.scheduled_date for s in sessions] == [start + timedelta(days=i) for i in range(10)]
    assert "روز" in sessions[0].title


def test_schedule_without_document_and_without_exam_covers_one_week():
    from services.planner_service import build_schedule

    start = date(2026, 2, 1)
    sessions = build_schedule("مرور", 0, 45, start, None)
    assert len(sessions) == 7
    assert all(s.duration_minutes == 45 for s in sessions)


def test_schedule_caps_very_far_exam_dates():
    from services.planner_service import MAX_HORIZON_DAYS, build_schedule

    start = date(2026, 2, 1)
    sessions = build_schedule("بلندمدت", 0, 30, start, start + timedelta(days=400))
    assert len(sessions) == MAX_HORIZON_DAYS


def test_document_schedule_never_exceeds_available_days():
    from services.planner_service import build_schedule

    start = date(2026, 2, 1)
    exam = start + timedelta(days=4)
    sessions = build_schedule("جزوه ۴۰ صفحه‌ای", 40, 60, start, exam)
    assert len(sessions) <= 5
    assert all(start <= s.scheduled_date <= exam for s in sessions)


def test_plan_without_document_keeps_daily_minutes(auth_client):
    from sqlalchemy import select

    from database import SessionLocal
    from models import StudySession

    exam = (date.today() + timedelta(days=9)).isoformat()
    r = auth_client.post(
        "/planner/create",
        data={"title": "مرور بدون جزوه", "document_id": "", "daily_minutes": "60", "exam_date": exam},
        follow_redirects=False,
    )
    assert r.status_code == 303 and "created=1" in r.headers["location"]

    with SessionLocal() as db:
        sessions = db.scalars(select(StudySession)).all()
    assert len(sessions) == 10
    assert {s.duration_minutes for s in sessions} == {60}
