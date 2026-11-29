from collections import Counter

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database import get_db
from models import ChatMessage, Document, Flashcard, Quiz, QuizResult, Summary, User
from security import get_current_user
from services import planner_service, text_utils
from templates_env import templates

router = APIRouter(tags=["progress"])

@router.get("/progress", response_class=HTMLResponse)
def progress_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    doc_count = db.scalar(
        select(func.count(Document.id)).where(Document.owner_id == user.id)
    ) or 0
    page_count = db.scalar(
        select(func.coalesce(func.sum(Document.page_count), 0)).where(Document.owner_id == user.id)
    ) or 0
    question_count = db.scalar(
        select(func.count(ChatMessage.id)).where(
            ChatMessage.user_id == user.id, ChatMessage.role == "user"
        )
    ) or 0
    summary_count = db.scalar(
        select(func.count(Summary.id))
        .join(Document, Document.id == Summary.document_id)
        .where(Document.owner_id == user.id)
    ) or 0
    card_count = db.scalar(
        select(func.count(Flashcard.id)).where(Flashcard.user_id == user.id)
    ) or 0
    difficult_count = db.scalar(
        select(func.count(Flashcard.id)).where(
            Flashcard.user_id == user.id, Flashcard.is_difficult.is_(True)
        )
    ) or 0

    results = list(
        db.scalars(
            select(QuizResult)
            .where(QuizResult.user_id == user.id)
            .order_by(QuizResult.id.desc())
            .limit(30)
        ).all()
    )
    quiz_count = len(results)
    scores = [r.score for r in results]
    average = round(sum(scores) / len(scores), 1) if scores else 0.0
    best = max(scores) if scores else 0.0

    recent = list(reversed(results[:8]))

    counter: Counter[str] = Counter()
    for result in results:
        for detail in result.answers or []:
            if detail.get("is_correct"):
                continue
            for token in set(text_utils.tokenize(detail.get("text", ""))):
                counter[token] += 1
    weak_topics = [{"term": term, "count": count} for term, count in counter.most_common(8)]

    history = []
    for result in results[:8]:
        quiz = db.get(Quiz, result.quiz_id)
        document = db.get(Document, quiz.document_id) if quiz else None
        history.append(
            {
                "result": result,
                "document_title": document.title if document else "—",
                "quiz_id": result.quiz_id,
            }
        )

    study = planner_service.study_stats(db, user.id)

    return templates.TemplateResponse(
        request,
        "progress.html",
        {
            "user": user,
            "active": "progress",
            "doc_count": doc_count,
            "page_count": page_count,
            "question_count": question_count,
            "summary_count": summary_count,
            "card_count": card_count,
            "difficult_count": difficult_count,
            "quiz_count": quiz_count,
            "average": average,
            "best": best,
            "recent": recent,
            "weak_topics": weak_topics,
            "history": history,
            "study": study,
        },
    )
