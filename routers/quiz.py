from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models import Document, Quiz, QuizResult, User
from schemas import QuizGenerateRequest, QuizSubmitRequest
from security import get_current_user, get_current_user_api
from services import ai_service, quiz_service
from templates_env import templates

router = APIRouter(tags=["quiz"])

def _own_document(db: Session, document_id: int, user: User) -> Document:
    document = db.scalars(
        select(Document).where(Document.id == document_id, Document.owner_id == user.id)
    ).first()
    if document is None:
        raise HTTPException(status_code=404, detail="سند پیدا نشد.")
    return document

@router.get("/quiz", response_class=HTMLResponse)
def quiz_page(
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
        selected = _own_document(db, doc_id, user)
    elif documents:
        selected = documents[0]

    history = []
    if selected:
        rows = db.execute(
            select(Quiz, QuizResult)
            .join(QuizResult, QuizResult.quiz_id == Quiz.id, isouter=True)
            .where(Quiz.document_id == selected.id, Quiz.user_id == user.id)
            .order_by(Quiz.id.desc())
            .limit(8)
        ).all()
        history = [{"quiz": q, "result": r} for q, r in rows]

    return templates.TemplateResponse(
        request,
        "quiz.html",
        {
            "user": user,
            "active": "quiz",
            "documents": documents,
            "selected": selected,
            "history": history,
            "difficulties": quiz_service.FA_DIFFICULTY,
        },
    )

@router.post("/api/quiz/generate")
def generate_quiz(
    payload: QuizGenerateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_api),
):
    document = _own_document(db, payload.document_id, user)
    try:
        quiz = quiz_service.generate(db, document, user, payload.count, payload.difficulty)
    except ai_service.AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "demo_fallback": ai_service.last_fallback(),
        "quiz_id": quiz.id,
        "difficulty": quiz.difficulty,
        "questions": [
            {"text": q.text, "options": q.options} for q in quiz.questions
        ],
    }

@router.post("/api/quiz/{quiz_id}/submit")
def submit_quiz(
    quiz_id: int,
    payload: QuizSubmitRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user_api),
):
    quiz = db.scalars(
        select(Quiz).where(Quiz.id == quiz_id, Quiz.user_id == user.id)
    ).first()
    if quiz is None:
        raise HTTPException(status_code=404, detail="آزمون پیدا نشد.")

    result = quiz_service.grade(db, quiz, payload.answers, user)
    return {
        "score": result.score,
        "correct_count": result.correct_count,
        "total_count": result.total_count,
        "details": result.answers,
    }

@router.get("/quiz/result/{quiz_id}", response_class=HTMLResponse)
def quiz_result_page(
    quiz_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = db.execute(
        select(Quiz, QuizResult)
        .join(QuizResult, QuizResult.quiz_id == Quiz.id)
        .where(Quiz.id == quiz_id, Quiz.user_id == user.id)
        .order_by(QuizResult.id.desc())
        .limit(1)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="نتیجه‌ای برای این آزمون پیدا نشد.")

    quiz, result = row
    document = db.get(Document, quiz.document_id)
    return templates.TemplateResponse(
        request,
        "quiz_result.html",
        {
            "user": user,
            "active": "quiz",
            "quiz": quiz,
            "result": result,
            "document": document,
        },
    )

@router.post("/quiz/{quiz_id}/delete")
def delete_quiz(
    quiz_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    quiz = db.scalars(select(Quiz).where(Quiz.id == quiz_id, Quiz.user_id == user.id)).first()
    if quiz is None:
        raise HTTPException(status_code=404, detail="آزمون پیدا نشد.")
    doc_id = quiz.document_id
    db.delete(quiz)
    db.commit()
    return RedirectResponse(f"/quiz?doc_id={doc_id}", status_code=303)
