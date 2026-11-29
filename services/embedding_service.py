from __future__ import annotations

import array
import hashlib
import logging
import math
import os
import re
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import settings
from models import ChunkEmbedding, Document, DocumentChunk
from services import text_utils

log = logging.getLogger("mindstudy.embeddings")

BATCH_SIZE = 16
MAX_CHARS = 1200
MIN_COSINE_FALLBACK = 0.24

class EmbeddingError(Exception):
    pass

class Embedder(Protocol):
    name: str
    model: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...

class _HashEmbedder:

    name = "hash"
    model = "hash-char3-256"
    dim = 256

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dim
            clean = re.sub(r"\s+", " ", text_utils.normalize(text or "")).strip()
            for i in range(len(clean) - 2):
                gram = clean[i : i + 3]
                digest = hashlib.md5(gram.encode("utf-8")).digest()
                index = int.from_bytes(digest[:4], "big") % self.dim
                sign = 1.0 if digest[4] % 2 == 0 else -1.0
                vec[index] += sign
            out.append(_l2_normalize(vec))
        return out

class _LocalEmbedder:

    name = "local"

    def __init__(self, model: str) -> None:
        self.model = model
        self._model = None
        self._dim: int | None = None

    def _load(self):
        if self._model is not None:
            return self._model
        try:
            from fastembed import TextEmbedding
        except ImportError as exc:
            raise EmbeddingError(
                "fastembed نصب نیست. اجرا کنید: pip install fastembed "
                "(یا EMBEDDING_PROVIDER=none بگذارید)"
            ) from exc

        os.environ.setdefault("OMP_NUM_THREADS", "1")
        try:
            self._model = TextEmbedding(model_name=self.model)
        except Exception as exc:
            raise EmbeddingError(f"بارگذاری مدل محلی ناموفق بود: {exc}") from exc
        return self._model

    def _prefix(self, text: str, kind: str) -> str:
        if "e5" in self.model.lower():
            return f"{kind}: {text}"
        return text

    def embed(self, texts: list[str]) -> list[list[float]]:
        model = self._load()
        prepared = [self._prefix(t, "passage") for t in texts]
        try:
            vectors = [list(map(float, v)) for v in model.embed(prepared, batch_size=BATCH_SIZE)]
        except Exception as exc:  # noqa: BLE001
            raise EmbeddingError(f"خطا در تولید بردار محلی: {exc}") from exc
        return [_l2_normalize(v) for v in vectors]

    def embed_query(self, text: str) -> list[float]:
        model = self._load()
        prepared = self._prefix(text, "query")
        try:
            vectors = [list(map(float, v)) for v in model.query_embed(prepared)]
        except Exception:
            vectors = [list(map(float, v)) for v in model.embed([prepared])]
        return _l2_normalize(vectors[0])

class _GeminiEmbedder:

    name = "gemini"

    def __init__(self, model: str) -> None:
        self.model = model or "text-embedding-004"

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not settings.ai_api_key:
            raise EmbeddingError("برای embedding گوگل، AI_API_KEY را در .env بگذارید.")
        try:
            from google import genai  # noqa: PLC0415
        except ImportError as exc:  # pragma: no cover
            raise EmbeddingError("بسته google-genai نصب نیست (pip install google-genai).") from exc

        client = genai.Client(api_key=settings.ai_api_key)
        out: list[list[float]] = []
        for text in texts:
            try:
                result = client.models.embed_content(model=self.model, contents=text)
                out.append(_l2_normalize(list(result.embeddings[0].values)))
            except Exception as exc:  # noqa: BLE001
                raise EmbeddingError(f"خطای embedding گوگل: {exc}") from exc
        return out

