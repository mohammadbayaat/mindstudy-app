import shutil
from pathlib import Path

import pytest

from services import pdf_service

DEMO_PDF = Path(__file__).resolve().parents[1] / "assets" / "demo-note.pdf"

def demo_text() -> str:
    pages = pdf_service.extract_pages(DEMO_PDF)
    return "\n".join(text for _page, text in pages)

def test_polish_spacing_rules():
    assert pdf_service._polish_spacing("است .عمل‌های") == "است. عمل‌های"
    assert pdf_service._polish_spacing("آنpush") == "آن push"
    assert pdf_service._polish_spacing("مرتبهO(n)") == "مرتبه O(n)"
    assert pdf_service._polish_spacing("a  b") == "a b"
    assert pdf_service._polish_spacing("۳.۵") == "۳.۵"

def _chars(*items):
    return [(char, x, 14.0) for char, x in items]

def test_lam_alef_ligature_is_swapped():
    chars = _chars(("ب", 100), ("ا", 96), ("ا", 89), ("ل", 82), ("ی", 75))
    fixed = pdf_service._fix_lam_alef(chars)
    positions = {c: x for c, x, _h in fixed}
    assert positions["ل"] > positions["ا"]

def test_real_alef_lam_is_not_swapped():
    chars = _chars(("ح", 100), ("ا", 96), ("ل", 92), ("ت", 88))
    fixed = pdf_service._fix_lam_alef(chars)
    assert fixed == chars

def test_lam_alef_at_word_start_is_not_swapped():
    chars = _chars((" ", 110), ("ا", 100), ("ل", 88), ("گ", 76))
    assert pdf_service._fix_lam_alef(chars) == chars

def test_rebuild_keeps_latin_line_order():
    chars = [(char, 100 + index * 10, 14.0) for index, char in enumerate("Hello (World)")]
    assert pdf_service._rebuild_line_from_chars(chars) == "Hello (World)"

def test_rebuild_returns_empty_for_blank_input():
    assert pdf_service._rebuild_line_from_chars([]) == ""
    assert pdf_service._rebuild_line_from_chars([(" ", 10.0, 14.0)]) == ""

@pytest.mark.parametrize("probe", ["(LIFO)", "(FIFO)", "O(1)", "O(n)", "بالای", "الگوریتم", "حالت"])
def test_demo_pdf_has_correct_text(probe):
    assert probe in demo_text()

@pytest.mark.parametrize("broken", ["باالی", "LIFO( است", "push (", ")LIFO("])
def test_demo_pdf_has_no_broken_text(broken):
    assert broken not in demo_text()

def test_demo_pdf_latin_words_are_separated():
    text = demo_text()
    assert "آن push" in text
    assert "مرتبه O(1)" in text

def test_mixed_line_keeps_persian_and_latin_together():
    strip_zwnj = lambda text: text.replace("\u200c", "")
    text = strip_zwnj(demo_text())
    for probe in ("سیاست آخرین‌ورودی-اولین‌خروجی (LIFO) است",
                  "سیاست اولین‌ورودی-اولین‌خروجی (FIFO) کار می‌کند"):
        assert strip_zwnj(probe) in text

def test_repair_service_reextracts_document(auth_client, tmp_path, monkeypatch):
    from sqlalchemy import select

    from config import settings
    from database import SessionLocal
    from models import Document, DocumentChunk, User
    from services import repair_service

    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(exist_ok=True)
    stored = "repair-test.pdf"
    shutil.copy(DEMO_PDF, upload_dir / stored)

    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.username == "sara")).first()
        document = Document(
            owner_id=user.id,
            title="جزوه خراب",
            original_filename="demo.pdf",
            stored_filename=stored,
            page_count=1,
            char_count=10,
        )
        db.add(document)
        db.flush()
        db.add(DocumentChunk(document_id=document.id, page_number=1, content="متن خراب قبلی"))
        db.commit()
        doc_id = document.id

    with SessionLocal() as db:
        result = repair_service.reextract_document(db, doc_id)
        assert result["status"] == "ok"
        assert result["chunks"] >= 3

        chunks = db.scalars(
            select(DocumentChunk).where(DocumentChunk.document_id == doc_id)
        ).all()
        joined = "\n".join(chunk.content for chunk in chunks)
        assert "متن خراب قبلی" not in joined
        assert "(LIFO)" in joined and "بالای" in joined

        document = db.get(Document, doc_id)
        assert document.page_count == 3
        assert document.char_count > 1000

def test_repair_service_reports_missing_file(auth_client):
    from sqlalchemy import select

    from database import SessionLocal
    from models import Document, User
    from services import repair_service

    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.username == "sara")).first()
        document = Document(
            owner_id=user.id,
            title="بی‌فایل",
            original_filename="gone.pdf",
            stored_filename="does-not-exist.pdf",
            page_count=1,
            char_count=1,
        )
        db.add(document)
        db.commit()
        doc_id = document.id

    with SessionLocal() as db:
        result = repair_service.reextract_document(db, doc_id)
        assert result["status"] == "missing"
