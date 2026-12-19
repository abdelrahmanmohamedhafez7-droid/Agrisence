"""GC-G02 CP02E — the worker runs with every client surface closed.

The controls run the real CLI in a real subprocess with an isolated allocation and
assert three things: it works without importing the API, it refuses the repository's
own paths, and it leaves the repository's default databases untouched.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _run(args, *, cwd=ROOT):
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": os.pathsep.join([ROOT, os.environ.get("PYTHONPATH", "")])}
    return subprocess.run([sys.executable, "-B", "-m", "services.g02", *args], cwd=cwd,
                          capture_output=True, text=True, env=env, timeout=120)


def test_the_worker_module_does_not_import_the_api():
    script = (
        "import json, sys\n"
        "import services.g02.__main__\n"
        "import services.g02.runtime\n"
        "import services.g02.handlers\n"
        "bad = [name for name in ('api.app', 'api.unified_workflow', 'fastapi')\n"
        "       if name in sys.modules]\n"
        "print(json.dumps({'forbidden': bad}))\n"
    )
    completed = subprocess.run([sys.executable, "-B", "-c", script], cwd=ROOT,
                               capture_output=True, text=True, timeout=120,
                               env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
                                    "PYTHONPATH": os.pathsep.join(
                                        [ROOT, os.environ.get("PYTHONPATH", "")])})
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["forbidden"] == []


def test_the_cli_installs_and_runs_a_cycle_in_an_isolated_allocation(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    installed = _run(["--root", str(allocation), "--environment", "broker", "--install"])
    assert installed.returncode == 0, installed.stderr
    # the durable schema is versioned and additive; the CLI reports the build's own
    # version rather than a number frozen in a control (v3 adds the sealed claim identity)
    from services.g02 import schema

    assert json.loads(installed.stdout)["G02_INSTALL"]["schema_version"] == \
        schema.SCHEMA_VERSION
    once = _run(["--root", str(allocation), "--environment", "broker", "--once",
                 "--worker-id", "cli-worker"])
    assert once.returncode == 0, once.stderr
    cycle = json.loads(once.stdout)["G02_CYCLE"]
    assert cycle["worker_id"] == "cli-worker" and cycle["claimed"] == 0
    status = _run(["--root", str(allocation), "--environment", "broker", "--status"])
    assert status.returncode == 0, status.stderr
    assert json.loads(status.stdout)["G02_STATUS"]["workers"][0]["worker_id"] == "cli-worker"
    assert (allocation / "g02_scheduler.sqlite3").is_file()


def test_an_uninstalled_store_is_refused_rather_than_provisioned(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    result = _run(["--root", str(allocation), "--environment", "broker", "--once"])
    assert result.returncode == 2
    assert "schema is not installed" in result.stdout
    assert not (allocation / "g02_scheduler.sqlite3").exists()


def test_the_repository_tree_is_refused_as_an_allocation():
    for path in (ROOT, os.path.join(ROOT, "data"), os.path.join(ROOT, "iot")):
        result = _run(["--root", path, "--environment", "broker", "--install"])
        assert result.returncode == 2, result.stdout
        assert "DEFAULT_PATH_REFUSED" in result.stdout


def test_a_worker_cycle_creates_no_repository_database(tmp_path):
    before = sorted(name for name in os.listdir(ROOT) if name.endswith(".sqlite3"))
    data_dir = os.path.join(ROOT, "data")
    data_before = sorted(os.listdir(data_dir)) if os.path.isdir(data_dir) else []
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    assert _run(["--root", str(allocation), "--environment", "broker",
                 "--install"]).returncode == 0
    assert _run(["--root", str(allocation), "--environment", "broker", "--once",
                 "--worker-id", "isolated"]).returncode == 0
    after = sorted(name for name in os.listdir(ROOT) if name.endswith(".sqlite3"))
    data_after = sorted(os.listdir(data_dir)) if os.path.isdir(data_dir) else []
    assert after == before, (before, after)
    assert data_after == data_before, (data_before, data_after)
