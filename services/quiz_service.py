import json
import re

from pydantic import ValidationError
from sqlalchemy.orm import Session

from models import Document, Quiz, QuizQuestion, QuizResult, User
from schemas import QuizQuestionIn
from services import ai_service, rag_service
from services.prompts import QUIZ_SYSTEM

FA_DIFFICULTY = {"easy": "ساده", "medium": "متوسط", "hard": "دشوار"}

RETRY_SYSTEM_SUFFIX = (
    "\n\nخروجی قبلی نامعتبر بود. این بار **فقط** یک شیء JSON معتبر بده، "
    "بدون هیچ متن اضافه، بدون ``` و بدون توضیح."
)

def _extract_json(raw: str) -> dict | None:
    text = raw.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None

def parse_questions(raw: str) -> list[QuizQuestionIn]:
    data = _extract_json(raw)
    if not data or not isinstance(data.get("questions"), list):
        return []

    valid: list[QuizQuestionIn] = []
    seen: set[str] = set()
    for item in data["questions"]:
        try:
            question = QuizQuestionIn(**item)
        except (ValidationError, TypeError):
            continue
        if len(set(question.options)) != 4:
            continue
        if question.question in seen:
            continue
        seen.add(question.question)
        valid.append(question)
    return valid

def generate(
    db: Session, document: Document, user: User, count: int = 5, difficulty: str = "medium"
) -> Quiz:
    text = rag_service.sample_document_text(db, document.id, budget=8000)
    if not text.strip():
        raise ai_service.AIError("متنی برای ساخت آزمون در این جزوه پیدا نشد.")

    system = QUIZ_SYSTEM.format(count=count, difficulty=FA_DIFFICULTY.get(difficulty, "متوسط"))
    user_content = (
        f"[COUNT]\n{count}\n[DIFFICULTY]\n{difficulty}\n"
        f"[TITLE]\n{document.title}\n[CONTEXT]\n{text}"
    )

    provider = ai_service.get_provider()
    questions = parse_questions(provider.complete(ai_service.TASK_QUIZ, system, user_content))
    if not questions:
        questions = parse_questions(
            provider.complete(ai_service.TASK_QUIZ, system + RETRY_SYSTEM_SUFFIX, user_content)
        )
    if not questions:
        raise ai_service.AIError(
            "مدل نتوانست سؤال معتبر تولید کند. لطفا دوباره تلاش کنید یا تعداد سؤال را کمتر کنید."
        )

    quiz = Quiz(document_id=document.id, user_id=user.id, difficulty=difficulty)
    db.add(quiz)
    db.flush()

    for position, question in enumerate(questions[:count]):
        db.add(
            QuizQuestion(
                quiz_id=quiz.id,
                position=position,
                text=question.question,
                options=question.options,
                correct_index=question.correct_index,
                explanation=question.explanation or None,
            )
        )
    db.commit()
    db.refresh(quiz)
    return quiz

def grade(db: Session, quiz: Quiz, answers: list[int | None], user: User) -> QuizResult:
    questions = quiz.questions
    correct_count = 0
    details = []

    for index, question in enumerate(questions):
        chosen = answers[index] if index < len(answers) else None
        is_correct = chosen == question.correct_index
        if is_correct:
            correct_count += 1
        details.append(
            {
                "text": question.text,
                "options": question.options,
                "correct_index": question.correct_index,
                "chosen": chosen,
                "is_correct": is_correct,
                "explanation": question.explanation or "",
            }
        )

    total = len(questions) or 1
    score = round(correct_count * 100 / total, 1)

    result = QuizResult(
        quiz_id=quiz.id,
        user_id=user.id,
        score=score,
        correct_count=correct_count,
        total_count=len(questions),
        answers=details,
    )
    db.add(result)
    db.commit()
    db.refresh(result)
    return result
