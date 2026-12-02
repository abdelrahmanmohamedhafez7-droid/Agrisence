#!/usr/bin/env python3
"""A6-CP01 isolated feasibility runner (standard library only).

Entry contract:
  python3 -I -S -B run_checks.py --repo-root <repo> --evidence-dir <dir>
      [--expected-head <sha>] [--expected-tree <sha>] [--allow-dirty-entry]

The runner never imports production modules. -I -S -B is required by the
caller; the runner additionally removes repository/application paths from
sys.path and blocks accidental imports of api/app and production storage.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import platform
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
A6_ROOT = HERE.parent
BASE = "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"
BASE_TREE = "cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6"
BRANCH = "arena/797cdd6a-agrisence"
REFERENCE_BRANCH = "parallel/a6-storage-auth"
R_REL = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
         "AgriSense_Unified_Integration_V2")
SCOPE_REL = R_REL + "/docs/M3/parallel/A6"
EXPECTED_ORIGIN = "https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git"
FORBIDDEN_ENV = "AGRISENCE_DB_PATH"
APP_ENV = "AGRISENSE_DB_PATH"


def _git(repo: Path, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)


def _need(proc: subprocess.CompletedProcess, label: str) -> str:
    if proc.returncode != 0:
        raise RuntimeError(f"{label} failed rc={proc.returncode}: {proc.stderr[:500]}")
    return proc.stdout


def _blocked_import(name, *args, **kwargs):
    raise ImportError(f"A6 isolation: production import blocked: {name}")


def install_import_guards() -> None:
    """Prevent unintended production application/storage imports."""
    for name in ("api", "api.app", "services", "services.persistence", "iot", "iot.f02_schema",
                 "iot.f02_database", "iot.f02_managed_database", "main", "agrisense.api"):
        sys.modules.pop(name, None)
    real_import = __builtins__["__import__"] if isinstance(__builtins__, dict) else __builtins__.__import__

    def guarded(name, globals=None, locals=None, fromlist=(), level=0):
        root = name.split(".")[0]
        if root in {"api", "services", "iot", "models", "agrisense", "config", "controllers"} and level == 0:
            raise ImportError(f"A6 isolation: production package import blocked: {name}")
        return real_import(name, globals, locals, fromlist, level)

    if isinstance(__builtins__, dict):
        __builtins__["__import__"] = guarded
    else:
        __builtins__.__import__ = guarded


def entry_checks(repo: Path, expected_head: str | None, expected_tree: str | None,
                 allow_dirty: bool) -> dict:
    result = {}
    if FORBIDDEN_ENV in os.environ:
        raise RuntimeError("forbidden AGRISENCE_DB_PATH is present")
    origin = _need(_git(repo, ["remote", "get-url", "origin"]), "origin").strip()
    push = _need(_git(repo, ["remote", "get-url", "--push", "origin"]), "push origin").strip()
    if origin != EXPECTED_ORIGIN or push != EXPECTED_ORIGIN:
        raise RuntimeError("origin identity is not canonical")
    result["origin"] = origin
    branch = _need(_git(repo, ["branch", "--show-current"]), "branch").strip()
    if branch != BRANCH:
        raise RuntimeError(f"wrong branch {branch!r}")
    head = _need(_git(repo, ["rev-parse", "HEAD"]), "HEAD").strip()
    tree = _need(_git(repo, ["rev-parse", "HEAD^{tree}"]), "tree").strip()
    if expected_head and head != expected_head:
        raise RuntimeError(f"candidate HEAD {head} != expected {expected_head}")
    if expected_tree and tree != expected_tree:
        raise RuntimeError(f"candidate tree {tree} != expected {expected_tree}")
    result.update(branch=branch, head=head, tree=tree)
    status = _need(_git(repo, ["status", "--porcelain=v1", "--untracked-files=all"]), "status")
    if status and not allow_dirty:
        raise RuntimeError("worktree is not clean")
    result["entry_clean"] = not bool(status)
    ancestry = _git(repo, ["merge-base", "--is-ancestor", BASE, "HEAD"])
    if ancestry.returncode != 0:
        raise RuntimeError("baseline is not an ancestor")
    ref = _git(repo, ["ls-remote", "--exit-code", "origin", f"refs/heads/{REFERENCE_BRANCH}"])
    if ref.returncode != 0 or ref.stdout.strip() != f"{BASE}\trefs/heads/{REFERENCE_BRANCH}":
        raise RuntimeError("immutable reference branch changed")
    result["reference_branch"] = ref.stdout.strip()
    return result


def protected_identity(repo: Path, base: str = BASE) -> dict:
    """Git blob identities only; never opens protected database files."""
    paths = [
        f"{R_REL}/docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md",
        f"{R_REL}/docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md",
        f"{R_REL}/docs/M3/M3_F_F02_A_DURABLE_IOT_PERSISTENCE_DESIGN.md",
        f"{R_REL}/docs/M3/M3_F_F02_B_PROGRESS.md",
        f"{R_REL}/iot/f02_schema.py",
        f"{R_REL}/iot/f02_database.py",
        f"{R_REL}/iot/f02_managed_database.py",
        f"{R_REL}/iot/f02_registry.py",
        f"{R_REL}/iot/f02_sessions.py",
        f"{R_REL}/services/persistence.py",
        f"{R_REL}/api/app.py",
        f"{R_REL}/api/unified_workflow.py",
        f"{R_REL}/services/pump_simulation.py",
        f"{R_REL}/services/vent_simulation.py",
        f"{R_REL}/model_registry.json",
        f"{R_REL}/component_registry.json",
        f"{R_REL}/artifacts/cucumber_ensemble_manifest.json",
        f"{R_REL}/config/crop_models.json",
    ]
    identities = {}
    for path in paths:
        baseline = _need(_git(repo, ["rev-parse", f"{base}:{path}"]), f"baseline blob {path}").strip()
        current = _need(_git(repo, ["rev-parse", f"HEAD:{path}"]), f"current blob {path}").strip()
        if baseline != current:
            raise RuntimeError(f"protected object changed: {path}")
        identities[path] = current
    return identities


def frozen_branch_identities() -> dict:
    expected = {
        "A1": ("arena/39adb68d-agrisence", "41db190a46bd7427c0077035df8d13c0ceb34a22"),
        "A2": ("arena/33eb9825-agrisence", "73075c2952d1fc4d42a82735e09a883f5443d150"),
        "A3": ("arena/eb780cb6-agrisence", "2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4"),
        "A4": ("arena/ab4efc72-agrisence", "40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9"),
    }
    observed = {}
    for lane, (branch, sha) in expected.items():
        proc = subprocess.run(["git", "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}"],
                              capture_output=True, text=True)
        if proc.returncode != 0 or proc.stdout.strip() != f"{sha}\trefs/heads/{branch}":
            raise RuntimeError(f"frozen {lane} branch changed: rc={proc.returncode} {proc.stdout!r}")
        local = subprocess.run(["git", "cat-file", "-t", sha], capture_output=True, text=True)
        if local.returncode != 0 or local.stdout.strip() != "commit":
            raise RuntimeError(f"frozen {lane} object missing locally")
        observed[lane] = {"branch": branch, "head": sha}
    return observed


def runtime_identity() -> dict:
    return {
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "sqlite_module_version": sqlite3.version,
        "sqlite_runtime_version": sqlite3.sqlite_version,
        "test_framework": f"unittest (stdlib, Python {platform.python_version()})",
        "isolated_flags": {"I": bool(getattr(sys, "flags", None) and sys.flags.isolated),
                           "no_site": bool(getattr(sys, "flags", None) and sys.flags.no_site),
                           "dont_write_bytecode": bool(getattr(sys, "flags", None) and sys.flags.dont_write_bytecode)},
        "cwd": os.getcwd(),
    }


class ResultCollector(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.test_records = []

    def startTest(self, test):
        super().startTest(test)
        self._started = __import__("time").monotonic()

    def addSuccess(self, test):
        super().addSuccess(test)
        self.test_records.append({"id": test.id(), "outcome": "PASS",
                                  "duration_s": round(__import__("time").monotonic() - self._started, 6)})

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.test_records.append({"id": test.id(), "outcome": "FAIL",
                                  "detail": self._exc_info_to_string(err, test),
                                  "duration_s": round(__import__("time").monotonic() - self._started, 6)})

    def addError(self, test, err):
        super().addError(test, err)
        self.test_records.append({"id": test.id(), "outcome": "ERROR",
                                  "detail": self._exc_info_to_string(err, test),
                                  "duration_s": round(__import__("time").monotonic() - self._started, 6)})

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.test_records.append({"id": test.id(), "outcome": "SKIP", "reason": reason})


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", required=True)
    parser.add_argument("--evidence-dir", required=True)
    parser.add_argument("--expected-head")
    parser.add_argument("--expected-tree")
    parser.add_argument("--allow-dirty-entry", action="store_true")
    args = parser.parse_args(argv)

    repo = Path(args.repo_root).resolve()
    evidence = Path(args.evidence_dir).resolve()
    evidence.mkdir(parents=True, exist_ok=True)

    # Import path: only A6 feasibility package is importable.
    sys.path = [str(A6_ROOT)] + [p for p in sys.path if p not in ("", os.getcwd())]
    os.chdir(A6_ROOT)
    install_import_guards()
    from feasibility.common import isolation, ownership

    record = {"stage": "A6-CP01", "entry": {}, "runtime": runtime_identity()}
    exit_code = 0
    private_root = None
    post = {}
    default_db = repo / R_REL / "data" / "agrisense_state.sqlite3"
    protected_paths = [default_db] + [Path(str(default_db) + s) for s in ("-wal", "-shm", "-journal")]
    pre_metadata = None
    try:
        record["entry"] = entry_checks(repo, args.expected_head, args.expected_tree,
                                       args.allow_dirty_entry)
        from feasibility.common import isolation as _iso_pre
        pre_metadata = _iso_pre.protected_metadata(protected_paths)
        record["default_database_pre_metadata"] = pre_metadata
        record["protected_identities"] = protected_identity(repo)
        record["frozen_branches"] = frozen_branch_identities()
        record["ownership_entry"] = ownership.validate_repository(repo, BASE)
        record["ownership_negative_controls"] = ownership.negative_controls(repo)
        if APP_ENV in os.environ:
            raise RuntimeError("AGRISENSE_DB_PATH must be unset for standalone probes")
        isolation.check_environment()
        private_root = isolation.create_private_root()
        record["private_root"] = str(private_root)
        record["private_root_stat"] = isolation.metadata_only(private_root)
        record["decoy_controls"] = isolation.safe_decoy_control(private_root)

        # Point all test-created DBs at this validated private root.
        os.environ["A6_PRIVATE_ROOT"] = str(private_root)
        os.environ["A6_DB_ATTESTATION_LOG"] = str(evidence / "database-attestations.jsonl")
        if Path(os.environ["A6_DB_ATTESTATION_LOG"]).exists():
            Path(os.environ["A6_DB_ATTESTATION_LOG"]).unlink()
        import feasibility.tests.support as support
        # Use the runner-owned private root instead of creating per-class roots.
        def _set_up_class(cls):
            cls.private_root = private_root
            cls._dbs = []
        def _tear_down_class(cls):
            return None
        support.SyntheticDatabaseTest.setUpClass = classmethod(_set_up_class)
        support.SyntheticDatabaseTest.tearDownClass = classmethod(_tear_down_class)

        loader = unittest.TestLoader()
        suite = unittest.TestSuite()
        names = [
            "feasibility.tests.test_isolation_controls",
            "feasibility.tests.test_storage_feasibility",
            "feasibility.tests.test_authorization_feasibility",
        ]
        for name in names:
            suite.addTests(loader.loadTestsFromName(name))
        collected = suite.countTestCases()
        stream = open(evidence / "test-results" / "unittest-output.txt", "w", encoding="utf-8")
        runner = unittest.TextTestRunner(stream=stream, verbosity=2,
                                         resultclass=ResultCollector)
        result = runner.run(suite)
        stream.close()
        record["tests"] = {
            "collected": collected,
            "run": result.testsRun,
            "passed": len([r for r in result.test_records if r["outcome"] == "PASS"]),
            "failed": len(result.failures),
            "errors": len(result.errors),
            "skipped": len(result.skipped),
            "expected_failures": len(result.expectedFailures),
            "unexpected_successes": len(result.unexpectedSuccesses),
            "records": result.test_records,
            "successful": result.wasSuccessful(),
        }
        (evidence / "test-results" / "results.json").write_text(
            json.dumps(record["tests"], indent=2), encoding="utf-8")
        if not result.wasSuccessful() or result.testsRun != collected or result.skipped:
            exit_code = 1
    except BaseException as exc:
        exit_code = 1
        record["fatal"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        try:
            if private_root is not None:
                leftovers = sorted(p.name for p in Path(private_root).iterdir())
                post["private_root_leftovers"] = leftovers
                post["sidecars"] = [n for n in leftovers if n.endswith(("-wal", "-shm", "-journal"))]
                post["database_files"] = [n for n in leftovers if ".sqlite3" in n]
                # Runner removes the disposable root; tests own no durable data.
                import shutil
                shutil.rmtree(private_root)
                post["private_root_removed"] = not Path(private_root).exists()
            # Mandatory post-execution isolation and protected-state checks.
            from feasibility.common import isolation as _iso_post
            post_metadata = _iso_post.protected_metadata(protected_paths)
            record["default_database_post_metadata"] = post_metadata
            if pre_metadata is not None and post_metadata != pre_metadata:
                post["protected_metadata_changed"] = True
                exit_code = 1
            else:
                post["protected_metadata_changed"] = False
            post["protected_metadata_unchanged"] = post_metadata == pre_metadata
            record["post_execution"] = post
            if post.get("private_root_removed") is False:
                exit_code = 1
            if post.get("database_files") and post.get("private_root_removed") is not True:
                exit_code = 1
            if post.get("sidecars"):
                post["sidecar_note"] = "sidecar names observed before root removal"
            record["exit_code"] = exit_code
            # Sanitized evidence artifacts required by the checkpoint.
            (evidence / "source-identities.json").write_text(json.dumps({
                "protected_git_blobs": record.get("protected_identities"),
                "frozen_branches": record.get("frozen_branches"),
                "baseline": BASE,
                "baseline_tree": BASE_TREE,
            }, indent=2), encoding="utf-8")
            (evidence / "candidate-identity.txt").write_text(
                f"EXECUTED_CANDIDATE={record.get('entry', {}).get('head')}\n"
                f"EXECUTED_TREE={record.get('entry', {}).get('tree')}\n"
                f"CANDIDATE_PARENT={BASE}\n"
                f"COMMON_BASELINE_ANCESTRY=VERIFIED\n", encoding="utf-8")
            (evidence / "protected-integrity-before.txt").write_text(
                json.dumps(pre_metadata, indent=2), encoding="utf-8")
            (evidence / "protected-integrity-after.txt").write_text(
                json.dumps(post_metadata, indent=2), encoding="utf-8")
            (evidence / "ownership-verification.txt").write_text(json.dumps({
                "entry": record.get("ownership_entry"),
                "negative_controls": record.get("ownership_negative_controls"),
            }, indent=2), encoding="utf-8")
            (evidence / "isolation-attestation.json").write_text(json.dumps({
                "private_root": record.get("private_root"),
                "private_root_stat": record.get("private_root_stat"),
                "decoy_controls": record.get("decoy_controls"),
                "runtime": record.get("runtime"),
                "database_attestations": "see database-attestations.jsonl",
                "post_execution": post,
            }, indent=2), encoding="utf-8")
            (evidence / "execution-record.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
            print(json.dumps({k: record[k] for k in ("entry", "runtime", "tests", "post_execution", "exit_code")
                              if k in record}, indent=2)[:6000])
            if "fatal" in record:
                print("FATAL", record["fatal"])
        except BaseException as exc:
            print(f"POSTCHECK_FAILURE {type(exc).__name__}: {exc}")
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
