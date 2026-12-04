import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TEST_TMP = Path(tempfile.mkdtemp(prefix="mindstudy-tests-"))
TEST_UPLOAD_DIR = TEST_TMP / "uploads"
TEST_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
TEST_DB_PATH = TEST_TMP / "test.db"

#   TEST_DATABASE_URL="postgresql+psycopg://user:pass@host:5432/db" pytest -q
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{TEST_DB_PATH}"
os.environ["UPLOAD_DIR"] = str(TEST_UPLOAD_DIR)
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["AI_PROVIDER"] = "mock"
os.environ["EMBEDDING_PROVIDER"] = "none"

sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from database import Base, engine  # noqa: E402
from main import app  # noqa: E402

def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(TEST_TMP, ignore_errors=True)

@pytest.fixture(scope="session", autouse=True)
def _sweep_workspace_leftovers():
    legacy_uploads = ROOT / "test_uploads"
    if legacy_uploads.is_dir():
        for item in legacy_uploads.iterdir():
            if item.name == ".gitkeep":
                continue
            if item.is_dir():
                shutil.rmtree(item, ignore_errors=True)
            else:
                item.unlink(missing_ok=True)
    (ROOT / "test_mindstudy.db").unlink(missing_ok=True)
    yield

@pytest.fixture(autouse=True)
def clean_db():
    from services.rate_limit import limiter

    limiter.reset()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    limiter.reset()
    Base.metadata.drop_all(bind=engine)

@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c

@pytest.fixture
def auth_client(client):
    client.post(
        "/register",
        data={
            "username": "sara",
            "email": "sara@example.com",
            "password": "secret12345",
            "confirm_password": "secret12345",
            "full_name": "سارا محمدی",
        },
        follow_redirects=False,
    )
    client.post(
        "/login",
        data={"identifier": "sara", "password": "secret12345", "next": "/dashboard"},
        follow_redirects=False,
    )
    return client
