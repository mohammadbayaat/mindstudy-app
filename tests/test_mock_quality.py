import json

from services import ai_service, text_utils

NOTE = (
    "صف ساختمان داده‌ای است که با سیاست اولین‌ورودی-اولین‌خروجی کار می‌کند. "
    "عمل درج در صف enqueue نام دارد.\n"
    "درخت جست‌وجوی دودویی درختی است که مقدار هر گره از زیردرخت چپ بزرگ‌تر و از زیردرخت راست کوچک‌تر است. "
    "پیمایش میان‌ترتیب خروجی مرتب می‌دهد.\n"
    "مرتب‌سازی ادغامی از مرتبه n log n است و پایدار محسوب می‌شود. "
    "مرتب‌سازی حبابی از مرتبه درجه دوم است و برای داده بزرگ مناسب نیست.\n"
    "پشته ساختاری با سیاست آخرین‌ورودی-اولین‌خروجی است. "
    "عمل push برای افزودن و عمل pop برای حذف از بالای پشته است. "
    "روبیسکو آنزیمی است که تثبیت کربن را در چرخه کالوین انجام می‌دهد."
)


def provider():
    return ai_service.get_provider()


def test_content_word_filter_rejects_verbs_and_keeps_terms():
    assert not text_utils.is_content_word(text_utils.normalize("می‌گذارد"))
    assert not text_utils.is_content_word(text_utils.normalize("نمی‌شود"))
    assert not text_utils.is_content_word(text_utils.normalize("است"))
    for word in ("صف", "پشته", "روبیسکو", "LIFO", "مرتب‌سازی"):
        assert text_utils.is_content_word(text_utils.normalize(word)), word


def test_summary_covers_all_parts_of_the_document():
    content = provider().complete(ai_service.TASK_SUMMARY, "", f"[LEVEL]\nmedium\n[CONTEXT]\n{NOTE}")
    bullets = [line for line in content.splitlines() if line.startswith("- ")]
    assert len(bullets) >= 4
    joined = text_utils.normalize(" ".join(bullets))
    for topic in ("صف", "درخت", "مرتب‌سازی", "پشته"):
        assert text_utils.normalize(topic) in joined, f"موضوع «{topic}» در خلاصه نیامده است"
    assert "> حالت دمو" in content


def test_summary_length_follows_level():
    short = provider().complete(ai_service.TASK_SUMMARY, "", f"[LEVEL]\nshort\n[CONTEXT]\n{NOTE}")
    detailed = provider().complete(ai_service.TASK_SUMMARY, "", f"[LEVEL]\ndetailed\n[CONTEXT]\n{NOTE}")
    short_count = len([l for l in short.splitlines() if l.startswith("- ")])
    detailed_count = len([l for l in detailed.splitlines() if l.startswith("- ")])
    assert short_count < detailed_count


def test_flashcards_use_concepts_not_verb_fragments():
    cards = json.loads(
        provider().complete(ai_service.TASK_FLASHCARDS, "", f"[COUNT]\n6\n[CONTEXT]\n{NOTE}")
    )["flashcards"]
    assert len(cards) >= 4
    fronts = text_utils.normalize(" ".join(card["front"] for card in cards))
    for bad in ("می‌گذارد", "می‌شود", "است»"):
        assert bad not in fronts
    assert any(" چیست؟" in card["front"] for card in cards)
    for card in cards:
        assert len(card["back"]) >= 20


def test_quiz_questions_are_answerable_and_distinct():
    data = json.loads(
        provider().complete(ai_service.TASK_QUIZ, "", f"[COUNT]\n5\n[DIFFICULTY]\nmedium\n[CONTEXT]\n{NOTE}")
    )
    questions = data["questions"]
    assert len(questions) == 5
    seen: set[str] = set()
    for item in questions:
        assert len(item["options"]) == 4
        assert len(set(item["options"])) == 4
        assert 0 <= item["correct_index"] <= 3
        assert item["question"] not in seen
        seen.add(item["question"])
        correct = item["options"][item["correct_index"]]
        assert correct.strip()
        assert len(item["options"]) == len(set(o.strip() for o in item["options"]))


def test_quiz_uses_cloze_or_definition_phrasing():
    data = json.loads(
        provider().complete(ai_service.TASK_QUIZ, "", f"[COUNT]\n4\n[CONTEXT]\n{NOTE}")
    )
    questions = [item["question"] for item in data["questions"]]
    assert any("تعریف" in q or "جای خالی" in q for q in questions)


def test_definitions_are_extracted_for_persian_copula_sentences():
    mock = ai_service.MockProvider()
    sentences = text_utils.split_sentences(mock._context_of(f"[CONTEXT]\n{NOTE}"))
    terms = {term for term, _, _ in mock._definitions(sentences)}
    assert "صف" in terms
    assert "روبیسکو" in terms
