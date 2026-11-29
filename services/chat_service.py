from sqlalchemy import select
from sqlalchemy.orm import Session

from config import settings
from models import ChatMessage, Document, User
from services import ai_service, rag_service
from services.prompts import QA_SYSTEM

NOT_FOUND_ANSWER = (
    "این مطلب در جزوه پیدا نشد. 🤔\n"
    "لطفا سؤال را با کلمات موجود در متن جزوه بپرسید یا جزوه دیگری را انتخاب کنید."
)
MAX_HISTORY = 4

def answer_question(
    db: Session, document: Document, user: User, question: str
) -> tuple[str, list[int], bool]:
    question = question.strip()
    chunks = rag_service.retrieve_hybrid(db, document.id, question, top_k=settings.qa_top_k)
    grounded = rag_service.is_grounded(chunks)

    if grounded:
        context = rag_service.build_context(chunks)
        pages = rag_service.source_pages(chunks)
        history = _recent_history(db, document.id, user.id)
        terms = rag_service.expanded_terms(question)
        terms_block = f"[TERMS]\n{'، '.join(terms)}\n\n" if terms else ""
        user_content = (
            f"[HISTORY]\n{history or 'بدون تاریخچه'}\n\n"
            f"[QUESTION]\n{question}\n\n"
            f"{terms_block}"
            f"[CONTEXT]\n{context}"
        )
        try:
            answer = ai_service.get_provider().complete(ai_service.TASK_QA, QA_SYSTEM, user_content)
        except ai_service.AIError:
            raise
    else:
        pages = []
        answer = NOT_FOUND_ANSWER

    db.add(ChatMessage(document_id=document.id, user_id=user.id, role="user", content=question))
    db.add(
        ChatMessage(
            document_id=document.id,
            user_id=user.id,
            role="assistant",
            content=answer,
            sources=",".join(str(p) for p in pages) or None,
        )
    )
    db.commit()
    return answer, pages, grounded

def _recent_history(db: Session, document_id: int, user_id: int) -> str:
    rows = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.document_id == document_id, ChatMessage.user_id == user_id)
        .order_by(ChatMessage.id.desc())
        .limit(MAX_HISTORY)
    ).all()
    lines = []
    for msg in reversed(rows):
        role = "دانشجو" if msg.role == "user" else "دستیار"
        lines.append(f"{role}: {msg.content[:300]}")
    return "\n".join(lines)

def history(db: Session, document_id: int, user_id: int) -> list[ChatMessage]:
    return list(
        db.scalars(
            select(ChatMessage)
            .where(ChatMessage.document_id == document_id, ChatMessage.user_id == user_id)
            .order_by(ChatMessage.id)
        ).all()
    )

def clear_history(db: Session, document_id: int, user_id: int) -> int:
    rows = db.scalars(
        select(ChatMessage).where(
            ChatMessage.document_id == document_id, ChatMessage.user_id == user_id
        )
    ).all()
    count = len(rows)
    for row in rows:
        db.delete(row)
    db.commit()
    return count
