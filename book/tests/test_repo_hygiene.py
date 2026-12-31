"""Guards against defects found while writing the course: every Python file compiles, no stray backslashes."""
import py_compile
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
FILES = [REPO / f for f in subprocess.run(["git", "ls-files", "*.py"], cwd=REPO, capture_output=True,
                                          text=True, check=True).stdout.split()]
SKIP = {".venv", "build", ".terraform"}            # deployment builds contain third-party code
FILES += [p for p in (REPO / "book").rglob("*.py") if not SKIP & set(p.parts) and p not in FILES]


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(REPO)))
def test_compiles_and_has_no_stray_backslash(path):
    py_compile.compile(str(path), doraise=True)
    assert '"\\)' not in path.read_text(), "stray backslash before ')' (shell escaping artifact)"
