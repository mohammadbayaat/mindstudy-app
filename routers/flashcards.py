from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models import Document, Flashcard, User
from schemas import FlashcardGenerateRequest
from security import get_current_user, get_current_user_api
from services import ai_service, flashcard_service
from templates_env import templates

router = APIRouter(tags=["flashcards"])

def _own_document(db: Session, document_id: int, user: User) -> Document:
    document = db.scalars(
        select(Document).where(Document.id == document_id, Document.owner_id == user.id)
    ).first()
    if document is None:
        raise HTTPException(status_code=404, detail="سند پیدا نشد.")
    return document

def _own_card(db: Session, card_id: int, user: User) -> Flashcard:
    card = db.scalars(
        select(Flashcard).where(Flashcard.id == card_id, Flashcard.user_id == user.id)
    ).first()
    if card is None:
        raise HTTPException(status_code=404, detail="فلش‌کارت پیدا نشد.")
    return card

@router.get("/flashcards", response_class=HTMLResponse)
def flashcards_page(
    request: Request,
    doc_id: int | None = None,
    only_difficult: int = 0,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    documents = db.scalars(
        select(Document).where(Document.owner_id == user.id).order_by(Document.created_at.desc())
    ).all()

    selected = None
    if doc_id is not None:
        selected = _own_document(db, doc_id, user)
    elif documents:
        selected = documents[0]

    cards = (
        flashcard_service.list_cards(db, selected.id, user.id, bool(only_difficult))
        if selected
        else []
    )

    return templates.TemplateResponse(
        request,
        "flashcards.html",
        {
            "user": user,
            "active": "flashcards",
            "documents": documents,
            "selected": selected,
            "cards": cards,
            "only_difficult": bool(only_difficult),
        },
    )

@router.post("/api/flashcards/generate")
def generate_cards(
    payload: FlashcardGenerateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_api),
):
    document = _own_document(db, payload.document_id, user)
    try:
        created = flashcard_service.generate(db, document, user, payload.count)
    except ai_service.AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"created": len(created), "demo_fallback": ai_service.last_fallback()}

@router.post("/flashcards/add")
def add_card(
    document_id: int = Form(...),
    front: str = Form(...),
    back: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    document = _own_document(db, document_id, user)
    if len(front.strip()) < 2 or not back.strip():
        return RedirectResponse(f"/flashcards?doc_id={document.id}&error=1", status_code=303)
    flashcard_service.create_manual(db, document, user, front, back)
    return RedirectResponse(f"/flashcards?doc_id={document.id}&created=1", status_code=303)

@router.post("/flashcards/{card_id}/toggle")
def toggle_card(
    card_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    card = _own_card(db, card_id, user)
    flashcard_service.toggle_difficult(db, card)
    return RedirectResponse(f"/flashcards?doc_id={card.document_id}", status_code=303)

@router.post("/flashcards/{card_id}/delete")
def delete_card(
    card_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    card = _own_card(db, card_id, user)
    document_id = card.document_id
    flashcard_service.delete_card(db, card)
    return RedirectResponse(f"/flashcards?doc_id={document_id}", status_code=303)
