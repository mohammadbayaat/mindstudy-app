import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / "setup_env.py"
TEMPLATE = PROJECT / ".env.example"


@pytest.fixture
def sandbox(tmp_path):
    shutil.copy(SCRIPT, tmp_path / "setup_env.py")
    shutil.copy(TEMPLATE, tmp_path / ".env.example")
    return tmp_path


def run(sandbox: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "setup_env.py", *args],
        cwd=sandbox,
        capture_output=True,
        text=True,
        timeout=120,
    )


def read_env(sandbox: Path) -> str:
    return (sandbox / ".env").read_text(encoding="utf-8")


def test_creates_env_with_strong_secret(sandbox):
    result = run(sandbox)
    assert result.returncode == 0
    env = read_env(sandbox)
    assert (sandbox / ".env").exists()
    assert "SECRET_KEY=change-me" not in env
    secret = [line for line in env.splitlines() if line.startswith("SECRET_KEY=")][0]
    assert len(secret.split("=", 1)[1]) >= 40
    assert "AI_PROVIDER=mock" in env
    assert "در گیت‌هاب نگذار" in result.stdout


def test_key_sets_gemini_provider_and_is_masked(sandbox):
    key = "AQ.Ab8RN6Jk-very-secret-demo-key-000000000000"
    result = run(sandbox, "--key", key)
    assert result.returncode == 0
    env = read_env(sandbox)
    assert "AI_PROVIDER=gemini" in env
    assert f"AI_API_KEY={key}" in env
    assert key not in result.stdout
    assert "AQ.Ab8" in result.stdout


def test_short_key_is_flagged(sandbox):
    result = run(sandbox, "--key", "AQ.Ab8R")
    assert "کوتاه است" in result.stdout
    assert "AI_API_KEY=AQ.Ab8R" in read_env(sandbox)


def test_openrouter_key_switches_provider(sandbox):
    run(sandbox, "--key", "sk-or-v1-abcdefghijklmnopqrstuvwxyz123456")
    env = read_env(sandbox)
    assert "AI_PROVIDER=openai_compat" in env


def test_existing_values_are_kept(sandbox):
    run(sandbox, "--key", "AQ.Ab8RN6Jk-very-secret-demo-key-000000000000", "--model", "gemini-3.5-flash-lite")
    first = read_env(sandbox)

    run(sandbox)
    second = read_env(sandbox)
    assert first == second
    assert "AI_MODEL=gemini-3.5-flash-lite" in second
    assert "AI_PROVIDER=gemini" in second


def test_show_masks_the_key(sandbox):
    key = "AQ.Ab8RN6Jk-very-secret-demo-key-000000000000"
    run(sandbox, "--key", key)
    result = run(sandbox, "--show")
    assert "gemini" in result.stdout
    assert key not in result.stdout
    assert "SECRET_KEY  : تنظیم شده" in result.stdout


def test_mock_provider_can_be_restored(sandbox):
    run(sandbox, "--key", "AQ.Ab8RN6Jk-very-secret-demo-key-000000000000")
    run(sandbox, "--provider", "mock")
    assert "AI_PROVIDER=mock" in read_env(sandbox)


def test_force_rebuild_regenerates_secret(sandbox):
    run(sandbox)
    first = read_env(sandbox)
    run(sandbox, "--force")
    second = read_env(sandbox)
    assert first != second


def test_env_is_gitignored():
    gitignore = (PROJECT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in {line.strip() for line in gitignore}
