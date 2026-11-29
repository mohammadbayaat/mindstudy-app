from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

BG = RGBColor(0x0B, 0x14, 0x25)
PANEL = RGBColor(0x14, 0x20, 0x3A)
TEXT = RGBColor(0xE8, 0xEE, 0xFF)
MUTED = RGBColor(0x93, 0xA4, 0xC4)
ACCENT = RGBColor(0x63, 0x66, 0xF1)
ACCENT2 = RGBColor(0x22, 0xD3, 0xEE)
FONT = "Tahoma"

W, H = Inches(13.333), Inches(7.5)

def _rtl(paragraph) -> None:
    paragraph.alignment = PP_ALIGN.RIGHT
    pPr = paragraph._p.get_or_add_pPr()
    pPr.set("rtl", "1")

def _cs_font(run, name: str = FONT) -> None:
    rPr = run._r.get_or_add_rPr()
    for tag in ("a:latin", "a:cs", "a:ea"):
        element = rPr.find(qn(tag))
        if element is None:
            from lxml import etree

            element = etree.SubElement(rPr, qn(tag))
        element.set("typeface", name)

def text_box(slide, left, top, width, height, lines, size=16, color=TEXT, bold=False, spacing=6):
    box = slide.shapes.add_textbox(left, top, width, height)
    frame = box.text_frame
    frame.word_wrap = True
    frame.clear()
    if isinstance(lines, str):
        lines = [lines]
    for index, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.space_after = Pt(spacing)
        _rtl(paragraph)
        run = paragraph.add_run()
        run.text = line
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color
        _cs_font(run)
    return box

def panel(slide, left, top, width, height, fill=PANEL):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.color.rgb = RGBColor(0x25, 0x33, 0x52)
    shape.shadow.inherit = False
    shape.adjustments[0] = 0.06
    shape.text_frame.text = ""
    return shape

def new_slide(prs, title, subtitle=None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    background = slide.background
    background.fill.solid()
    background.fill.fore_color.rgb = BG

    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.14), H)
    bar.fill.solid()
    bar.fill.fore_color.rgb = ACCENT
    bar.line.fill.background()

    text_box(slide, Inches(0.6), Inches(0.35), Inches(12), Inches(0.7), title, size=28, bold=True)
    if subtitle:
        text_box(slide, Inches(0.6), Inches(1.0), Inches(12), Inches(0.5), subtitle, size=13, color=MUTED)
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.6), Inches(1.45), Inches(12.1), Emu(11430))
    line.fill.solid()
    line.fill.fore_color.rgb = RGBColor(0x25, 0x33, 0x52)
    line.line.fill.background()
    return slide

def bullets(slide, items, top=Inches(1.75), left=Inches(0.7), width=Inches(12), size=15, gap=Inches(0.52)):
    for index, item in enumerate(items):
        dot = slide.shapes.add_shape(
            MSO_SHAPE.OVAL, left + width - Inches(0.12), top + gap * index + Inches(0.14), Inches(0.11), Inches(0.11)
        )
        dot.fill.solid()
        dot.fill.fore_color.rgb = ACCENT2
        dot.line.fill.background()
        text_box(
            slide,
            left,
            top + gap * index,
            width - Inches(0.3),
            Inches(0.5),
            item,
            size=size,
        )

def table(slide, rows, top=Inches(1.8), width=Inches(12), row_h=Inches(0.62)):
    y = top
    for index, (col1, col2) in enumerate(rows):
        color = ACCENT if index == 0 else PANEL
        shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.7), y, width, row_h - Inches(0.08))
        shape.fill.solid()
        shape.fill.fore_color.rgb = color
        shape.line.color.rgb = RGBColor(0x25, 0x33, 0x52)
        shape.shadow.inherit = False
        shape.adjustments[0] = 0.12
        tf = shape.text_frame
        tf.word_wrap = True
        tf.margin_right = Inches(0.15)
        paragraph = tf.paragraphs[0]
        paragraph.alignment = PP_ALIGN.RIGHT
        _rtl(paragraph)
        for text, bold in ((col1, True), ("  —  ", False), (col2, False)):
            run = paragraph.add_run()
            run.text = text
            run.font.size = Pt(13 if index else 14)
            run.font.bold = bold
            run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF) if index == 0 else TEXT
            _cs_font(run)
        y += row_h

