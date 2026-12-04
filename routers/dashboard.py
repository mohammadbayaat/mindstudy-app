from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import config
from config import settings
from database import get_db
from models import ChatMessage, Document, StudyPlan, User
from security import get_current_user
from services import planner_service
from templates_env import templates

router = APIRouter(tags=["dashboard"])

@router.get("/", include_in_schema=False, response_class=HTMLResponse)
def root(request: Request, db: Session = Depends(get_db)):
    """Return 200 at "/" so uptime/web checks (and hosting probes) never see a redirect."""
    from security import get_current_user_optional

    if get_current_user_optional(request, db):
        return RedirectResponse("/dashboard", status_code=303)
    return templates.TemplateResponse(request, "login.html", {"next": "/dashboard"})

@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    doc_count = db.scalar(select(func.count(Document.id)).where(Document.owner_id == user.id)) or 0
    page_count = (
        db.scalar(select(func.coalesce(func.sum(Document.page_count), 0)).where(Document.owner_id == user.id))
        or 0
    )
    char_count = (
        db.scalar(select(func.coalesce(func.sum(Document.char_count), 0)).where(Document.owner_id == user.id))
        or 0
    )
    question_count = (
        db.scalar(
            select(func.count(ChatMessage.id)).where(
                ChatMessage.user_id == user.id, ChatMessage.role == "user"
            )
        )
        or 0
    )
    recent_docs = db.scalars(
        select(Document)
        .where(Document.owner_id == user.id)
        .order_by(Document.created_at.desc())
        .limit(5)
    ).all()

    env_present = config.env_configured()

    study = planner_service.study_stats(db, user.id)
    today_sessions = planner_service.today_sessions(db, user.id)
    next_plan = db.scalars(
        select(StudyPlan)
        .where(StudyPlan.user_id == user.id, StudyPlan.exam_date.is_not(None))
        .order_by(StudyPlan.exam_date)
    ).first()

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "user": user,
            "active": "dashboard",
            "doc_count": doc_count,
            "page_count": page_count,
            "char_count": char_count,
            "question_count": question_count,
            "recent_docs": recent_docs,
            "study": study,
            "today_sessions": today_sessions,
            "next_plan": next_plan,
            "today": __import__("datetime").date.today(),
            "env_present": env_present,
        },
    )
