"""Production runs Python 3.11 (Infrlo). Python 3.12+ accepts syntax that 3.11 rejects."""

import re
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SKIP = {".venv", "venv", "__pycache__", ".git", ".pytest_cache"}

# A backslash inside an f-string replacement field is legal only from Python 3.12 on.
BACKSLASH_IN_FIELD = re.compile(r"""f["'].*?\{[^}]*\\[^}]*\}""")


def _sources():
    for path in PROJECT.rglob("*.py"):
        if SKIP & set(path.parts):
            continue
        yield path


def test_no_backslash_inside_fstring_fields():
    offenders = []
    for path in _sources():
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if BACKSLASH_IN_FIELD.search(line):
                offenders.append(f"{path.relative_to(PROJECT)}:{number}")
    assert not offenders, (
        "این خطوط روی Python 3.11 (محیط Production) خطای سینتکس می‌دهند: "
        + ", ".join(offenders)
    )


def test_project_compiles_with_the_running_interpreter():
    import compileall

    assert compileall.compile_dir(
        str(PROJECT), quiet=2, force=True, legacy=False
    ), "حداقل یک فایل پایتون کامپایل نشد"
