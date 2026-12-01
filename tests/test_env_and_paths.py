import os
from pathlib import Path


def test_settings_paths_are_anchored_to_project(monkeypatch):
    import config

    fresh = config.Settings(_env_file=None)
    assert Path(fresh.upload_dir).is_absolute()
    assert fresh.database_url.startswith("sqlite:///")
    db_path = Path(fresh.database_url.replace("sqlite:///", ""))
    assert db_path.is_absolute()

    assert config.ENV_FILE == config.BASE_DIR / ".env"


def test_env_file_is_read_from_project_folder(monkeypatch, tmp_path):
    import config

    monkeypatch.setitem(os.environ, "AI_PROVIDER", "gemini")
    try:
        fresh = config.Settings(_env_file=str(config.ENV_FILE))
        assert fresh.ai_provider in {"gemini", "mock"}
    finally:
        os.environ.pop("AI_PROVIDER", None)


def test_templates_and_static_are_absolute():
    import config
    from templates_env import templates

    assert Path(templates.env.loader.searchpath[0]).is_absolute()
    assert (config.BASE_DIR / "templates" / "dashboard.html").exists()
    assert (config.BASE_DIR / "static" / "css" / "main.css").exists()


def test_app_boots_when_started_from_another_folder(tmp_path, monkeypatch):
    import subprocess
    import sys

    project = Path(__file__).resolve().parents[1]
    code = (
        "import os, tempfile, sys\n"
        f"sys.path.insert(0, {str(project)!r})\n"
        "from fastapi.testclient import TestClient\n"
        "import main\n"
        "with TestClient(main.app) as c:\n"
        "    assert c.get('/health').status_code == 200\n"
        "    assert c.get('/static/css/main.css').status_code == 200\n"
        "    assert c.get('/login').status_code == 200\n"
        "print('ok')\n"
    )
    env = dict(os.environ)
    env["DATABASE_URL"] = f"sqlite:///{tmp_path}/boot.db"
    env["UPLOAD_DIR"] = str(tmp_path / "up")
    env["SECRET_KEY"] = "x" * 40
    env["EMBEDDING_PROVIDER"] = "none"

    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert "ok" in result.stdout, result.stderr[-1500:]


def test_dashboard_warns_when_env_is_missing(auth_client, monkeypatch):
    from templates_env import templates

    monkeypatch.setitem(templates.env.globals, "env_present", False)
    html = auth_client.get("/dashboard").text
    assert "فایل <code>.env</code> هنوز ساخته نشده" in html
    assert "setup-env.bat" in html

    monkeypatch.setitem(templates.env.globals, "env_present", True)
    assert "هنوز ساخته نشده" not in auth_client.get("/dashboard").text
