import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models import Document, DocumentChunk, User
from security import get_current_user
from services import embedding_service, pdf_service, text_utils
from templates_env import templates

router = APIRouter(prefix="/notes", tags=["documents"])

UPLOAD_ERRORS = {
    "invalid_type": "فقط فایل PDF مجاز است.",
    "too_large": f"حجم فایل باید کمتر از {settings.max_upload_mb} مگابایت باشد.",
    "pdf": "پردازش فایل ناموفق بود. فایل ممکن است خراب، رمزدار یا اسکن‌شده باشد.",
    "empty": "نام فایل خالی است.",
}

@router.get("", response_class=HTMLResponse)
def notes_page(
    request: Request,
    q: str = Query("", max_length=100),
    doc_id: int | None = Query(None),
    chunk: int | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    content_hits = search_in_content(db, user, q) if q.strip() else []

    stmt = select(Document).where(Document.owner_id == user.id)
    if q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(Document.title.ilike(pattern), Document.original_filename.ilike(pattern)))
    documents = list(db.scalars(stmt.order_by(Document.created_at.desc())).all())
    if q.strip() and content_hits and not documents:
        documents = list(
            db.scalars(
                select(Document).where(Document.owner_id == user.id).order_by(Document.created_at.desc())
            ).all()
        )

    selected = None
    chunks: list[DocumentChunk] = []
    if doc_id is not None:
        selected = db.scalars(
            select(Document).where(Document.id == doc_id, Document.owner_id == user.id)
        ).first()
        if selected:
            chunks = list(
                db.scalars(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_id == selected.id)
                    .order_by(DocumentChunk.id)
                    .limit(6)
                ).all()
            )
            if chunk is not None:
                target = db.scalars(
                    select(DocumentChunk).where(
                        DocumentChunk.id == chunk, DocumentChunk.document_id == selected.id
                    )
                ).first()
                if target is not None:
                    chunks = [target] + [c for c in chunks if c.id != target.id]

    if selected is not None and all(doc.id != selected.id for doc in documents):
        documents = [selected] + list(documents)

    return templates.TemplateResponse(
        request,
        "notes.html",
        {
            "user": user,
            "active": "notes",
            "documents": documents,
            "query": q,
            "selected": selected,
            "chunks": chunks,
            "error": UPLOAD_ERRORS.get(request.query_params.get("error", "")),
            "uploaded": request.query_params.get("uploaded") == "1",
            "partial": request.query_params.get("partial") == "1",
            "content_hits": content_hits,
            "embedding": embedding_service.status(),
            "indexed": request.query_params.get("indexed"),
        },
    )

def search_in_content(db: Session, user: User, term: str, limit: int = 8) -> list[dict]:
    term = term.strip()
    words = [word for word in term.split() if word]
    if not words:
        return []
    loose = "%" + "%".join(words) + "%"
    rows = db.execute(
        select(DocumentChunk, Document)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(Document.owner_id == user.id, DocumentChunk.content.ilike(loose))
        .order_by(Document.id, DocumentChunk.id)
        .limit(200)
    ).all()

    pages: dict[tuple[int, int], dict] = {}
    for row_chunk, document in rows:
        key = (document.id, row_chunk.page_number)
        occurrences = len(text_utils.find_spans(row_chunk.content, term))
        if not occurrences:
            continue
        entry = pages.get(key)
        if entry is None:
            pages[key] = {
                "document": document,
                "page": row_chunk.page_number,
                "chunk_id": row_chunk.id,
                "snippet": text_utils.snippet(row_chunk.content, term),
                "count": occurrences,
            }
            continue
        entry["count"] += occurrences
        if not text_utils.find_spans(entry["snippet"], term):
            entry["snippet"] = text_utils.snippet(row_chunk.content, term)
            entry["chunk_id"] = row_chunk.id

    return list(pages.values())[:limit]

@router.post("/upload")
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form(""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    filename = (file.filename or "").strip()
    if not filename:
        return RedirectResponse("/notes?error=empty", status_code=status.HTTP_303_SEE_OTHER)
    if Path(filename).suffix.lower() != ".pdf":
        return RedirectResponse("/notes?error=invalid_type", status_code=status.HTTP_303_SEE_OTHER)

    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        return RedirectResponse("/notes?error=too_large", status_code=status.HTTP_303_SEE_OTHER)
    if not data:
        return RedirectResponse("/notes?error=pdf", status_code=status.HTTP_303_SEE_OTHER)

    stored_filename = f"{uuid.uuid4().hex}.pdf"
    path = pdf_service.save_upload(data, stored_filename)

    try:
        info = pdf_service.analyze_pdf(path)
    except pdf_service.PDFError:
        pdf_service.delete_file(stored_filename)
        return RedirectResponse("/notes?error=pdf", status_code=status.HTTP_303_SEE_OTHER)
    except Exception:
        pdf_service.delete_file(stored_filename)
        return RedirectResponse("/notes?error=pdf", status_code=status.HTTP_303_SEE_OTHER)

    document = Document(
        owner_id=user.id,
        title=(title.strip() or Path(filename).stem)[:255],
        original_filename=filename[:255],
        stored_filename=stored_filename,
        page_count=info["page_count"],
        char_count=info["char_count"],
    )
    db.add(document)
    db.flush()

    for chunk in pdf_service.chunk_pages(info["pages"]):
        db.add(DocumentChunk(document_id=document.id, **chunk))

    db.commit()

    background_tasks.add_task(embedding_service.index_document_safe, document.id)

    partial = "&partial=1" if info.get("partial") else ""
    return RedirectResponse(
        f"/notes?uploaded=1&doc_id={document.id}{partial}", status_code=status.HTTP_303_SEE_OTHER
    )

@router.post("/{doc_id}/reindex")
def reindex_document(
    doc_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    document = db.scalars(
        select(Document).where(Document.id == doc_id, Document.owner_id == user.id)
    ).first()
    if document is None:
        raise HTTPException(status_code=404, detail="سند پیدا نشد.")

    if not embedding_service.is_enabled():
        return RedirectResponse(
            f"/notes?doc_id={doc_id}&indexed=off", status_code=status.HTTP_303_SEE_OTHER
        )
    count = embedding_service.index_document(db, document.id)
    return RedirectResponse(
        f"/notes?doc_id={doc_id}&indexed={count}", status_code=status.HTTP_303_SEE_OTHER
    )

@router.post("/{doc_id}/delete")
def delete_document(
    doc_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    document = db.scalars(
        select(Document).where(Document.id == doc_id, Document.owner_id == user.id)
    ).first()
    if document is None:
        raise HTTPException(status_code=404, detail="سند پیدا نشد.")

    pdf_service.delete_file(document.stored_filename)
    db.delete(document)
    db.commit()
    return RedirectResponse("/notes?deleted=1", status_code=status.HTTP_303_SEE_OTHER)
