import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

# Fake keys are assembled at runtime so GitHub push protection does not flag this file.
AQ_KEY = "AQ." + "fake-test-key" + "-" + "0" * 8
OR_KEY = "sk-" + "or-v1" + "-" + "f" * 12

PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / "setup_env.py"
TEMPLATE = PROJECT / ".env.example"


@pytest.fixture
def sandbox(tmp_path):
    shutil.copy(SCRIPT, tmp_path / "setup_env.py")
    shutil.copy(TEMPLATE, tmp_path / ".env.example")
    return tmp_path


def run(sandbox: Path, *args: str, console: str = "utf-8") -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = console
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, "setup_env.py", *args],
        cwd=sandbox,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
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
    key = AQ_KEY
    result = run(sandbox, "--key", key)
    assert result.returncode == 0
    env = read_env(sandbox)
    assert "AI_PROVIDER=gemini" in env
    assert f"AI_API_KEY={key}" in env
    assert key not in result.stdout
    assert AQ_KEY[:6] in result.stdout


def test_short_key_is_flagged(sandbox):
    result = run(sandbox, "--key", "AQ.fake")
    assert "کوتاه است" in result.stdout
    assert "AI_API_KEY=AQ.fake" in read_env(sandbox)


def test_openrouter_key_switches_provider(sandbox):
    run(sandbox, "--key", OR_KEY)
    env = read_env(sandbox)
    assert "AI_PROVIDER=openai_compat" in env


def test_existing_values_are_kept(sandbox):
    run(sandbox, "--key", AQ_KEY, "--model", "gemini-3.5-flash-lite")
    first = read_env(sandbox)

    run(sandbox)
    second = read_env(sandbox)
    assert first == second
    assert "AI_MODEL=gemini-3.5-flash-lite" in second
    assert "AI_PROVIDER=gemini" in second


def test_show_masks_the_key(sandbox):
    key = AQ_KEY
    run(sandbox, "--key", key)
    result = run(sandbox, "--show")
    assert "gemini" in result.stdout
    assert key not in result.stdout
    assert "SECRET_KEY  : تنظیم شده" in result.stdout


def test_mock_provider_can_be_restored(sandbox):
    run(sandbox, "--key", AQ_KEY)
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


def test_proxy_flag_writes_proxy_line(sandbox):
    result = run(sandbox, "--proxy", "http://127.0.0.1:10808")
    assert result.returncode == 0
    text = read_env(sandbox)
    assert "AI_PROXY=http://127.0.0.1:10808" in text
    assert "AI_FALLBACK_TO_MOCK=true" in text


def test_base_url_flag_switches_to_openai_compat(sandbox):
    result = run(
        sandbox,
        "--base-url", "https://api.avalai.ir/v1/",
        "--key", OR_KEY,
        "--model", "gpt-5.4-mini",
    )
    assert result.returncode == 0
    text = read_env(sandbox)
    assert "AI_PROVIDER=openai_compat" in text
    assert "AI_BASE_URL=https://api.avalai.ir/v1" in text
    assert "AI_MODEL=gpt-5.4-mini" in text


def test_persian_output_survives_a_cp1252_console(sandbox):
    """On Windows the console/pipe is often cp1252; printing Persian must not crash."""
    result = run(sandbox, "--key", AQ_KEY, console="cp1252")
    assert result.returncode == 0
    assert "آماده است" in result.stdout
    assert "UnicodeEncodeError" not in result.stderr