class _OpenAICompatEmbedder:

    name = "openai_compat"

    def __init__(self, model: str) -> None:
        self.model = model or "text-embedding-3-small"

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not settings.ai_api_key:
            raise EmbeddingError("برای embedding، AI_API_KEY را در .env بگذارید.")
        try:
            import httpx  # noqa: PLC0415
        except ImportError as exc:  # pragma: no cover
            raise EmbeddingError("بسته httpx نصب نیست (pip install httpx).") from exc

        url = settings.ai_base_url.rstrip("/") + "/embeddings"
        try:
            with httpx.Client(timeout=settings.ai_timeout_seconds) as client:
                response = client.post(
                    url,
                    headers={"Authorization": f"Bearer {settings.ai_api_key}"},
                    json={"model": self.model, "input": texts},
                )
                response.raise_for_status()
                data = response.json()
        except Exception as exc:  # noqa: BLE001
            raise EmbeddingError(f"خطای سرویس embedding: {exc}") from exc

        rows = sorted(data.get("data", []), key=lambda r: r.get("index", 0))
        if len(rows) != len(texts):
            raise EmbeddingError("پاسخ سرویس embedding تعداد بردار درست نداشت.")
        return [_l2_normalize([float(x) for x in row["embedding"]]) for row in rows]

def _l2_normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector))
    if norm == 0:
        return vector
    return [x / norm for x in vector]

def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=True))

def _to_blob(vector: list[float]) -> bytes:
    return array.array("f", vector).tobytes()

def _from_blob(blob: bytes) -> list[float]:
    arr = array.array("f")
    arr.frombytes(blob)
    return list(arr)

_EMBEDDER_CACHE: dict[tuple[str, str], Embedder] = {}

def get_embedder() -> Embedder | None:
    provider = (settings.embedding_provider or "none").strip().lower()
    if provider in {"", "none", "off", "disabled"}:
        return None

    key = (provider, settings.embedding_model)
    if key in _EMBEDDER_CACHE:
        return _EMBEDDER_CACHE[key]

    if provider == "local":
        embedder: Embedder = _LocalEmbedder(settings.embedding_model)
    elif provider == "gemini":
        embedder = _GeminiEmbedder(settings.embedding_model)
    elif provider == "openai_compat":
        embedder = _OpenAICompatEmbedder(settings.embedding_model)
    elif provider == "hash":
        embedder = _HashEmbedder()
    else:
        log.warning("EMBEDDING_PROVIDER ناشناخته: %s (خاموش در نظر گرفته شد)", provider)
        return None

    _EMBEDDER_CACHE[key] = embedder
    return embedder

def reset_cache() -> None:
    _EMBEDDER_CACHE.clear()

def is_enabled() -> bool:
    return get_embedder() is not None

def current_model() -> str:
    embedder = get_embedder()
    return embedder.model if embedder else ""

def status() -> dict:
    embedder = get_embedder()
    return {
        "enabled": embedder is not None,
        "provider": embedder.name if embedder else "none",
        "model": embedder.model if embedder else "",
        "min_cosine": settings.embedding_min_cosine,
    }

@dataclass
class SemanticHit:
    page_number: int
    content: str
    score: float
    chunk_id: int = 0
    sentence: str = ""

def segments_of(content: str) -> list[str]:
    sentences = text_utils.split_sentences(content)
    if len(sentences) <= 1:
        return [content.strip() or content]
    merged: list[str] = []
    buffer = ""
    for sentence in sentences:
        buffer = f"{buffer} {sentence}".strip()
        if len(buffer) >= 60:
            merged.append(buffer)
            buffer = ""
    if buffer:
        if merged and len(buffer) < 60:
            merged[-1] = f"{merged[-1]} {buffer}"
        else:
            merged.append(buffer)
    return merged or [content]

def embed_texts(texts: list[str]) -> list[list[float]]:
    embedder = get_embedder()
    if embedder is None:
        return []
    clean = [(t or "")[:MAX_CHARS] for t in texts]
    vectors: list[list[float]] = []
    for start in range(0, len(clean), BATCH_SIZE):
        vectors.extend(embedder.embed(clean[start : start + BATCH_SIZE]))
    return vectors

