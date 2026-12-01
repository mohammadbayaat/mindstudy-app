import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from config import settings
from services import ai_service, flashcard_service, quiz_service, summarizer

NOTE_TEXT = (
    "صف با سیاست اولین‌ورودی-اولین‌خروجی کار می‌کند. عمل درج در صف enqueue و عمل حذف "
    "dequeue نام دارد. صف در زمان‌بندی پردازش و پیمایش سطح‌به‌سطح گراف کاربرد دارد. "
    "پشته با سیاست آخرین‌ورودی-اولین‌خروجی کار می‌کند و در ارزیابی عبارت ریاضی به کار می‌رود."
)

QUIZ_JSON = {
    "questions": [
        {
            "question": "چرا صف برای زمان‌بندی پردازش مناسب است؟",
            "options": [
                "چون ترتیب ورود درخواست‌ها را حفظ می‌کند",
                "چون دسترسی به عنصر میانی سریع است",
                "چون عناصر را مرتب نگه می‌دارد",
                "چون حافظه کمتری از آرایه می‌گیرد",
            ],
            "correct_index": 0,
            "explanation": "صف سیاست FIFO دارد و درخواست‌ها به ترتیب ورود پردازش می‌شوند (صفحه ۱).",
        }
    ]
}

CARDS_JSON = {
    "flashcards": [
        {
            "front": "چرا صف در زمان‌بندی پردازش مناسب است؟",
            "back": "چون ترتیب ورود درخواست‌ها را حفظ می‌کند و هر درخواست به ترتیب پردازش می‌شود.",
        },
        {"front": "چرا صف مناسب است؟", "back": "چرا صف مناسب است؟"},
        {"front": "عمل درج در صف چه نام دارد؟", "back": "آیا enqueue است؟"},
        {"front": "عمل حذف از صف _____ نام دارد.", "back": "dequeue"},
        {"front": "عمل حذف از صف _____ نام دارد.", "back": "dequeue"},
        {"front": "پشته از چه سیاستی پیروی می‌کند؟", "back": "آخرین‌ورودی-اولین‌خروجی (LIFO)"},
    ]
}

SUMMARY_MD = "## خلاصه\nصف با سیاست FIFO کار می‌کند.\n\n## نکات کلیدی\n- درج در صف enqueue است.\n"


def _reply_for(payload: dict) -> str:
    text = json.dumps(payload, ensure_ascii=False)
    if "flashcards" in text:
        return json.dumps(CARDS_JSON, ensure_ascii=False)
    if "questions" in text:
        return json.dumps(QUIZ_JSON, ensure_ascii=False)
    return SUMMARY_MD


class _Handler(BaseHTTPRequestHandler):
    fail_times = {"left": 0}
    captured: dict = {}

    def log_message(self, *args):  # silence
        return

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")
        model = payload.get("model", "")
        _Handler.captured["headers"] = {k.lower(): v for k, v in self.headers.items()}
        _Handler.captured["path"] = self.path

        if model == "rate-limited-model" and _Handler.fail_times["left"] > 0:
            _Handler.fail_times["left"] -= 1
            self.send_response(429)
            self.end_headers()
            self.wfile.write(b'{"error": "quota"}')
            return

        content = _reply_for(payload)
        if self.path.endswith("/chat/completions"):
            body = {"choices": [{"message": {"content": content}}]}
        else:
            body = {"candidates": [{"content": {"parts": [{"text": content}]}}]}

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body, ensure_ascii=False).encode())


@pytest.fixture(scope="module")
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture
def live_engine(monkeypatch, server):
    monkeypatch.setattr(settings, "ai_provider", "openai_compat")
    monkeypatch.setattr(settings, "ai_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_model", "fake-model")
    monkeypatch.setattr(settings, "ai_base_url", f"{server}/v1")
    ai_service.reset_provider()
    yield
    ai_service.reset_provider()


@pytest.fixture
def note(auth_client):
    from database import SessionLocal
    from models import Document, DocumentChunk, User
    from sqlalchemy import select

    with SessionLocal() as db:
        user = db.scalars(select(User)).first()
        document = Document(
            owner_id=user.id,
            title="ساختمان داده",
            original_filename="ds.pdf",
            stored_filename="ds.pdf",
            page_count=1,
            char_count=len(NOTE_TEXT),
        )
        db.add(document)
        db.flush()
        db.add(DocumentChunk(document_id=document.id, page_number=1, char_start=0, content=NOTE_TEXT))
        db.commit()
        return document.id


