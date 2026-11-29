import math
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import settings
from models import DocumentChunk
from services import embedding_service, synonyms, text_utils

@dataclass
class RetrievedChunk:
    page_number: int
    content: str
    score: float
    vector_score: float = 0.0
    source: str = "keyword"    # keyword | vector | hybrid

def retrieve(db: Session, document_id: int, query: str, top_k: int = 4) -> list[RetrievedChunk]:
    query_tokens = text_utils.token_set(query)
    if not query_tokens:
        return []

    chunks = db.scalars(
        select(DocumentChunk).where(DocumentChunk.document_id == document_id)
    ).all()
    if not chunks:
        return []

    tokenized = [text_utils.tokenize(c.content) for c in chunks]
    df: dict[str, int] = {}
    for tokens in tokenized:
        for token in set(tokens):
            df[token] = df.get(token, 0) + 1

    vocabulary = set(df)

    def expansions(token: str) -> set[str]:
        if len(token) < 3:
            return set()
        return {word for word in vocabulary if word.startswith(token) and word != token}

    weights: dict[str, float] = {}
    for token in query_tokens:
        weights[token] = 1.0
        for match in expansions(token):
            weights[match] = max(weights.get(match, 0.0), 0.6)

    if settings.synonym_expansion:
        _, synonym_terms = synonyms.expand_query(query)
        for term, weight in synonym_terms.items():
            if term in vocabulary:
                weights[term] = max(weights.get(term, 0.0), weight)

    total = len(chunks)
    scored: list[RetrievedChunk] = []
    for chunk, tokens in zip(chunks, tokenized, strict=True):
        if not tokens:
            continue
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1

        score = 0.0
        for token, weight in weights.items():
            tf = counts.get(token, 0)
            if not tf:
                continue
            idf = math.log((total + 1) / (df.get(token, 0) + 0.5))
            score += weight * (1 + math.log(tf)) * max(idf, 0.15)
        if score > 0:
            scored.append(
                RetrievedChunk(page_number=chunk.page_number, content=chunk.content, score=score)
            )

    scored.sort(key=lambda c: c.score, reverse=True)
    return scored[:top_k]

def retrieve_hybrid(
    db: Session, document_id: int, query: str, top_k: int = 4
) -> list[RetrievedChunk]:
    keyword_hits = retrieve(db, document_id, query, top_k=max(top_k * 2, 8))

    semantic_hits: list[embedding_service.SemanticHit] = []
    try:
        semantic_hits = embedding_service.search(
            db, document_id, query, top_k=max(top_k * 2, 8)
        )
    except embedding_service.EmbeddingError as exc:
        print(f"[rag] جست‌وجوی معنایی رد شد: {exc}")

    semantic_hits = [h for h in semantic_hits if h.score >= settings.embedding_min_cosine]
    if not semantic_hits:
        return keyword_hits[:top_k]

    weight = min(max(settings.embedding_weight, 0.0), 1.0)
    keyword_weight = 1.0 - weight

    max_keyword = max((h.score for h in keyword_hits), default=0.0) or 1.0
    max_vector = max(h.score for h in semantic_hits) or 1.0

    merged: dict[str, RetrievedChunk] = {}
    fused: dict[str, float] = {}

    for hit in keyword_hits:
        merged[hit.content] = RetrievedChunk(
            page_number=hit.page_number, content=hit.content, score=hit.score, source="keyword"
        )
        fused[hit.content] = keyword_weight * (hit.score / max_keyword)

    for hit in semantic_hits:
        share = weight * (hit.score / max_vector)
        current = merged.get(hit.content)
        if current is None:
            merged[hit.content] = RetrievedChunk(
                page_number=hit.page_number,
                content=hit.content,
                score=0.0,
                vector_score=hit.score,
                source="vector",
            )
            fused[hit.content] = share
        else:
            current.vector_score = max(current.vector_score, hit.score)
            current.source = "hybrid" if current.score > 0 else "vector"
            fused[hit.content] += share

    ordered = sorted(merged.values(), key=lambda c: fused[c.content], reverse=True)
    return ordered[:top_k]

def is_grounded(chunks: list[RetrievedChunk], min_score: float = 0.6) -> bool:
    if not chunks:
        return False
    if max(c.score for c in chunks) >= min_score:
        return True
    return max(c.vector_score for c in chunks) >= settings.embedding_min_cosine

def expanded_terms(query: str, limit: int = 6) -> list[str]:
    if not settings.synonym_expansion:
        return []
    _, terms = synonyms.expand_query(query)
    cleaned = [t for t in terms if len(t) > 2 and " " not in t]
    return cleaned[:limit]

def build_context(chunks: list[RetrievedChunk]) -> str:
    parts: list[str] = []
    used = 0
    for chunk in chunks:
        block = f"[صفحه {chunk.page_number}]\n{chunk.content}"
        if used + len(block) > settings.max_context_chars:
            remaining = settings.max_context_chars - used
            if remaining < 200:
                break
            block = block[:remaining]
        parts.append(block)
        used += len(block)
    return "\n\n".join(parts)

def source_pages(chunks: list[RetrievedChunk]) -> list[int]:
    pages: list[int] = []
    for chunk in chunks:
        if chunk.page_number not in pages:
            pages.append(chunk.page_number)
    return sorted(pages)

def sample_document_text(db: Session, document_id: int, budget: int | None = None) -> str:
    budget = budget or settings.max_context_chars
    chunks = db.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.id)
    ).all()
    if not chunks:
        return ""

    full = "\n\n".join(f"[صفحه {c.page_number}]\n{c.content}" for c in chunks)
    if len(full) <= budget:
        return full

    step = max(1, len(chunks) * 900 // budget)
    selected = [c for i, c in enumerate(chunks) if i % step == 0]
    out: list[str] = []
    used = 0
    for chunk in selected:
        block = f"[صفحه {chunk.page_number}]\n{chunk.content}"
        if used + len(block) > budget:
            break
        out.append(block)
        used += len(block)
    return "\n\n".join(out)
