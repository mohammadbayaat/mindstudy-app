import logging
import time
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

import config
from config import settings
from database import init_db
from routers import (
    assistant,
    auth,
    dashboard,
    documents,
    flashcards,
    planner,
    progress,
    quiz,
    settings as settings_router,
    summarizer,
)
from templates_env import templates

Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
(config.BASE_DIR / "static").mkdir(parents=True, exist_ok=True)
(config.BASE_DIR / "logs").mkdir(parents=True, exist_ok=True)
LOG_DIR = config.BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

logger = logging.getLogger("mindstudy")
if not logger.handlers:
    handler = RotatingFileHandler(
        LOG_DIR / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", "%Y-%m-%d %H:%M:%S")
    )
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

@asynccontextmanager
async def lifespan(app: FastAPI):
    added = init_db()
    if added:
        logger.info("schema updated: %s", ", ".join(added))
    if not config.ENV_FILE.exists():
        logger.warning(
            "no .env file found at %s - run: python setup_env.py (or double-click setup-env.bat)",
            config.ENV_FILE,
        )
    if settings.ai_provider.strip().lower() != "mock" and not settings.ai_api_key.strip():
        logger.warning(
            "AI_PROVIDER=%s but AI_API_KEY is empty - set the key in .env and restart",
            settings.ai_provider,
        )
    logger.info("MindStudy started (AI_PROVIDER=%s)", settings.ai_provider)
    yield
    logger.info("MindStudy stopped")

app = FastAPI(
    title="MindStudy API",
    description="MindStudy API — interactive documentation for testing endpoints",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(config.BASE_DIR / "static")), name="static")

@app.middleware("http")
async def security_and_logging(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        raw_origin = request.headers.get("origin") or request.headers.get("referer") or ""
        if raw_origin:
            origin_host = urlparse(raw_origin).netloc
            request_host = request.headers.get("host", "")
            if origin_host and request_host and origin_host != request_host:
                logger.warning(
                    "blocked cross-origin %s %s from %s", request.method, request.url.path, origin_host
                )
                return JSONResponse(
                    {"detail": "درخواست از منبع نامعتبر رد شد."}, status_code=403
                )

    started = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - started) * 1000
    if not request.url.path.startswith("/static"):
        logger.info(
            "%s %s → %s (%.0fms)", request.method, request.url.path, response.status_code, duration_ms
        )
    return response

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(documents.router)
app.include_router(summarizer.router)
app.include_router(assistant.router)
app.include_router(quiz.router)
app.include_router(flashcards.router)
app.include_router(planner.router)
app.include_router(progress.router)
app.include_router(settings_router.router)

@app.get("/health", tags=["system"])
def health():
    from sqlalchemy import text

    from database import engine

    db_ok = True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    from services import ai_service, embedding_service, synonyms

    return {
        "status": "ok" if db_ok else "degraded",
        "app": "MindStudy",
        "version": app.version,
        "database": "ok" if db_ok else "error",
        "ai_provider": settings.ai_provider,
        "ai_engine": ai_service.describe_engine(),
        "embeddings": embedding_service.status(),
        "synonyms": {
            "enabled": settings.synonym_expansion,
            "groups": len(synonyms.GROUPS),
            "weight": synonyms.SYNONYM_WEIGHT,
        },
    }

PUBLIC_PAGES = ("/login", "/register")

def _base_url(request: Request) -> str:
    return str(request.base_url).rstrip("/")

@app.get("/robots.txt", include_in_schema=False)
def robots_txt(request: Request):
    lines = [
        "User-agent: *",
        "Allow: /login",
        "Allow: /register",
        "Allow: /static/",
        "Disallow: /dashboard",
        "Disallow: /assistant",
        "Disallow: /notes",
        "Disallow: /summarizer",
        "Disallow: /quiz",
        "Disallow: /flashcards",
        "Disallow: /planner",
        "Disallow: /progress",
        "Disallow: /settings",
        "Disallow: /api/",
        f"Sitemap: {_base_url(request)}/sitemap.xml",
    ]
    return PlainTextResponse("\n".join(lines) + "\n")

@app.get("/sitemap.xml", include_in_schema=False)
def sitemap_xml(request: Request):
    base = _base_url(request)
    urls = "".join(
        f"<url><loc>{base}{path}</loc><changefreq>weekly</changefreq></url>" for path in PUBLIC_PAGES
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"{urls}</urlset>"
    )
    return Response(content=xml, media_type="application/xml")

@app.exception_handler(status.HTTP_401_UNAUTHORIZED)
async def unauthorized_handler(request: Request, exc):
    if request.url.path.startswith("/api") or "application/json" in request.headers.get("accept", ""):
        return JSONResponse({"detail": "احراز هویت لازم است."}, status_code=401)
    return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)

@app.exception_handler(status.HTTP_404_NOT_FOUND)
async def not_found_handler(request: Request, exc):
    if request.url.path.startswith("/static") or request.url.path.startswith("/api"):
        return JSONResponse({"detail": "پیدا نشد."}, status_code=404)
    return templates.TemplateResponse(
        request,
        "error.html",
        {"code": 404, "message": "صفحه‌ای که دنبال آن بودید پیدا نشد."},
        status_code=404,
    )

@app.exception_handler(Exception)
async def server_error_handler(request: Request, exc: Exception):
    logger.exception("unhandled error on %s %s", request.method, request.url.path)
    if request.url.path.startswith("/api") or "application/json" in request.headers.get("accept", ""):
        return JSONResponse({"detail": "خطای داخلی سرور رخ داد."}, status_code=500)
    return templates.TemplateResponse(
        request,
        "error.html",
        {
            "code": 500,
            "message": "خطای غیرمنتظره‌ای رخ داد. جزئیات در فایل logs/app.log ثبت شد.",
        },
        status_code=500,
    )