def index_document(db: Session, document_id: int, force: bool = False) -> int:
    embedder = get_embedder()
    if embedder is None:
        return 0

    model = embedder.model
    chunks = db.scalars(
        select(DocumentChunk).where(DocumentChunk.document_id == document_id).order_by(DocumentChunk.id)
    ).all()
    if not chunks:
        return 0

    if force:
        db.query(ChunkEmbedding).filter(ChunkEmbedding.chunk_id.in_([c.id for c in chunks])).delete(
            synchronize_session=False
        )
        db.commit()

    existing = set(
        db.scalars(select(ChunkEmbedding.chunk_id).where(ChunkEmbedding.model == model)).all()
    )
    todo = [c for c in chunks if c.id not in existing]
    if not todo:
        return 0

    pairs: list[tuple[int, int, str]] = []
    for chunk in todo:
        for index, sentence in enumerate(segments_of(chunk.content)):
            pairs.append((chunk.id, index, sentence))

    try:
        vectors = embed_texts([text for _, _, text in pairs])
    except EmbeddingError as exc:
        log.warning("ایندکس برداری سند %s انجام نشد: %s", document_id, exc)
        return 0

    dim = len(vectors[0]) if vectors else 0
    for (chunk_id, segment, _), vector in zip(pairs, vectors, strict=True):
        db.add(
            ChunkEmbedding(
                chunk_id=chunk_id, model=model, segment=segment, dim=dim, vector=_to_blob(vector)
            )
        )
    db.commit()
    log.info(
        "ایندکس برداری سند %s: %s chunk / %s جمله با مدل %s",
        document_id,
        len(todo),
        len(pairs),
        model,
    )
    return len(todo)

def index_document_safe(document_id: int) -> int:
    from database import SessionLocal

    if not is_enabled():
        return 0
    db = SessionLocal()
    try:
        return index_document(db, document_id)
    except Exception as exc:
        log.warning("ایندکس برداری سند %s ناموفق: %s", document_id, exc)
        db.rollback()
        return 0
    finally:
        db.close()

def search(db: Session, document_id: int, query: str, top_k: int = 4) -> list[SemanticHit]:
    embedder = get_embedder()
    if embedder is None or not query.strip():
        return []
    model = embedder.model

    try:
        if isinstance(embedder, _LocalEmbedder):
            query_vector = embedder.embed_query(query)
        else:
            vectors = embedder.embed([query])
            if not vectors:
                return []
            query_vector = vectors[0]
    except EmbeddingError as exc:
        log.warning("جست‌وجوی معنایی ناموفق بود: %s", exc)
        return []

    rows = db.execute(
        select(DocumentChunk, ChunkEmbedding)
        .join(ChunkEmbedding, ChunkEmbedding.chunk_id == DocumentChunk.id)
        .where(DocumentChunk.document_id == document_id, ChunkEmbedding.model == model)
    ).all()

    cached_segments: dict[int, list[str]] = {}
    best: dict[int, SemanticHit] = {}
    for chunk, row in rows:
        score = cosine(query_vector, _from_blob(row.vector))
        if score <= 0:
            continue
        current = best.get(chunk.id)
        if current is None or score > current.score:
            pieces = cached_segments.setdefault(chunk.id, segments_of(chunk.content))
            best[chunk.id] = SemanticHit(
                page_number=chunk.page_number,
                content=chunk.content,
                score=score,
                chunk_id=chunk.id,
                sentence=pieces[row.segment] if row.segment < len(pieces) else "",
            )

    hits = sorted(best.values(), key=lambda h: h.score, reverse=True)
    return hits[:top_k]

def coverage(db: Session) -> dict:
    model = current_model()
    total = db.query(DocumentChunk).count()
    if not model:
        return {"model": "", "chunks": total, "indexed": 0, "percent": 0}
    indexed = (
        db.query(ChunkEmbedding.chunk_id)
        .filter(ChunkEmbedding.model == model)
        .distinct()
        .count()
    )
    percent = round(indexed * 100 / total) if total else 0
    return {"model": model, "chunks": total, "indexed": indexed, "percent": percent}

def _index_all() -> int:
    from database import SessionLocal, init_db

    init_db()
    total = 0
    with SessionLocal() as db:
        for document in db.scalars(select(Document)).all():
            total += index_document(db, document.id)
    return total

if __name__ == "__main__":  # pragma: no cover
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    count = _index_all()
    print(f"تعداد chunk های بردارگیری‌شده: {count}")
