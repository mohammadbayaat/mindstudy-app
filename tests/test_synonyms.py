import pytest
from sqlalchemy import select

from config import settings
from database import SessionLocal
from models import Document, DocumentChunk, User
from services import rag_service, synonyms

QUEUE = "صف با سیاست اولین‌ورودی-اولین‌خروجی کار می‌کند و در زمان‌بندی پردازش استفاده می‌شود."
TREE = "درخت دودویی ساختاری سلسله‌مراتبی دارد که هر گره آن دو فرزند دارد."
SORT = "مرتب‌سازی ادغامی از مرتبه n log n است و برای چیدن داده‌ها به کار می‌رود."

def make_document(contents=(QUEUE, TREE, SORT)) -> int:
    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.username == "sara")).first()
        assert user is not None
        document = Document(
            owner_id=user.id,
            title="جزوه ساختمان داده",
            original_filename="ds.pdf",
            stored_filename=f"syn-{len(contents)}.pdf",
            page_count=len(contents),
            char_count=sum(len(c) for c in contents),
        )
        db.add(document)
        db.flush()
        for index, content in enumerate(contents, start=1):
            db.add(DocumentChunk(document_id=document.id, page_number=index, content=content))
        db.commit()
        return document.id

def test_expansion_is_bidirectional():
    assert "نوبت" in synonyms.expand("صف")
    assert "صف" in synonyms.expand("نوبت")
    assert "مرتب‌سازی" in synonyms.expand("چیدن")
    assert "چیدن" in synonyms.expand("مرتب‌سازی")

def test_expansion_of_unknown_word_is_empty():
    assert synonyms.expand("زیگزاگ") == {}
    assert synonyms.expand("") == {}

def test_expansion_handles_zwnj_and_plural_suffix():
    assert "نوبت" in synonyms.expand("صف‌های")
    assert "نوبت" in synonyms.expand("صفهای")

def test_synonym_weight_is_below_exact_word():
    weights = synonyms.expand("صف")
    assert weights and all(0 < w < 1 for w in weights.values())
    assert synonyms.SYNONYM_WEIGHT == pytest.approx(0.8)

def test_phrase_expansion():
    _, terms = synonyms.expand_query("چیدن داده‌ها با چه الگوریتمی؟")
    assert "مرتب‌سازی" in terms
    _, terms2 = synonyms.expand_query("نوبت‌دهی به کارها")
    assert "صف" in terms2

def test_expand_query_does_not_duplicate_own_tokens():
    tokens, terms = synonyms.expand_query("صف و نوبت")
    assert tokens
    lowered = {t.replace("\u200c", "") for t in tokens}
    assert all(term.replace("\u200c", "") not in lowered for term in terms)

def test_retrieval_finds_queue_chunk_through_synonym(auth_client):
    doc_id = make_document()
    with SessionLocal() as db:
        assert rag_service.retrieve(db, doc_id, "نوبت‌دهی کارها چطور است؟"), "بسط مترادف باید کار کند"
        chunks = rag_service.retrieve(db, doc_id, "نوبت‌دهی کارها چطور است؟")
        assert chunks[0].content == QUEUE

def test_synonym_can_be_disabled(auth_client, monkeypatch):
    doc_id = make_document()
    monkeypatch.setattr(settings, "synonym_expansion", False)
    with SessionLocal() as db:
        assert rag_service.retrieve(db, doc_id, "نوبت‌دهی کارها چطور است؟") == []

def test_exact_word_scores_higher_than_synonym(auth_client, monkeypatch):
    doc_id = make_document()
    with SessionLocal() as db:
        exact = rag_service.retrieve(db, doc_id, "صف چیست؟")
        via_synonym = rag_service.retrieve(db, doc_id, "نوبت چیست؟")
        assert exact and via_synonym
        assert exact[0].score > via_synonym[0].score

def test_expansion_does_not_add_noise(auth_client):
    doc_id = make_document()
    with SessionLocal() as db:
        for question in ("پایتخت استرالیا کجاست؟", "دستور پخت قرمه سبزی چیست؟", "قیمت نفت امروز چند است؟"):
            chunks = rag_service.retrieve_hybrid(db, doc_id, question)
            assert rag_service.is_grounded(chunks) is False, question

def test_hybrid_grounds_paraphrase_question(auth_client):
    doc_id = make_document()
    with SessionLocal() as db:
        chunks = rag_service.retrieve_hybrid(db, doc_id, "نوبت‌دهی به کارها چطور انجام می‌شود؟")
        assert rag_service.is_grounded(chunks) is True
        assert chunks[0].content == QUEUE

def test_mock_answer_quotes_queue_sentence(auth_client):
    doc_id = make_document()
    body = auth_client.post(
        "/api/assistant/ask",
        json={"document_id": doc_id, "question": "نوبت‌دهی کارها چطور است؟"},
    ).json()
    assert body["grounded"] is True
    assert "صف" in body["answer"]
    assert body["sources"] == [1]

def test_expanded_terms_are_empty_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, "synonym_expansion", False)
    assert rag_service.expanded_terms("نوبت‌دهی کارها چطور است؟") == []

def test_expanded_terms_excludes_phrases():
    terms = rag_service.expanded_terms("چیدن داده‌ها با چه الگوریتمی؟")
    assert terms and all(" " not in term and len(term) > 2 for term in terms)
    assert len(terms) <= 6
