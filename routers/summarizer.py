from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models import Document, User
from schemas import SummaryRequest
from security import get_current_user, get_current_user_api
from services import ai_service, summarizer
from services.render import md_lite
from templates_env import templates

router = APIRouter(tags=["summarizer"])

@router.get("/summarizer", response_class=HTMLResponse)
def summarizer_page(
    request: Request,
    doc_id: int | None = None,
    level: str = "medium",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    documents = db.scalars(
        select(Document).where(Document.owner_id == user.id).order_by(Document.created_at.desc())
    ).all()

    selected = None
    if doc_id is not None:
        selected = db.scalars(
            select(Document).where(Document.id == doc_id, Document.owner_id == user.id)
        ).first()
    elif documents:
        selected = documents[0]

    level = level if level in summarizer.LEVELS else "medium"
    cached = summarizer.get_cached(db, selected.id, level) if selected else None

    return templates.TemplateResponse(
        request,
        "summarizer.html",
        {
            "user": user,
            "active": "summarizer",
            "documents": documents,
            "selected": selected,
            "levels": summarizer.LEVELS,
            "level": level,
            "summary_html": md_lite(cached.content) if cached else None,
        },
    )

@router.post("/api/summarizer/run")
def run_summary(
    payload: SummaryRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_api),
):
    document = db.scalars(
        select(Document).where(Document.id == payload.document_id, Document.owner_id == user.id)
    ).first()
    if document is None:
        raise HTTPException(status_code=404, detail="سند پیدا نشد.")

    try:
        content, from_cache = summarizer.summarize(
            db, document, payload.detail_level, force=payload.force
        )
    except ai_service.AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "summary": content,
        "html": md_lite(content),
        "cached": from_cache,
        "level": payload.detail_level,
        "demo_fallback": ai_service.last_fallback(),
    }

@router.get("/summarizer/export")
def export_summary(
    doc_id: int,
    level: str = "medium",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    document = db.scalars(
        select(Document).where(Document.id == doc_id, Document.owner_id == user.id)
    ).first()
    if document is None:
        raise HTTPException(status_code=404, detail="سند پیدا نشد.")

    level = level if level in summarizer.LEVELS else "medium"
    cached = summarizer.get_cached(db, document.id, level)
    if cached is None:
        raise HTTPException(status_code=404, detail="برای این سطح، خلاصه‌ای ذخیره نشده است.")

    body = (
        f"خلاصه جزوه: {document.title}\n"
        f"سطح: {summarizer.LEVELS[level]['label']} — {document.page_count} صفحه\n"
        f"{'-' * 40}\n\n{cached.content}\n\n"
        f"{'-' * 40}\nساخته‌شده با MindStudy\n"
    )
    filename = f"summary-{document.id}-{level}.txt"
    return PlainTextResponse(
        body,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