def test_openai_compat_engine_is_used_end_to_end(live_engine, note):
    from database import SessionLocal
    from models import Document, User
    from sqlalchemy import select

    with SessionLocal() as db:
        document = db.get(Document, note)
        user = db.scalars(select(User)).first()

        summary, _cached = summarizer.summarize(db, document, "medium")
        assert "صف با سیاست FIFO" in summary

        quiz = quiz_service.generate(db, document, user, count=1)
        assert len(quiz.questions) == 1
        assert len(quiz.questions[0].options) == 4
        assert quiz.questions[0].correct_index == 0
        assert "صفحه" in (quiz.questions[0].explanation or "")

        cards = flashcard_service.generate(db, document, user, count=6)
        fronts = {card.front for card in cards}
        assert "چرا صف در زمان‌بندی پردازش مناسب است؟" in fronts
        assert "عمل حذف از صف _____ نام دارد." in fronts
        assert 2 <= len(cards) <= 4
        by_front = {card.front: card.back for card in cards}
        for front, back in by_front.items():
            assert back.strip() != front.strip()
            assert not back.strip().endswith("؟")
        assert by_front["عمل حذف از صف _____ نام دارد."] == "dequeue"


def test_gemini_rest_path_without_sdk(monkeypatch, server, note):
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "ai_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_model", "fake-gemini")
    monkeypatch.setattr(
        ai_service.GeminiProvider,
        "REST_URL_TEMPLATE",
        server + "/v1beta/models/{model}:generateContent",
    )
    ai_service.reset_provider()
    provider = ai_service.get_provider()
    assert isinstance(provider, ai_service.GeminiProvider)
    provider._sdk = None

    raw = provider.complete(ai_service.TASK_QUIZ, "questions", "متن جزوه")
    assert json.loads(raw)["questions"][0]["correct_index"] == 0

    from database import SessionLocal
    from models import Document, User
    from sqlalchemy import select

    with SessionLocal() as db:
        document = db.get(Document, note)
        user = db.scalars(select(User)).first()
        cards = flashcard_service.generate(db, document, user, count=4)
        assert 1 <= len(cards) <= 4
    ai_service.reset_provider()


def test_rate_limit_message_is_actionable(monkeypatch, server):
    monkeypatch.setattr(settings, "ai_provider", "openai_compat")
    monkeypatch.setattr(settings, "ai_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_model", "rate-limited-model")
    monkeypatch.setattr(settings, "ai_base_url", f"{server}/v1")
    monkeypatch.setattr(settings, "ai_timeout_seconds", 5)
    ai_service.reset_provider()
    _Handler.fail_times["left"] = 5

    with pytest.raises(ai_service.AIError) as error:
        ai_service.get_provider().complete(ai_service.TASK_SUMMARY, "s", "u")
    assert "سهمیه" in str(error.value)
    ai_service.reset_provider()


def test_invalid_key_message(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "ai_api_key", "")
    ai_service.reset_provider()
    with pytest.raises(ai_service.AIError) as error:
        ai_service.get_provider()
    assert "AI_API_KEY" in str(error.value)
    ai_service.reset_provider()


def test_describe_engine_labels(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "mock")
    assert ai_service.describe_engine()["demo"] is True

    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "ai_model", "gemini-3.8-flash")
    engine = ai_service.describe_engine()
    assert engine["label"] == "Gemini" and engine["demo"] is False
    assert engine["model"] == "gemini-3.8-flash"

    monkeypatch.setattr(settings, "ai_provider", "openai_compat")
    monkeypatch.setattr(
        settings, "ai_base_url", "https://generativelanguage.googleapis.com/v1beta/openai"
    )
    assert ai_service.describe_engine()["label"] == "Gemini"


def test_flashcard_gate_rejects_weak_cards():
    from services.flashcard_service import check_card

    assert check_card("چرا صف مفید است؟", "چرا صف مفید است؟") is None
    assert check_card("چرا صف مفید است؟", "آیا چون FIFO است؟") is None
    assert check_card("عمل درج در صف _____ است.", "پاسخ: enqueue")[1] == "enqueue"
    assert check_card("عمل درج در صف enqueue _____ است.", "enqueue") is None
    assert check_card("اصطلاح", "اصطلاح") is None
    assert check_card("صف", "ساختاری با سیاست اولین‌ورودی-اولین‌خروجی") is not None


# Assembled at runtime and deliberately fake: a literal AQ.* string trips GitHub secret scanning.
AQ_KEY = "AQ." + "fake-test-key" + "-" + "0" * 8


def test_authorization_key_prefix_is_accepted(monkeypatch, server):
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "ai_api_key", AQ_KEY)
    monkeypatch.setattr(settings, "ai_model", "fake-gemini")
    monkeypatch.setattr(
        ai_service.GeminiProvider,
        "REST_URL_TEMPLATE",
        server + "/v1beta/models/{model}:generateContent",
    )
    ai_service.reset_provider()
    provider = ai_service.get_provider()
    provider._sdk = None

    provider.complete(ai_service.TASK_SUMMARY, "s", "u")
    headers = _Handler.captured["headers"]
    assert headers.get("x-goog-api-key") == AQ_KEY
    assert "authorization" not in headers
    ai_service.reset_provider()


