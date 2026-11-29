from datetime import date, datetime

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

USERNAME_RE = r"^[a-zA-Z0-9_.]{3,30}$"
EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$"

class UserRegister(BaseModel):
    username: str = Field(min_length=3, max_length=30, pattern=USERNAME_RE)
    email: str = Field(max_length=255)
    password: str = Field(min_length=8, max_length=72)
    full_name: str | None = Field(default=None, max_length=120)

    @field_validator("username")
    @classmethod
    def username_lower(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("email")
    @classmethod
    def email_valid(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.match(EMAIL_RE, v):
            raise ValueError("ایمیل معتبر نیست")
        return v

class UserLogin(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=72)

class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    full_name: str | None
    created_at: datetime

class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    original_filename: str
    page_count: int
    char_count: int
    created_at: datetime

class AskRequest(BaseModel):
    document_id: int
    question: str = Field(min_length=2, max_length=1000)

class AskResponse(BaseModel):
    answer: str
    sources: list[int] = []
    grounded: bool = True

class SummaryRequest(BaseModel):
    document_id: int
    detail_level: str = Field(default="medium", pattern="^(short|medium|detailed)$")
    force: bool = False

class QuizGenerateRequest(BaseModel):
    document_id: int
    count: int = Field(default=5, ge=3, le=15)
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")

class QuizSubmitRequest(BaseModel):
    answers: list[int | None]

class FlashcardGenerateRequest(BaseModel):
    document_id: int
    count: int = Field(default=6, ge=3, le=20)

class FlashcardCreate(BaseModel):
    document_id: int
    front: str = Field(min_length=2, max_length=300)
    back: str = Field(min_length=1, max_length=1000)

class QuizQuestionIn(BaseModel):

    question: str = Field(min_length=5)
    options: list[str]
    correct_index: int = Field(ge=0, le=3)
    explanation: str = ""

    @field_validator("options")
    @classmethod
    def exactly_four(cls, v: list[str]) -> list[str]:
        if len(v) != 4:
            raise ValueError("هر سؤال باید دقیقا چهار گزینه داشته باشد")
        return [str(o).strip() for o in v]

class StudyPlanCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    document_id: int | None = None
    daily_minutes: int = Field(default=60, ge=15, le=480)
    exam_date: date | None = None
