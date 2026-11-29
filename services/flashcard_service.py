import json
import re

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Document, Flashcard, User
from services import ai_service, rag_service, text_utils
from services.prompts import FLASHCARD_RETRY_SUFFIX, FLASHCARD_SYSTEM

class CardIn(BaseModel):
    front: str = Field(min_length=2, max_length=300)
    back: str = Field(min_length=2, max_length=1000)

CLOZE = "_____"
ANSWER_PREFIXES = ("پاسخ:", "پاسخ :", "جواب:", "جواب :", "answer:")
MAX_CLOZE_WORDS = 6

def _tidy(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).strip("\"«» ")

def _strip_prefix(back: str) -> str:
    lowered = back.lower()
    for prefix in ANSWER_PREFIXES:
        if lowered.startswith(prefix):
            return back[len(prefix) :].strip()
    return back

def _is_question(text: str) -> bool:
    return text.rstrip().endswith(("؟", "?"))

def _shares_most_words(front: str, back: str, threshold: float = 0.9) -> bool:
    front_words = set(text_utils.normalize(front).split())
    back_words = set(text_utils.normalize(back).split())
    if len(back_words) < 4 or not front_words:
        return False
    return len(back_words & front_words) / len(back_words) >= threshold

def check_card(front: str, back: str) -> tuple[str, str] | None:
    front, back = _tidy(front), _strip_prefix(_tidy(back))
    if len(front) < 2 or len(back) < 2:
        return None
    if _is_question(back):
        return None
    if text_utils.normalize(front) == text_utils.normalize(back):
        return None
    if CLOZE in front:
        if len(back.split()) > MAX_CLOZE_WORDS:
            return None
        parts = front.split(CLOZE)
        if any(back and back in part for part in parts):
            return None
    elif _shares_most_words(front, back):
        return None
    return front, back

def _parse_cards(raw: str) -> list[CardIn]:
    text = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return []
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return []

    items = data.get("flashcards") or data.get("cards") or []
    if not isinstance(items, list):
        return []

    cards: list[CardIn] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        checked = check_card(str(item.get("front", "")), str(item.get("back", "")))
        if checked is None:
            continue
        front, back = checked
        key = text_utils.normalize(front)
        if key in seen:
            continue
        seen.add(key)
        cards.append(CardIn(front=front, back=back))
    return cards

def list_cards(db: Session, document_id: int, user_id: int, only_difficult: bool = False):
    stmt = select(Flashcard).where(
        Flashcard.document_id == document_id, Flashcard.user_id == user_id
    )
    if only_difficult:
        stmt = stmt.where(Flashcard.is_difficult.is_(True))
    return list(db.scalars(stmt.order_by(Flashcard.id.desc())).all())

def generate(
    db: Session, document: Document, user: User, count: int = 6
) -> list[Flashcard]:
    text = rag_service.sample_document_text(db, document.id, budget=7000)
    if not text.strip():
        raise ai_service.AIError("متنی برای ساخت فلش‌کارت پیدا نشد.")

    system = FLASHCARD_SYSTEM.format(count=count)
    user_content = f"[COUNT]\n{count}\n[CONTEXT]\n{text}"
    provider = ai_service.get_provider()
    cards = _parse_cards(provider.complete(ai_service.TASK_FLASHCARDS, system, user_content))

    if len(cards) < count:
        retry = _parse_cards(
            provider.complete(
                ai_service.TASK_FLASHCARDS, system + FLASHCARD_RETRY_SUFFIX, user_content
            )
        )
        known = {text_utils.normalize(card.front) for card in cards}
        for card in retry:
            key = text_utils.normalize(card.front)
            if key not in known:
                known.add(key)
                cards.append(card)

    if not cards:
        raise ai_service.AIError(
            "مدل نتوانست فلش‌کارت معتبر تولید کند. دوباره تلاش کنید یا تعداد کارت را کمتر کنید."
        )

    existing = {
        text_utils.normalize(card.front) for card in list_cards(db, document.id, user.id)
    }
    created: list[Flashcard] = []
    for card in cards[:count]:
        key = text_utils.normalize(card.front)
        if key in existing:
            continue
        existing.add(key)
        row = Flashcard(
            document_id=document.id, user_id=user.id, front=card.front, back=card.back
        )
        db.add(row)
        created.append(row)
    db.commit()
    for row in created:
        db.refresh(row)
    return created

def create_manual(db: Session, document: Document, user: User, front: str, back: str) -> Flashcard:
    row = Flashcard(document_id=document.id, user_id=user.id, front=front.strip(), back=back.strip())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row

def toggle_difficult(db: Session, card: Flashcard) -> bool:
    card.is_difficult = not card.is_difficult
    db.commit()
    return card.is_difficult

def delete_card(db: Session, card: Flashcard) -> None:
    db.delete(card)
    db.commit()
