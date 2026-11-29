import pytest
from sqlalchemy import select

from config import settings
from database import SessionLocal
from models import ChunkEmbedding, Document, DocumentChunk, User
from services import embedding_service, rag_service

QUEUE = "صف با سیاست اولین‌ورودی-اولین‌خروجی کار می‌کند و در زمان‌بندی پردازش استفاده می‌شود."
TREE = "درخت دودویی ساختاری سلسله‌مراتبی دارد که هر گره آن دو فرزند دارد."
SORT = "مرتب‌سازی ادغامی از مرتبه n log n است و برای چیدن داده‌ها به کار می‌رود."

class TopicEmbedder:

    name = "fake"
    model = "fake-topic-3"
    AXES = {
        0: ("صف", "نوبت", "پردازش", "خروجی"),
        1: ("درخت", "گره", "فرزند", "سلسله"),
        2: ("مرتب", "چیدن", "الگوریتم", "داده"),
    }

    def embed(self, texts):
        out = []
        for text in texts:
            vector = [0.0, 0.0, 0.0]
            for axis, words in self.AXES.items():
                for word in words:
                    if word in text:
                        vector[axis] += 1.0
            out.append(embedding_service._l2_normalize(vector))
        return out

    def embed_query(self, text):
        return self.embed([text])[0]

@pytest.fixture
def fake_embedder(monkeypatch):
    embedder = TopicEmbedder()
    monkeypatch.setattr(embedding_service, "get_embedder", lambda: embedder)
    monkeypatch.setattr(embedding_service, "_EMBEDDER_CACHE", {})
    monkeypatch.setattr(settings, "embedding_min_cosine", 0.30)
    return embedder

@pytest.fixture
def disabled_embedder(monkeypatch):
    monkeypatch.setattr(embedding_service, "get_embedder", lambda: None)
    return None

def make_document(username="sara", contents=(QUEUE, TREE, SORT)) -> int:
    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.username == username)).first()
        if user is None:
            from security import hash_password

            user = User(
                username=username,
                email=f"{username}@example.com",
                password_hash=hash_password("secret12345"),
            )
            db.add(user)
            db.flush()
        document = Document(
            owner_id=user.id,
            title="جزوه ساختمان داده",
            original_filename="ds.pdf",
            stored_filename=f"{username}-{len(contents)}.pdf",
            page_count=len(contents),
            char_count=sum(len(c) for c in contents),
        )
        db.add(document)
        db.flush()
        for index, content in enumerate(contents, start=1):
            db.add(DocumentChunk(document_id=document.id, page_number=index, content=content))
        db.commit()
        return document.id

def test_hash_embedder_is_deterministic_and_normalized():
    embedder = embedding_service._HashEmbedder()
    first = embedder.embed(["ساختمان داده و الگوریتم"])[0]
    second = embedder.embed(["ساختمان داده و الگوریتم"])[0]
    assert first == second
    assert len(first) == 256
    assert sum(x * x for x in first) == pytest.approx(1.0, abs=1e-6)

def test_cosine_bounds_and_edge_cases():
    assert embedding_service.cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert embedding_service.cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert embedding_service.cosine([], [1.0]) == 0.0
    assert embedding_service.cosine([1.0, 0.0], [1.0]) == 0.0

def test_float32_blob_roundtrip():
    vector = [0.125, -0.5, 0.75, 1.0]
    restored = embedding_service._from_blob(embedding_service._to_blob(vector))
    assert restored == pytest.approx(vector, abs=1e-6)

def test_index_document_creates_rows_and_is_idempotent(auth_client, fake_embedder):
    doc_id = make_document()
    with SessionLocal() as db:
        assert embedding_service.index_document(db, doc_id) == 3
        rows = db.scalars(select(ChunkEmbedding)).all()
        assert {row.chunk_id for row in rows} == {c.id for c in db.scalars(select(DocumentChunk))}
        assert {row.model for row in rows} == {"fake-topic-3"}
        assert {row.dim for row in rows} == {3}
        assert all(len(row.vector) == 12 for row in rows)
        sentence_rows = len(rows)

        assert embedding_service.index_document(db, doc_id) == 0
        assert len(db.scalars(select(ChunkEmbedding)).all()) == sentence_rows

        assert embedding_service.index_document_safe(doc_id) == 0

