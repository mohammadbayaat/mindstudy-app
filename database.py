import logging
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

import config
from config import settings

logger = logging.getLogger("mindstudy")


def connect_args_for(url: str) -> dict:
    return {"check_same_thread": False} if url.startswith("sqlite") else {}


def _peek(url: str) -> str:
    """A password-free preview of a connection URL, for log lines."""
    head = url.split("://", 1)[-1]
    if "@" in head:
        head = "***@" + head.split("@", 1)[1]
    return f"{url.split('://', 1)[0]}://{head}" if "://" in url else url[:12]


def _engine_for(url: str):
    """Build the engine, or fall back to SQLite with a loud diagnostic.

    A malformed DATABASE_URL on a managed host used to kill the container
    before it could even answer /health. Falling back keeps the site up and
    the log line says exactly what the value looked like.
    """
    try:
        parsed = make_url(url)
    except Exception as exc:  # noqa: BLE001 - any SQLAlchemy parse failure
        fallback = "sqlite:///" + str((Path(config.BASE_DIR) / "mindstudy.db").resolve())
        logger.error(
            "DATABASE_URL cannot be parsed (%s): length=%s quotes=%s spaces=%s "
            "preview=%s - using SQLite for now, check the host's environment variables",
            exc.__class__.__name__,
            len(url),
            ('"' in url) or ("'" in url),
            " " in url or "\n" in url,
            _peek(url),
        )
        return create_engine(fallback, connect_args=connect_args_for(fallback))
    logger.info("database URL accepted: driver=%s host=%s name=%s",
                parsed.drivername, parsed.host or "-", parsed.database or "-")
    return create_engine(url, connect_args=connect_args_for(url))


engine = _engine_for(settings.database_url)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass

def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

LEGACY_COLUMNS = [
    ("users", "token_version", "INTEGER NOT NULL DEFAULT 1"),
]

def ensure_columns(bind=None) -> list[str]:
    bind = bind or engine
    inspector = inspect(bind)
    existing_tables = set(inspector.get_table_names())
    added: list[str] = []
    for table, column, ddl in LEGACY_COLUMNS:
        if table not in existing_tables:
            continue
        columns = {c["name"] for c in inspector.get_columns(table)}
        if column in columns:
            continue
        with bind.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
        added.append(f"{table}.{column}")
    return added

def init_db() -> None:
    import models

    Base.metadata.create_all(bind=engine)
    return ensure_columns(engine)
