from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import settings
from models import ChunkEmbedding, Document, DocumentChunk
from services import embedding_service, pdf_service

log = logging.getLogger("mindstudy.repair")

def reextract_document(db: Session, document_id: int) -> dict:
    document = db.get(Document, document_id)
    if document is None:
        return {"document_id": document_id, "status": "missing", "chunks": 0}

    path = Path(settings.upload_dir) / document.stored_filename
    if not path.exists():
        log.warning("فایل جزوه %s پیدا نشد: %s", document_id, path)
        return {"document_id": document_id, "status": "missing", "chunks": 0}

    try:
        pages = pdf_service.extract_pages(path)
    except pdf_service.PDFError:
        return {"document_id": document_id, "status": "empty", "chunks": 0}

    chunks = pdf_service.chunk_pages(pages)
    if not chunks:
        return {"document_id": document_id, "status": "empty", "chunks": 0}

    old_ids = list(
        db.scalars(select(DocumentChunk.id).where(DocumentChunk.document_id == document_id)).all()
    )
    if old_ids:
        db.query(ChunkEmbedding).filter(ChunkEmbedding.chunk_id.in_(old_ids)).delete(
            synchronize_session=False
        )
        db.query(DocumentChunk).filter(DocumentChunk.document_id == document_id).delete(
            synchronize_session=False
        )

    for chunk in chunks:
        db.add(DocumentChunk(document_id=document_id, **chunk))

    document.page_count = len(pages)
    document.char_count = sum(len(text) for _page, text in pages)
    db.commit()

    indexed = embedding_service.index_document(db, document_id)
    log.info("بازاستخراج جزوه %s: %s بخش، %s بخش بردارگیری‌شده", document_id, len(chunks), indexed)
    return {
        "document_id": document_id,
        "status": "ok",
        "chunks": len(chunks),
        "indexed": indexed,
    }

def reextract_all(db: Session, document_ids: list[int] | None = None) -> list[dict]:
    if document_ids:
        targets = document_ids
    else:
        targets = list(db.scalars(select(Document.id).order_by(Document.id)).all())
    return [reextract_document(db, document_id) for document_id in targets]

if __name__ == "__main__":  # pragma: no cover
    import sys

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    from database import SessionLocal, init_db

    init_db()
    wanted = [int(arg) for arg in sys.argv[1:] if arg.isdigit()] or None
    with SessionLocal() as session:
        results = reextract_all(session, wanted)

    ok = sum(1 for r in results if r["status"] == "ok")
    print(f"جزوه‌های بازاستخراج‌شده: {ok} از {len(results)}")
    for result in results:
        print(
            f"  سند {result['document_id']}: {result['status']}"
            f" | بخش‌ها: {result.get('chunks', 0)}"
            f" | بردارها: {result.get('indexed', 0)}"
        )
