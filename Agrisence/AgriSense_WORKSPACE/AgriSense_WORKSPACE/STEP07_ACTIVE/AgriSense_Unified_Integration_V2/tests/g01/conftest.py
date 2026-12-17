"""G01 test namespace fixtures — disposable real Git repositories, no network."""
import os
import subprocess
import sys

import pytest

BACKEND_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for extra in (BACKEND_ROOT, os.path.join(BACKEND_ROOT, "scripts")):
    if extra not in sys.path:
        sys.path.insert(0, extra)


def _git(repo, *args):
    proc = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    assert proc.returncode == 0, proc.stderr.decode()
    return proc.stdout.decode()


@pytest.fixture()
def honest_repo(tmp_path):
    """A real disposable Git repository with two audited namespaces."""
    repo = tmp_path / "repo"
    (repo / "docs" / "evidence").mkdir(parents=True)
    (repo / "scripts" / "lane").mkdir(parents=True)
    (repo / "docs" / "evidence" / "a.md").write_bytes(b"alpha\n")
    (repo / "scripts" / "lane" / "b.py").write_text("print('b')\n", encoding="utf-8")
    _git(str(repo), "init", "-q")
    _git(str(repo), "config", "user.email", "g01@example.invalid")
    _git(str(repo), "config", "user.name", "G01 fixture")
    _git(str(repo), "add", "-A")
    _git(str(repo), "commit", "-q", "-m", "fixture")
    return {
        "repo": str(repo),
        "git": lambda *a: _git(str(repo), *a),
        "commit": _git(str(repo), "rev-parse", "HEAD").strip(),
    }


@pytest.fixture(autouse=True, scope="function")
def _g01_no_default_session_injection():
    """G01 controls must observe anonymous refusal, so injection is disabled."""
    import os
    previous = os.environ.get("G01_INJECT_DEFAULT_SESSION")
    os.environ["G01_INJECT_DEFAULT_SESSION"] = "0"
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("G01_INJECT_DEFAULT_SESSION", None)
        else:
            os.environ["G01_INJECT_DEFAULT_SESSION"] = previous