def test_index_document_disabled_returns_zero(auth_client, disabled_embedder):
    doc_id = make_document()
    with SessionLocal() as db:
        assert embedding_service.index_document(db, doc_id) == 0
        assert db.scalars(select(ChunkEmbedding)).all() == []
        assert embedding_service.coverage(db)["indexed"] == 0

def test_force_reindex_rebuilds_rows(auth_client, fake_embedder):
    doc_id = make_document()
    with SessionLocal() as db:
        embedding_service.index_document(db, doc_id)
        before = len(db.scalars(select(ChunkEmbedding)).all())
        assert embedding_service.index_document(db, doc_id, force=True) == 3
        assert len(db.scalars(select(ChunkEmbedding)).all()) == before

def test_embeddings_are_deleted_with_document(auth_client, fake_embedder):
    doc_id = make_document()
    with SessionLocal() as db:
        embedding_service.index_document(db, doc_id)
        document = db.get(Document, doc_id)
        db.delete(document)
        db.commit()
        assert db.scalars(select(DocumentChunk)).all() == []
        assert db.scalars(select(ChunkEmbedding)).all() == []

def test_keyword_only_search_misses_paraphrase(auth_client, disabled_embedder, monkeypatch):
    monkeypatch.setattr(settings, "synonym_expansion", False)
    doc_id = make_document()
    with SessionLocal() as db:
        assert rag_service.retrieve(db, doc_id, "نوبت‌دهی کارها چطور انجام می‌شود؟") == []
        hybrid = rag_service.retrieve_hybrid(db, doc_id, "نوبت‌دهی کارها چطور انجام می‌شود؟")
        assert hybrid == []
        assert rag_service.is_grounded(hybrid) is False

def test_semantic_search_finds_chunk_without_shared_words(auth_client, fake_embedder):
    doc_id = make_document()
    with SessionLocal() as db:
        embedding_service.index_document(db, doc_id)
        hybrid = rag_service.retrieve_hybrid(db, doc_id, "نوبت‌دهی کارها چطور انجام می‌شود؟")

        assert hybrid, "موتور معنایی باید حداقل یک بخش پیدا کند"
        assert hybrid[0].content == QUEUE
        assert hybrid[0].source in {"vector", "hybrid"}
        assert hybrid[0].vector_score >= 0.30
        assert rag_service.is_grounded(hybrid) is True
        assert rag_service.source_pages(hybrid) == [1]

def test_hybrid_ranking_puts_exact_keyword_match_first(auth_client, fake_embedder):
    doc_id = make_document()
    with SessionLocal() as db:
        embedding_service.index_document(db, doc_id)
        hybrid = rag_service.retrieve_hybrid(db, doc_id, "مرتب‌سازی ادغامی چه مرتبه‌ای دارد؟")
        assert hybrid[0].content == SORT
        assert hybrid[0].score > 0

def test_irrelevant_question_stays_ungrounded(auth_client, fake_embedder):
    doc_id = make_document()
    with SessionLocal() as db:
        embedding_service.index_document(db, doc_id)
        hybrid = rag_service.retrieve_hybrid(db, doc_id, "قیمت نفت امروز چند است؟")
        assert hybrid == []
        assert rag_service.is_grounded(hybrid) is False

def test_below_threshold_vectors_are_filtered(auth_client, fake_embedder, monkeypatch):
    monkeypatch.setattr(settings, "embedding_min_cosine", 0.99)
    doc_id = make_document()
    with SessionLocal() as db:
        embedding_service.index_document(db, doc_id)
        results = rag_service.retrieve_hybrid(db, doc_id, "نوبت کارها و درخت چیست؟")
        assert results
        assert all(c.source == "keyword" and c.vector_score == 0.0 for c in results)

