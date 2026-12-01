from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models import Document, User
from schemas import AskRequest
from security import get_current_user, get_current_user_api
from services import ai_service, chat_service
from templates_env import templates

router = APIRouter(tags=["assistant"])

def _get_document(db: Session, document_id: int, user: User) -> Document:
    document = db.scalars(
        select(Document).where(Document.id == document_id, Document.owner_id == user.id)
    ).first()
    if document is None:
        raise HTTPException(status_code=404, detail="سند پیدا نشد.")
    return document

@router.get("/assistant", response_class=HTMLResponse)
def assistant_page(
    request: Request,
    doc_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    documents = db.scalars(
        select(Document).where(Document.owner_id == user.id).order_by(Document.created_at.desc())
    ).all()

    selected = None
    if doc_id is not None:
        selected = _get_document(db, doc_id, user)
    elif documents:
        selected = documents[0]

    messages = chat_service.history(db, selected.id, user.id) if selected else []

    return templates.TemplateResponse(
        request,
        "assistant.html",
        {
            "user": user,
            "active": "assistant",
            "documents": documents,
            "selected": selected,
            "messages": messages,
            "ai_provider": ai_service.current_provider_name(),
        },
    )

@router.post("/api/assistant/ask")
def ask(
    payload: AskRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_api),
):
    document = _get_document(db, payload.document_id, user)
    try:
        answer, sources, grounded = chat_service.answer_question(
            db, document, user, payload.question
        )
    except ai_service.AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "answer": answer,
        "sources": sources,
        "grounded": grounded,
        "demo_fallback": ai_service.last_fallback(),
    }

@router.get("/api/assistant/history/{document_id}")
def get_history(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_api),
):
    document = _get_document(db, document_id, user)
    rows = chat_service.history(db, document.id, user.id)
    return {
        "messages": [
            {
                "role": row.role,
                "content": row.content,
                "sources": [int(x) for x in row.sources.split(",")] if row.sources else [],
            }
            for row in rows
        ]
    }

@router.post("/api/assistant/clear/{document_id}")
def clear(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_api),
):
    document = _get_document(db, document_id, user)
    count = chat_service.clear_history(db, document.id, user.id)
    return {"deleted": count}
