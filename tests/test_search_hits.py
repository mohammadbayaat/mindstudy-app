import re

import pymupdf
import pytest

PAGES = [
    (
        "هوش مصنوعی شاخه‌ای از علوم رایانه است که سامانه‌های هوشمند می‌سازد. "
        "یادگیری ماشین و شبکه‌های عصبی عمیق موتور محرک هوش مصنوعی نوین هستند و "
        "به سامانه‌های رایانه‌ای توان یادگیری از داده را می‌دهند. "
        "بینایی ماشین و پردازش زبان طبیعی از کاربردهای پرکاربرد آن هستند."
    ),
    (
        "ساختمان داده روشی برای ذخیره و سازماندهی داده‌ها در حافظه است. "
        "پشته ساختاری با سیاست آخرین‌ورودی-اولین‌خروجی است و در ارزیابی عبارت ریاضی به کار می‌رود."
    ),
    (
        "یادگیری ماشین با داده‌های برچسب‌دار نمونه‌های آموزشی را می‌بیند و الگو می‌آموزد. "
        "شبکه‌های عصبی کانولوشنی در پردازش تصویر و شبکه‌های بازگشتی در پردازش زبان کاربرد دارند."
    ),
]

TERM = "یادگیری ماشین"


def make_pdf(path):
    doc = pymupdf.open()
    for text in PAGES:
        page = doc.new_page()
        page.insert_htmlbox(
            pymupdf.Rect(50, 50, 545, 790),
            f"<p>{text}</p>",
            css=(
                "@font-face {font-family: v; src: url(Vazirmatn-Medium.ttf);} "
                "body{font-family:v; direction:rtl; text-align:right; font-size:12pt;}"
            ),
            archive=pymupdf.Archive("assets"),
        )
    doc.save(path)
    doc.close()
    return path


def upload(client, path, title="جزوه هوش مصنوعی"):
    with open(path, "rb") as handle:
        response = client.post(
            "/notes/upload",
            files={"file": (path.name, handle, "application/pdf")},
            data={"title": title},
            follow_redirects=False,
        )
    return int(re.search(r"doc_id=(\d+)", response.headers["location"]).group(1))


def seed_chunks(client, doc_id):
    from sqlalchemy import delete

    from database import SessionLocal
    from models import DocumentChunk

    with SessionLocal() as db:
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc_id))
        for number, text in enumerate(PAGES, start=1):
            db.add(DocumentChunk(document_id=doc_id, page_number=number, char_start=0, content=text))
        db.commit()


def test_snippet_starts_at_sentence_and_keeps_term():
    from services.text_utils import snippet

    text = "[صفحه 3] جمله اول کوتاه است. یادگیری ماشین شاخه‌ای از هوش مصنوعی است که از داده یاد می‌گیرد. جمله سوم."
    result = snippet(text, "یادگیری ماشین")
    assert TERM in result
    assert result.strip("…").endswith(".")
    assert result.strip("…") in text
    assert "صفحه" not in result


def test_snippet_clips_long_sentences_at_word_boundary():
    from services.text_utils import snippet

    text = " ".join(["واژه"] * 80) + " یادگیری ماشین " + " ".join(["داده"] * 80) + "."
    result = snippet(text, "یادگیری ماشین", max_len=120)
    assert TERM in result
    inner = result.strip("…")
    assert all(word in {"واژه", "داده", "یادگیری", "ماشین"} for word in inner.split())
    assert len(inner) <= 130


def test_highlight_parts_marks_every_occurrence():
    from services.text_utils import highlight_parts

    parts = highlight_parts("یادگیری ماشین و یادگیری ماشین", TERM)
    assert [part["t"] for part in parts if part["m"]] == [TERM, TERM]


def test_find_spans_is_zwnj_tolerant():
    from services.text_utils import find_spans

    assert find_spans("شبکه‌های عصبی عمیق", "شبکه های عصبی")
    assert find_spans("شبکه های عصبی عمیق", "شبکه‌های عصبی")


def test_content_search_one_hit_per_page_with_snippet(auth_client, tmp_path):
    seed_chunks(auth_client, upload(auth_client, make_pdf(tmp_path / "ai.pdf")))

    page = auth_client.get("/notes", params={"q": TERM})
    assert page.status_code == 200
    html = page.text

    assert "یافته‌ها در متن جزوه‌ها (۲)" in html
    assert "فهرست جزوه‌ها (۱)" in html
    assert html.count('class="hit"') == 2
    assert html.count("<mark>") >= 2

    snippets = re.findall(r"<p>(.*?)</p>", html.split('class="hit"', 1)[1], re.S)
    for snippet in snippets[:2]:
        clean = re.sub(r"<[^>]+>", "", snippet)
        assert clean.strip("…").endswith((".", "…"))
        assert "…" in clean or clean.endswith(".")


def test_hit_link_opens_the_matching_page(auth_client, tmp_path):
    seed_chunks(auth_client, upload(auth_client, make_pdf(tmp_path / "ai.pdf")))

    listing = auth_client.get("/notes", params={"q": TERM})
    href = re.search(r'class="hit" href="([^"]+)"', listing.text).group(1)
    assert "doc_id=" in href and "chunk=" in href and "#chunk-" in href
    assert "q=" in href

    target = href.split("#")[0].replace("&amp;", "&")
    detail = auth_client.get(target)
    assert detail.status_code == 200
    assert "این همان جایی است" in detail.text
    assert "<mark>" + TERM + "</mark>" in detail.text
    assert "chunk is-hit" in detail.text.replace('"', "")


def test_search_ignores_zwnj_difference(auth_client, tmp_path):
    seed_chunks(auth_client, upload(auth_client, make_pdf(tmp_path / "ai.pdf")))

    page = auth_client.get("/notes", params={"q": "شبکه های عصبی"})
    assert page.status_code == 200
    assert "یافته‌ها در متن جزوه‌ها" in page.text
    assert "<mark>شبکه" in page.text


def test_search_without_match_reports_nothing(auth_client, tmp_path):
    seed_chunks(auth_client, upload(auth_client, make_pdf(tmp_path / "ai.pdf")))
    page = auth_client.get("/notes", params={"q": "کوانتوم"})
    assert "یافته‌ها در متن جزوه‌ها" not in page.text
    assert "هیچ متنی داخل جزوه‌ها" in page.text