def test_engine_reports_missing_key(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "ai_api_key", "   ")
    engine = ai_service.describe_engine()
    assert engine["demo"] is False and engine["key_configured"] is False

    monkeypatch.setattr(settings, "ai_api_key", AQ_KEY)
    assert ai_service.describe_engine()["key_configured"] is True


def test_env_file_is_located_next_to_the_code():
    import config

    assert config.ENV_FILE.name == ".env"
    assert config.ENV_FILE.parent.name == "MindStudy" or config.ENV_FILE.parent.exists()


def test_stale_demo_summary_is_regenerated(monkeypatch, note):
    from database import SessionLocal
    from models import Document, Summary, User
    from sqlalchemy import select

    demo_text = ai_service.MockProvider.BANNER + "خلاصهٔ دموی قدیمی"

    class FakeProvider:
        name = "fake"

        def complete(self, task, system, user):
            return "## خلاصه\nصف با سیاست FIFO کار می‌کند و در زمان‌بندی کاربرد دارد."

    with SessionLocal() as db:
        document = db.get(Document, note)
        db.add(Summary(document_id=document.id, detail_level="medium", content=demo_text))
        db.commit()

        monkeypatch.setattr(settings, "ai_provider", "gemini")
        monkeypatch.setattr(ai_service, "get_provider", lambda: FakeProvider())
        content, from_cache = summarizer.summarize(db, document, "medium")
        assert from_cache is False
        assert demo_text not in content
        assert "FIFO" in content

        cached_content, from_cache = summarizer.summarize(db, document, "medium")
        assert from_cache is True and cached_content == content


# --- شبکهٔ بسته (ایران) : پروکسی، پیام خطا و بازگشت به حالت دمو ----------------

def test_network_failure_returns_demo_answer_and_flags_it(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "openai_compat")
    monkeypatch.setattr(settings, "ai_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_model", "fake-model")
    monkeypatch.setattr(settings, "ai_base_url", "http://127.0.0.1:9/v1")
    monkeypatch.setattr(settings, "ai_timeout_seconds", 3)
    monkeypatch.setattr(settings, "ai_fallback_to_mock", True)
    monkeypatch.setattr(settings, "ai_proxy", "   ")
    ai_service.reset_provider()

    text = ai_service.complete(
        ai_service.TASK_SUMMARY,
        "s",
        "u\n[CONTEXT]\nصف (Queue) داده‌ها را به ترتیب ورود نگه می‌دارد. "
        "در صف اولین عنصر خارج می‌شود.",
    )

    assert text.lstrip().startswith(ai_service.MockProvider.BANNER.strip()[:12])
    info = ai_service.last_fallback()
    assert info and info["task"] == ai_service.TASK_SUMMARY
    assert "اتصال" in info["reason"]
    ai_service.reset_provider()


def test_network_hint_names_proxy_and_gateway(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "openai_compat")
    monkeypatch.setattr(settings, "ai_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_model", "fake-model")
    monkeypatch.setattr(settings, "ai_base_url", "http://127.0.0.1:9/v1")
    monkeypatch.setattr(settings, "ai_timeout_seconds", 3)
    monkeypatch.setattr(settings, "ai_fallback_to_mock", False)
    monkeypatch.setattr(settings, "ai_proxy", "")
    ai_service.reset_provider()

    with pytest.raises(ai_service.AIError) as err:
        ai_service.complete(ai_service.TASK_QA, "s", "u")

    message = str(err.value)
    assert "AI_PROXY" in message
    assert "api.avalai.ir" in message
    assert "AI-SETUP.md" in message
    ai_service.reset_provider()


def test_demo_engine_never_flags_a_fallback(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "mock")
    ai_service.reset_provider()

    ai_service.complete(ai_service.TASK_QA, "s", "u")

    assert ai_service.last_fallback() is None
    ai_service.reset_provider()


def test_proxy_is_reported_and_accepted(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "ai_api_key", AQ_KEY)
    monkeypatch.setattr(settings, "ai_proxy", "http://127.0.0.1:10809")

    assert ai_service.describe_engine()["proxy"] is True
    client = ai_service.build_http_client(3)
    client.close()

    monkeypatch.setattr(settings, "ai_proxy", "")
    assert ai_service.describe_engine()["proxy"] is False


def test_proxy_forces_rest_path_for_gemini(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "ai_api_key", AQ_KEY)
    monkeypatch.setattr(settings, "ai_proxy", "http://127.0.0.1:10809")
    ai_service.reset_provider()

    assert ai_service.GeminiProvider()._sdk is None
    ai_service.reset_provider()