def build() -> Path:
    prs = Presentation()
    prs.core_properties.title = "MindStudy — دستیار هوشمند مطالعه"
    prs.core_properties.author = "MindStudy"
    prs.core_properties.subject = "از PDF جزوه تا خلاصه، پرسش‌وپاسخ، آزمون و مرور"
    prs.slide_width, prs.slide_height = W, H

    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = BG
    block = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.7), Inches(1.5), Inches(12), Inches(4.4))
    block.fill.solid()
    block.fill.fore_color.rgb = PANEL
    block.line.color.rgb = RGBColor(0x2C, 0x3B, 0x5E)
    block.shadow.inherit = False

    logo = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(11.0), Inches(1.85), Inches(1.1), Inches(1.1))
    logo.fill.solid()
    logo.fill.fore_color.rgb = ACCENT
    logo.line.fill.background()
    tf = logo.text_frame
    tf.paragraphs[0].alignment = PP_ALIGN.CENTER
    run = tf.paragraphs[0].add_run()
    run.text = "M"
    run.font.size = Pt(36)
    run.font.bold = True
    run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    _cs_font(run)

    text_box(slide, Inches(1.2), Inches(1.9), Inches(9.4), Inches(0.9), "MindStudy", size=44, bold=True)
    text_box(
        slide,
        Inches(1.2),
        Inches(2.85),
        Inches(9.4),
        Inches(0.7),
        "دستیار مطالعه هوشمند مبتنی بر هوش مصنوعی",
        size=20,
        color=ACCENT2,
    )
    text_box(
        slide,
        Inches(1.2),
        Inches(3.6),
        Inches(9.4),
        Inches(1.6),
        [
            "خلاصه‌سازی جزوه، پرسش‌وپاسخ از متن، آزمون‌ساز و فلش‌کارت",
            "FastAPI · SQLAlchemy · Jinja2 · PyMuPDF · SQLite",
        ],
        size=14,
        color=MUTED,
    )
    text_box(
        slide,
        Inches(1.2),
        Inches(5.2),
        Inches(9.4),
        Inches(0.5),
        "پروژه دانشگاهی — نسخه MVP · [نام دانشجو] · [استاد درس] · [تاریخ]",
        size=12,
        color=MUTED,
    )

    slide = new_slide(prs, "مسئله چیست و چه چیزی ساختیم؟", "از «جزوه‌ی PDF پر از مطلب» تا «یادگیری فعال»")
    bullets(
        slide,
        [
            "دانشجو حجم زیادی PDF دارد، اما وقت خواندن دوباره و خلاصه‌کردن ندارد.",
            "خلاصه‌های دستی وقت‌گیرند و جست‌وجوی کلمه‌ای در PDF، مفهوم را نمی‌فهمد.",
            "راه‌حل: یک وب‌اپ که متن جزوه را می‌خواند و برای مطالعه فعال کمک می‌کند.",
            "هدف: مسیر کامل «بارگذاری → خلاصه → پرسش → آزمون → مرور → برنامه‌ریزی» در یک برنامه.",
            "توسعه انفرادی با کمک هوش مصنوعی؛ هر قابلیت با تست خودکار تثبیت شده است.",
        ],
        size=15,
    )

    slide = new_slide(prs, "قابلیت‌های پیاده‌سازی‌شده", "۱۰ ماژول، همه قابل اجرا و تست‌شده")
    items = [
        ("۱. احراز هویت", "ثبت‌نام/ورود، JWT در کوکی HttpOnly، bcrypt"),
        ("۲. داشبورد", "آمار جزوه‌ها، صفحات، فعالیت و دسترسی سریع"),
        ("۳. مدیریت جزوه", "آپلود PDF، استخراج متن، جست‌وجو، حذف"),
        ("۴. خلاصه‌ساز", "خلاصه سه‌سطحی + نکات کلیدی + مفاهیم مهم"),
        ("۵. دستیار گفت‌وگو", "پاسخ از متن جزوه با ذکر شماره صفحه"),
        ("۶. آزمون‌ساز", "سؤال چهارگزینه‌ای، تصحیح و نمره در سرور"),
        ("۷. فلش‌کارت", "ساخت خودکار/دستی، مرور چرخشی، علامت دشوار"),
        ("۸. گزارش پیشرفت", "روند نمرات، میانگین، شناسایی مباحث ضعیف"),
        ("۹. برنامه‌ریز مطالعاتی", "برنامه روزانه خودکار از حجم جزوه تا تاریخ آزمون"),
        ("۱۰. تنظیمات", "ویرایش مشخصات و تغییر رمز با تأیید رمز فعلی"),
    ]
    for index, (title, description) in enumerate(items):
        column, row = index % 2, index // 2
        left = Inches(0.7) + Inches(6.15) * column
        top = Inches(1.7) + Inches(1.06) * row
        panel(slide, left, top, Inches(5.85), Inches(0.92))
        text_box(slide, left + Inches(0.2), top + Inches(0.09), Inches(5.5), Inches(0.35), title, size=12.5, bold=True)
        text_box(slide, left + Inches(0.2), top + Inches(0.42), Inches(5.5), Inches(0.42), description, size=10, color=MUTED)

    slide = new_slide(prs, "معماری سیستم", "لایه‌بندی روشن؛ هر بخش مسئولیت خودش را دارد")
    boxes = [
        ("مرورگر", "Jinja2 + CSS + JS (RTL)", MUTED),
        ("FastAPI", "روترها + Pydantic + JWT", ACCENT),
        ("سرویس‌ها", "PDF · AI · RAG · Quiz · Flashcard", RGBColor(0x4C, 0x1D, 0x95)),
        ("داده", "SQLite + SQLAlchemy (۱۲ جدول)", RGBColor(0x0E, 0x74, 0x90)),
        ("مدل زبانی", "Mock / Gemini / OpenAI-Compatible", ACCENT2),
    ]
    for index, (title, description, color) in enumerate(boxes):
        top = Inches(1.8) + Inches(1.05) * index
        shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(2.6), top, Inches(7.9), Inches(0.82))
        shape.fill.solid()
        shape.fill.fore_color.rgb = color if index < 2 else PANEL
        shape.line.color.rgb = RGBColor(0x2C, 0x3B, 0x5E)
        shape.shadow.inherit = False
        shape.adjustments[0] = 0.2
        frame = shape.text_frame
        _rtl(frame.paragraphs[0])
        run = frame.paragraphs[0].add_run()
        run.text = f"{title} — {description}"
        run.font.size = Pt(15)
        run.font.bold = True
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF) if index < 2 else TEXT
        _cs_font(run)
        if index < len(boxes) - 1:
            arrow = slide.shapes.add_shape(MSO_SHAPE.DOWN_ARROW, Inches(6.35), top + Inches(0.84), Inches(0.32), Inches(0.2))
            arrow.fill.solid()
            arrow.fill.fore_color.rgb = RGBColor(0x3B, 0x4A, 0x6B)
            arrow.line.fill.background()

    slide = new_slide(prs, "تصمیم‌های فنی و دلیلشان", "چرا این‌ها را انتخاب کردم، نه گزینه‌های دیگر")
    table(
        slide,
        [
            ("تصمیم", "دلیل"),
            ("Jinja2 به‌جای React", "با سطح مهارت فعلی سریع‌تر؛ همچنان API واقعی برای Swagger دارد"),
            ("JWT در کوکی HttpOnly", "امن‌تر از localStorage؛ صفحات سرور-رندر ساده‌تر می‌شوند"),
            ("بدون Alembic در MVP", "در ۲۵ ساعت فقط ریسک است؛ create_all کافی است"),
            ("بازیابی ترکیبی کلیدواژه + بردار", "کلیدواژه دقت می‌دهد، بردار پوشش؛ مدل قابل تعویض با .env"),
            ("لایه Provider برای AI", "تعویض مدل فقط با .env؛ دمو حتی بدون اینترنت کار می‌کند"),
        ],
        top=Inches(1.75),
        row_h=Inches(0.85),
    )

    slide = new_slide(prs, "بخش هوش مصنوعی چطور کار می‌کند؟", "بدون آموزش مدل؛ با API، Prompt و بازیابی متن")
    bullets(
        slide,
        [
            "۱) متن PDF صفحه‌به‌صفحه استخراج و به بخش‌های ۱۲۰۰ کاراکتری تقسیم می‌شود.",
            "۲) مرتبط‌ترین بخش‌ها با دو موتور پیدا می‌شوند: TF-IDF (دقت) + شباهت برداری جمله‌ها (پوشش).",
            "۳) اگر هیچ بخشی مرتبط نباشد، برنامه می‌گوید «در جزوه پیدا نشد» — بدون تماس با مدل.",
            "۴) وگرنه: پرسش + متن مرجع (با شماره صفحه) + تاریخچه کوتاه به مدل می‌رود.",
            "۵) سقف context و کش خلاصه‌ها → کنترل هزینه API.",
            "Provider انتزاعی: Mock (آفلاین) · Gemini · هر سرویس سازگار با OpenAI.",
        ],
        size=14,
        gap=Inches(0.62),
    )

    slide = new_slide(prs, "امنیت و صحت داده", "چیزهایی که در کد واقعا پیاده و تست شده‌اند")
    bullets(
        slide,
        [
            "هش رمز با bcrypt و توکن JWT در کوکی HttpOnly (نه localStorage).",
            "تغییر رمز، همه‌ی نشست‌های قبلی را باطل می‌کند (token_version در توکن).",
            "محدودیت نرخ ورود: ۵ تلاش در ۵ دقیقه برای هر نام کاربری (ضد Brute-force).",
            "محافظت CSRF با بررسی Origin روی همه‌ی درخواست‌های تغییردهنده.",
            "همه کوئری‌ها با owner_id فیلتر می‌شوند: سند دیگران = ۴۰۴ (تست دارد).",
            "خطای ۵۰۰ فارسی + traceback فقط در لاگ؛ خروجی مدل قبل از HTML escape می‌شود.",
        ],
        size=14,
        gap=Inches(0.62),
    )

    slide = new_slide(prs, "سه چالشی که فقط با«اجرای واقعی» پیدا شد", "هر سه رفع و برای هر کدام تست رگرسیون نوشته شد")
    table(
        slide,
        [
            ("مشکل", "راه‌حل"),
            ("صفحات با نسخه جدید Starlette خطا می‌دادند", "هم‌راست شدن با امضای جدید TemplateResponse"),
            ("متن فارسی از PDF به شکل ﻓﺼﻞ استخراج می‌شد", "نرمال‌سازی NFKC + یکسان‌سازی ي/ك"),
            ("ترتیب کلمات و پرانتزها در جمله‌های فارسی/لاتین به‌هم می‌ریخت", "بازسازی از مختصات هر نویسه + اصلاح «لا» + فاصله‌گذاری (شباهت ۰.۹۳→۰.۹۹)"),
            ("بعضی PDF ها حروف فارسی را خراب استخراج می‌کردند", "نگهبان کیفیت: هشدار به کاربر وقتی بیش از ۳٪ نویسه بیگانه باشد"),
        ],
        top=Inches(1.8),
        row_h=Inches(0.95),
    )

    slide = new_slide(prs, "جست‌وجوی معنایی (RAG برداری)", "پرسشی که هیچ واژه‌ی مشترکی با جزوه ندارد، هم پاسخ می‌گیرد")
    bullets(
        slide,
        [
            "جزوه: «صف با سیاست اولین‌ورودی-اولین‌خروجی کار می‌کند» — پرسش: «نوبت‌دهی به کارها چطور است؟»",
            "قبلا: بدون واژه‌ی مشترک → «این مطلب در جزوه پیدا نشد». حالا: معنا مقایسه می‌شود.",
            "پیاده‌سازی: بردار هر جمله (float32 در BLOB)، شباهت کسینوس، ادغام وزنی با کلیدواژه.",
            "بدون وابستگی اجباری: EMBEDDING_PROVIDER=none ⇒ برنامه مثل قبل کار می‌کند؛ محلی/گوگل/OpenAI با .env.",
            "ساخت بردار در پس‌زمینه انجام می‌شود؛ دکمه‌ی «⟳ معنایی» برای جزوه‌های قدیمی.",
            "صداقت در عدد: رتبه‌ی اول ۴/۶ (مثل کلیدواژه)، ولی پوشش بیشتر؛ نویز صفر با آستانه ۰.۳۰.",
            "بسط مترادف فارسی (هزینه صفر): «نوبت→صف»، «چیدن→مرتب‌سازی» → رتبه‌ی اول ۶/۸ به ۷/۸",
        ],
        size=14,
        gap=Inches(0.55),
    )

    slide = new_slide(prs, "وضعیت پروژه در یک نگاه", "همه اعداد از اجرای واقعی گرفته شده‌اند")
    stats = [("۱۳۲", "تست خودکار سبز"), ("۳۴", "مسیر API"), ("۱۲", "جدول دیتابیس"), ("۱۳", "ماژول کاربردی"), ("۱۰", "مرحله کامل")]
    for index, (value, label) in enumerate(stats):
        left = Inches(0.7) + Inches(2.5) * index
        panel(slide, left, Inches(2.0), Inches(2.2), Inches(1.7))
        text_box(slide, left, Inches(2.2), Inches(2.2), Inches(0.8), value, size=34, bold=True)
        text_box(slide, left, Inches(3.05), Inches(2.2), Inches(0.6), label, size=11, color=MUTED)
    text_box(
        slide,
        Inches(0.7),
        Inches(4.3),
        Inches(12),
        Inches(1.6),
        [
            "پوشش تست: احراز هویت · جداسازی داده کاربران · آپلود و استخراج PDF · بازیابی متن",
            "خلاصه‌سازی و کش · گفت‌وگو و تاریخچه · آزمون و نمره · فلش‌کارت · برنامه‌ریز · امنیت · XSS",
        ],
        size=13,
        color=MUTED,
    )

    slide = new_slide(prs, "کارهای آینده و جمع‌بندی", "آنچه در MVP نیست، آگاهانه به بعد موکول شده است")
    bullets(
        slide,
        [
            "مدل معنایی قوی‌تر (e5 یا ابری) برای رتبه‌بندی دقیق‌تر جمله‌ها؛ کد آماده است و فقط .env عوض می‌شود.",
            "Redis برای محدودیت نرخ در حالت چندسروری و توکن CSRF.",
            "پاسخ استریمی (SSE) برای تجربه سریع‌تر در گفت‌وگو.",
            "یادآوری واقعی جلسه‌ها (ایمیل/اعلان) و همگام‌سازی تقویم گوگل.",
            "OCR برای PDF های اسکن‌شده و پشتیبانی چندزبانه.",
            "Alembic، Docker و CI برای آماده‌سازی انتشار.",
        ],
        size=14,
        gap=Inches(0.55),
    )
    panel(slide, Inches(0.7), Inches(5.3), Inches(12), Inches(1.3), ACCENT)
    text_box(
        slide,
        Inches(0.9),
        Inches(5.45),
        Inches(11.6),
        Inches(1.0),
        "جمع‌بندی: یک MVP کامل و قابل اجرا که مسیر «مطالعه‌ی هوشمند» را از PDF تا آزمون و مرور پوشش می‌دهد." ,
        size=15,
        bold=True,
    )

    out = Path("MindStudy-ارائه.pptx")
    prs.save(out)
    return out

if __name__ == "__main__":
    path = build()
    print(f"ساخته شد: {path} ({path.stat().st_size / 1024:.1f} KB)")
