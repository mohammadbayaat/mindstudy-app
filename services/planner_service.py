from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Document, StudyPlan, StudySession, User
from services.jalali import to_fa_digits

MINUTES_PER_PAGE = 3
DEFAULT_HORIZON_DAYS = 7
MAX_HORIZON_DAYS = 90

@dataclass
class SessionDraft:
    title: str
    scheduled_date: date
    duration_minutes: int

def _page_span(start_page: int, end_page: int, total: int) -> str:
    if total <= 0:
        return ""
    if start_page == end_page:
        return f"صفحه {start_page}"
    return f"صفحه {start_page} تا {end_page}"

def _horizon_days(start: date, exam_date: date | None) -> int:
    if exam_date and exam_date >= start:
        return (exam_date - start).days + 1
    return DEFAULT_HORIZON_DAYS

def build_schedule(
    title: str,
    total_pages: int,
    daily_minutes: int,
    start: date,
    exam_date: date | None,
) -> list[SessionDraft]:
    daily_minutes = max(15, min(daily_minutes, 480))
    days = min(_horizon_days(start, exam_date), MAX_HORIZON_DAYS)

    if total_pages <= 0:
        return [
            SessionDraft(
                title=f"{title} — روز {to_fa_digits(offset + 1)} از {to_fa_digits(days)}",
                scheduled_date=start + timedelta(days=offset),
                duration_minutes=daily_minutes,
            )
            for offset in range(days)
        ]

    total_minutes = total_pages * MINUTES_PER_PAGE

    per_day = max(daily_minutes, ceil(total_minutes / max(days, 1)))
    session_count = ceil(total_minutes / per_day)
    chunk_minutes = ceil(total_minutes / session_count)

    if session_count >= days:
        day_offsets = list(range(session_count))
    else:
        step = days / session_count
        day_offsets = [int(round(i * step)) for i in range(session_count)]

    sessions: list[SessionDraft] = []
    page_cursor = 1

    for index, day_offset in enumerate(day_offsets):
        is_last = index == session_count - 1
        remaining_pages = total_pages - (page_cursor - 1)

        if total_pages > 0:
            if is_last:
                end_page = total_pages
            else:
                remaining_sessions = session_count - index
                pages_chunk = max(1, round(remaining_pages / remaining_sessions))
                end_page = min(total_pages, page_cursor + pages_chunk - 1)
            label = _page_span(page_cursor, end_page, total_pages)
            session_title = f"{title} — {label}"
            page_cursor = end_page + 1
        else:
            session_title = f"مطالعه: {title}"

        sessions.append(
            SessionDraft(
                title=session_title,
                scheduled_date=start + timedelta(days=day_offset),
                duration_minutes=chunk_minutes,
            )
        )
        if total_pages and page_cursor > total_pages:
            break

    return sessions

def create_plan(
    db: Session,
    user: User,
    title: str,
    document: Document | None,
    daily_minutes: int,
    exam_date: date | None,
    start: date | None = None,
) -> StudyPlan:
    start = start or date.today()
    total_pages = document.page_count if document else 0

    plan = StudyPlan(
        user_id=user.id,
        document_id=document.id if document else None,
        title=title.strip(),
        daily_minutes=daily_minutes,
        exam_date=exam_date,
    )
    db.add(plan)
    db.flush()

    for draft in build_schedule(plan.title, total_pages, daily_minutes, start, exam_date):
        db.add(
            StudySession(
                plan_id=plan.id,
                user_id=user.id,
                title=draft.title,
                scheduled_date=draft.scheduled_date,
                duration_minutes=draft.duration_minutes,
            )
        )

    db.commit()
    db.refresh(plan)
    return plan

def toggle_session(db: Session, session: StudySession) -> bool:
    session.is_done = not session.is_done
    db.commit()
    return session.is_done

def plans_of_user(db: Session, user_id: int) -> list[StudyPlan]:
    return list(
        db.scalars(
            select(StudyPlan)
            .where(StudyPlan.user_id == user_id)
            .order_by(StudyPlan.created_at.desc())
        ).all()
    )

def plan_progress(plan: StudyPlan) -> dict:
    total = len(plan.sessions)
    done = sum(1 for s in plan.sessions if s.is_done)
    minutes_total = sum(s.duration_minutes for s in plan.sessions)
    minutes_done = sum(s.duration_minutes for s in plan.sessions if s.is_done)
    return {
        "total": total,
        "done": done,
        "percent": round(done * 100 / total) if total else 0,
        "minutes_total": minutes_total,
        "minutes_done": minutes_done,
    }

def today_sessions(db: Session, user_id: int, day: date | None = None) -> list[StudySession]:
    day = day or date.today()
    return list(
        db.scalars(
            select(StudySession)
            .where(StudySession.user_id == user_id, StudySession.scheduled_date == day)
            .order_by(StudySession.id)
        ).all()
    )

def upcoming_sessions(db: Session, user_id: int, days: int = 7) -> list[StudySession]:
    today = date.today()
    end = today + timedelta(days=days)
    return list(
        db.scalars(
            select(StudySession)
            .where(
                StudySession.user_id == user_id,
                StudySession.scheduled_date > today,
                StudySession.scheduled_date <= end,
                StudySession.is_done.is_(False),
            )
            .order_by(StudySession.scheduled_date, StudySession.id)
        ).all()
    )

def study_stats(db: Session, user_id: int) -> dict:
    sessions = list(
        db.scalars(select(StudySession).where(StudySession.user_id == user_id)).all()
    )
    done = [s for s in sessions if s.is_done]
    today = date.today()
    overdue = [
        s for s in sessions if not s.is_done and s.scheduled_date < today
    ]
    return {
        "sessions_total": len(sessions),
        "sessions_done": len(done),
        "minutes_done": sum(s.duration_minutes for s in done),
        "overdue": len(overdue),
    }
