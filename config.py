from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE), env_file_encoding="utf-8", extra="ignore"
    )

    secret_key: str = "dev-secret-key-change-in-env"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7
    cookie_name: str = "mindstudy_token"

    database_url: str = "sqlite:///./mindstudy.db"
    upload_dir: str = "uploads"
    max_upload_mb: int = 10
    max_pages: int = 200

    ai_provider: str = "mock"  # mock | gemini | openai_compat
    ai_api_key: str = ""
    ai_model: str = "gemini-3.8-flash"
    ai_base_url: str = "https://openrouter.ai/api/v1"
    ai_timeout_seconds: int = 60
    ai_proxy: str = ""
    ai_fallback_to_mock: bool = True

    chunk_size: int = 1200
    chunk_overlap: int = 200
    max_context_chars: int = 6000
    qa_top_k: int = 4

    embedding_provider: str = "none"  # none | local | gemini | openai_compat | hash
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    embedding_min_cosine: float = 0.30
    embedding_weight: float = 0.35

    synonym_expansion: bool = True

    # Password reset: link validity + outbound mail (leave SMTP empty to disable mail)
    public_base_url: str = ""
    reset_token_minutes: int = 30
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True

    @field_validator("database_url", mode="after")
    @classmethod
    def clean_database_url(cls, value: str) -> str:
        """Repair the small copy/paste mistakes that break SQLAlchemy parsing.

        Managed hosts hand the URL over through a web form: wrapping quotes,
        a stray newline, the "DATABASE_URL=" label itself, or the legacy
        postgres:// scheme all end up here. Normalising them beats a crash.
        """
        url = "".join(str(value).split())
        url = url.strip().strip("'\"`\u201c\u201d\u2018\u2019")
        for label in ("DATABASE_URL=", "POSTGRES_URL="):
            if url.upper().startswith(label):
                url = url[len(label) :]
        lowered = url.lower()
        for legacy in ("postgres://", "postgresql://"):
            if lowered.startswith(legacy):
                url = "postgresql+psycopg://" + url[len(legacy) :]
                break
        return url

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    def model_post_init(self, __context) -> None:
        # Keep relative paths anchored to the project folder, not the shell CWD.
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix):
            target = Path(self.database_url[len(prefix) :])
            if str(target) != ":memory:" and not target.is_absolute():
                object.__setattr__(
                    self, "database_url", prefix + str((BASE_DIR / target).resolve())
                )
        upload = Path(self.upload_dir)
        if not upload.is_absolute():
            object.__setattr__(self, "upload_dir", str((BASE_DIR / upload).resolve()))

def env_configured() -> bool:
    """True when the app was configured somewhere the user can see.

    Locally that is the .env file; on a managed host the values arrive as real
    environment variables and there is no .env file to point at, so the
    dashboard must not nag about the missing file.
    """
    if ENV_FILE.exists():
        return True
    return bool(settings.ai_api_key.strip()) or settings.ai_provider.strip().lower() != "mock"

@lru_cache
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
