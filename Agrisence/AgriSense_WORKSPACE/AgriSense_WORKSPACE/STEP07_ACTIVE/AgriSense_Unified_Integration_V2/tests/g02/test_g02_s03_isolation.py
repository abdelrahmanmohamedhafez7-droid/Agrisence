"""GC-G02 S03 / CP07 — the cross-suite harness leak, decided by fixing it.

CP03 disclosed a cross-module isolation defect rather than papering over it: running
``tests/test_api_smoke.py``, ``tests/g02/test_g02_a6.py`` and
``tests/g01/test_login_and_bootstrap.py`` in one process failed the G01 harness controls,
while every module passed alone. The cause was precise and is *not* product code:

* the G02 harness (``tests/g02/_support.provision_authority``) set
  ``AGRISENCE_G01_BOOTSTRAP_TOKEN`` in the ambient environment for the whole process and never
  put it back. The token is read by the bootstrap call and by nothing else, so the setting was
  process-wide for no reason;
* the G01 harness restores "what was there before *it* ran", so a value left behind by a
  different suite is indistinguishable from a real misconfiguration — and its cached
  ``previous`` values described a world that no longer existed.

**Decision: fix the harness, not the assertion.** A test helper must be a guest in the
process: it may shape the environment it needs for the duration of that need, and must leave
the environment exactly as it found it. Nothing in ``services/`` changed for this.
"""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOKEN = "AGRISENCE_G01_BOOTSTRAP_TOKEN"


@pytest.fixture()
def allocation(tmp_path):
    root = tmp_path / "allocation"
    root.mkdir(mode=0o700)
    os.chmod(root, 0o700)
    return root


def test_provisioning_an_allocation_leaves_the_environment_exactly_as_it_found_it(
        allocation, monkeypatch):
    from tests.g02 import _support

    monkeypatch.delenv(TOKEN, raising=False)
    _support.provision_authority(str(allocation))
    assert TOKEN not in os.environ, "the harness left a bootstrap token behind"

    monkeypatch.setenv(TOKEN, "a-value-that-belongs-to-the-caller")
    _support.provision_authority(str(allocation))
    assert os.environ[TOKEN] == "a-value-that-belongs-to-the-caller"


def test_the_combination_that_used_to_leak_now_passes_in_one_process(tmp_path):
    """The real proof: the exact three modules, one process, no ordering caveat."""
    modules = ["tests/test_api_smoke.py", "tests/g02/test_g02_a6.py",
               "tests/g01/test_login_and_bootstrap.py"]
    environment = {**os.environ,
                   "PYTHONDONTWRITEBYTECODE": "1",
                   "PYTHONPATH": os.pathsep.join((str(ROOT),
                                                  os.path.join(str(ROOT), "tests")))}
    for name in (TOKEN, "AGRISENCE_G01_DB", "AGRISENSE_G02_ROOT", "AGRISENSE_G02_ENV"):
        environment.pop(name, None)
    completed = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q", *modules],
        cwd=str(ROOT), capture_output=True, text=True, env=environment, timeout=600)
    tail = completed.stdout[-3000:]
    assert completed.returncode == 0, (tail, completed.stderr[-2000:])
    assert "failed" not in tail.splitlines()[-1], tail
