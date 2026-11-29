from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models import Document, StudyPlan, StudySession, User
from security import get_current_user
from services import jalali, planner_service
from templates_env import templates

router = APIRouter(tags=["planner"])

@router.get("/planner", response_class=HTMLResponse)
def planner_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    plans = planner_service.plans_of_user(db, user.id)
    documents = db.scalars(
        select(Document).where(Document.owner_id == user.id).order_by(Document.created_at.desc())
    ).all()

    return templates.TemplateResponse(
        request,
        "planner.html",
        {
            "user": user,
            "active": "planner",
            "plans": plans,
            "documents": documents,
            "progress": {plan.id: planner_service.plan_progress(plan) for plan in plans},
            "today_sessions": planner_service.today_sessions(db, user.id),
            "upcoming": planner_service.upcoming_sessions(db, user.id),
            "stats": planner_service.study_stats(db, user.id),
            "today": date.today(),
            "jalali_today": jalali.today_jalali(),
            "jalali_months": list(enumerate(jalali.MONTHS, start=1)),
            "jalali_years": list(range(jalali.today_jalali()[0], jalali.today_jalali()[0] + 6)),
            "error": request.query_params.get("error"),
            "created": request.query_params.get("created") == "1",
        },
    )

@router.post("/planner/create")
def create_plan(
    title: str = Form(...),
    document_id: str = Form(""),
    daily_minutes: int = Form(60),
    exam_date: str = Form(""),
    j_year: str = Form(""),
    j_month: str = Form(""),
    j_day: str = Form(""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    title = title.strip()
    if len(title) < 2:
        return RedirectResponse("/planner?error=title", status_code=303)

    document = None
    if document_id.strip():
        document = db.scalars(
            select(Document).where(
                Document.id == int(document_id), Document.owner_id == user.id
            )
        ).first()

    parsed_date: date | None = None
    if j_year.strip():
        try:
            parsed_date = jalali.jalali_to_gregorian(int(j_year), int(j_month), int(j_day))
        except (ValueError, TypeError):
            return RedirectResponse("/planner?error=date", status_code=303)
        if parsed_date < date.today():
            return RedirectResponse("/planner?error=past", status_code=303)
    elif exam_date.strip():
        try:
            parsed_date = date.fromisoformat(exam_date.strip())
        except ValueError:
            try:
                parsed_date = jalali.parse_jalali(exam_date.strip())
            except ValueError:
                return RedirectResponse("/planner?error=date", status_code=303)
        if parsed_date < date.today():
            return RedirectResponse("/planner?error=past", status_code=303)

    minutes = max(15, min(daily_minutes, 480))
    planner_service.create_plan(db, user, title, document, minutes, parsed_date)
    return RedirectResponse("/planner?created=1", status_code=303)

@router.post("/planner/session/{session_id}/toggle")
def toggle_session(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = db.scalars(
        select(StudySession).where(StudySession.id == session_id, StudySession.user_id == user.id)
    ).first()
    if session is None:
        raise HTTPException(status_code=404, detail="جلسه پیدا نشد.")
    planner_service.toggle_session(db, session)
    return RedirectResponse("/planner#today", status_code=303)

@router.post("/planner/{plan_id}/delete")
def delete_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    plan = db.scalars(
        select(StudyPlan).where(StudyPlan.id == plan_id, StudyPlan.user_id == user.id)
    ).first()
    if plan is None:
        raise HTTPException(status_code=404, detail="برنامه پیدا نشد.")
    db.delete(plan)
    db.commit()
    return RedirectResponse("/planner", status_code=303)
