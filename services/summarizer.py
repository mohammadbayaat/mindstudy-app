from sqlalchemy import select
from sqlalchemy.orm import Session

from config import settings
from models import Document, Summary
from services import ai_service, rag_service
from services.prompts import SUMMARY_SYSTEM

LEVELS = {
    "short": {"label": "کوتاه", "points": 3, "budget": 3000},
    "medium": {"label": "متوسط", "points": 5, "budget": 6000},
    "detailed": {"label": "مفصل", "points": 8, "budget": 10000},
}

def get_cached(db: Session, document_id: int, detail_level: str) -> Summary | None:
    return db.scalars(
        select(Summary).where(
            Summary.document_id == document_id, Summary.detail_level == detail_level
        )
    ).first()

def _stale_demo_cache(content: str) -> bool:
    # A demo summary is useless once a real language model is configured.
    if settings.ai_provider.strip().lower() == "mock":
        return False
    return content.lstrip().startswith(ai_service.MockProvider.BANNER.strip()[:12])


def summarize(
    db: Session, document: Document, detail_level: str = "medium", force: bool = False
) -> tuple[str, bool]:
    level = LEVELS.get(detail_level, LEVELS["medium"])

    if not force:
        cached = get_cached(db, document.id, detail_level)
        if cached and not _stale_demo_cache(cached.content):
            return cached.content, True

    text = rag_service.sample_document_text(db, document.id, budget=level["budget"])
    if not text.strip():
        raise ai_service.AIError("متنی برای خلاصه‌سازی در این جزوه پیدا نشد.")

    system = SUMMARY_SYSTEM.format(max_points=level["points"])
    user = (
        f"[TITLE]\n{document.title}\n"
        f"[LEVEL]\n{detail_level}\n"
        f"[POINTS]\n{level['points']}\n"
        f"[CONTEXT]\n{text}"
    )

    content = ai_service.complete(ai_service.TASK_SUMMARY, system, user)

    existing = get_cached(db, document.id, detail_level)
    if existing:
        existing.content = content
    else:
        db.add(Summary(document_id=document.id, detail_level=detail_level, content=content))
    db.commit()
    return content, False