def test_hybrid_matches_keyword_when_no_vectors_exist(auth_client, fake_embedder):
    doc_id = make_document()
    with SessionLocal() as db:
        keyword = rag_service.retrieve(db, doc_id, "درخت دودویی چند فرزند دارد؟")
        hybrid = rag_service.retrieve_hybrid(db, doc_id, "درخت دودویی چند فرزند دارد؟")
        assert [c.content for c in hybrid] == [c.content for c in keyword]
        assert hybrid[0].content == TREE

def test_coverage_reports_percent(auth_client, fake_embedder):
    doc_id = make_document()
    with SessionLocal() as db:
        embedding_service.index_document(db, doc_id)
        stats = embedding_service.coverage(db)
        assert stats["chunks"] == 3
        assert stats["indexed"] == 3
        assert stats["percent"] == 100

def test_chat_api_answers_via_semantic_path(auth_client, fake_embedder):
    doc_id = make_document()
    with SessionLocal() as db:
        embedding_service.index_document(db, doc_id)

    response = auth_client.post(
        "/api/assistant/ask",
        json={"document_id": doc_id, "question": "نوبت‌دهی کارها چطور انجام می‌شود؟"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["grounded"] is True
    assert body["sources"] == [1]
    assert "پیدا نشد" not in body["answer"]

def test_chat_api_says_not_found_when_nothing_matches(auth_client, fake_embedder):
    doc_id = make_document()
    with SessionLocal() as db:
        embedding_service.index_document(db, doc_id)

    response = auth_client.post(
        "/api/assistant/ask",
        json={"document_id": doc_id, "question": "پایتخت استرالیا کجاست؟"},
    )
    assert response.status_code == 200
    assert response.json()["grounded"] is False
    assert "پیدا نشد" in response.json()["answer"]

def test_reindex_endpoint_reports_disabled(auth_client, disabled_embedder):
    doc_id = make_document()
    response = auth_client.post(f"/notes/{doc_id}/reindex", follow_redirects=False)
    assert response.status_code == 303
    assert "indexed=off" in response.headers["location"]

def test_reindex_endpoint_builds_vectors(auth_client, fake_embedder):
    doc_id = make_document()
    response = auth_client.post(f"/notes/{doc_id}/reindex", follow_redirects=False)
    assert response.status_code == 303
    assert "indexed=3" in response.headers["location"]

    with SessionLocal() as db:
        assert len(db.scalars(select(ChunkEmbedding)).all()) == 3

def test_reindex_endpoint_isolates_users(auth_client, fake_embedder):
    other_id = make_document(username="other-user", contents=(TREE,))
    response = auth_client.post(f"/notes/{other_id}/reindex", follow_redirects=False)
    assert response.status_code == 404

def test_health_reports_embedding_status(client, fake_embedder):
    body = client.get("/health").json()
    assert body["embeddings"]["enabled"] is True
    assert body["embeddings"]["model"] == "fake-topic-3"
    assert body["embeddings"]["min_cosine"] == pytest.approx(0.30)

def test_missing_local_model_degrades_to_keyword(auth_client, monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "fastembed", None)
    embedder = embedding_service._LocalEmbedder("sentence-transformers/x")
    with pytest.raises(embedding_service.EmbeddingError):
        embedder.embed(["متن آزمایشی"])

    monkeypatch.setattr(embedding_service, "get_embedder", lambda: embedder)
    doc_id = make_document()
    with SessionLocal() as db:
        assert embedding_service.index_document(db, doc_id) == 0
        assert embedding_service.search(db, doc_id, "درخت چیست؟") == []
        keyword = rag_service.retrieve(db, doc_id, "درخت دودویی چند فرزند دارد؟")
        hybrid = rag_service.retrieve_hybrid(db, doc_id, "درخت دودویی چند فرزند دارد؟")
        assert [c.content for c in hybrid] == [c.content for c in keyword]

def test_health_reports_disabled_when_off(client, disabled_embedder):
    body = client.get("/health").json()
    assert body["embeddings"]["enabled"] is False
    assert body["embeddings"]["provider"] == "none"
