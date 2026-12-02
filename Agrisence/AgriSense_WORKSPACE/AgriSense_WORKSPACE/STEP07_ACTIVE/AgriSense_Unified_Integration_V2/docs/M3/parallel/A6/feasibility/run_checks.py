#!/usr/bin/env python3
"""A6-CP01-R1 isolated feasibility runner (standard library only).

Entry contract:
  python3 -I -S -B run_checks.py --repo-root <repo> --evidence-dir <private-dir>
      --expected-head <sha> --expected-tree <sha>
      [--expected-start-head <sha>] [--r1-start-head <sha>]

Fail-closed boundaries:
  * R01-A protected default DB/sidecar lstat gate before test dispatch or any
    SQLite connection;
  * R01-B private evidence destination validated before creation and never
    recursively removed unless it is the exact runner-assigned private root;
  * R01-C one common validated/attested connection for all synthetic opens;
  * R01-D mandatory post-execution gate including HEAD/tree, clean state,
    ownership, protected sources/metadata, connection accounting, private
    state disposition and evidence writing.

The runner never imports production modules. -I -S -B is required by the
caller; the runner additionally blocks production package imports.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import unittest
import warnings

HERE = Path(__file__).resolve().parent
A6_ROOT = HERE.parent
BASE = "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"
BASE_TREE = "cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6"
BRANCH = "arena/797cdd6a-agrisence"
REFERENCE_BRANCH = "parallel/a6-storage-auth"
R1_START = "1aefcfe501144747d8398ad5823c914509f907f8"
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


def protected_state_entry_gate(repo: Path) -> dict:
    """R01-A production-facing pre-dispatch gate used by main and tests."""
    from feasibility.common import isolation
    default_db = repo / R_REL / "data" / "agrisense_state.sqlite3"
    paths = [default_db] + [Path(str(default_db) + s) for s in isolation.SIDECARS]
    return isolation.validate_protected_state(paths)


def entry_checks(repo: Path, expected_head: str | None, expected_tree: str | None,
                 expected_start: str | None, r1_start: str | None) -> dict:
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
    if expected_start and head != expected_start:
        raise RuntimeError(f"candidate HEAD {head} != expected start {expected_start}")
    result.update(branch=branch, head=head, tree=tree)
    if r1_start:
        if _git(repo, ["merge-base", "--is-ancestor", r1_start, "HEAD"]).returncode != 0:
            raise RuntimeError("R1 start is not an ancestor of the candidate")
        result["r1_start_head"] = r1_start
        result["r1_start_ancestry"] = True
    status = _need(_git(repo, ["status", "--porcelain=v1", "--untracked-files=all"]), "status")
    if status:
        raise RuntimeError("worktree is not clean")
    result["entry_clean"] = True
    if _git(repo, ["merge-base", "--is-ancestor", BASE, "HEAD"]).returncode != 0:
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
        "sqlite_module_version": __import__("sqlite3").version,
        "sqlite_runtime_version": __import__("sqlite3").sqlite_version,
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
        self._started = time.monotonic()

    def addSuccess(self, test):
        super().addSuccess(test)
        self.test_records.append({"id": test.id(), "outcome": "PASS",
                                  "duration_s": round(time.monotonic() - self._started, 6)})

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.test_records.append({"id": test.id(), "outcome": "FAIL",
                                  "detail": self._exc_info_to_string(err, test),
                                  "duration_s": round(time.monotonic() - self._started, 6)})

    def addError(self, test, err):
        super().addError(test, err)
        self.test_records.append({"id": test.id(), "outcome": "ERROR",
                                  "detail": self._exc_info_to_string(err, test),
                                  "duration_s": round(time.monotonic() - self._started, 6)})

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.test_records.append({"id": test.id(), "outcome": "SKIP", "reason": reason})


def _mandatory_post_gate(repo: Path, record: dict, *, expected_head: str,
                         expected_tree: str, r1_start: str | None,
                         private_root: Path | None, protected_paths,
                         accounting_path: Path, attestation_path: Path,
                         evidence_files_written: list[str]) -> dict:
    """R01-D: mandatory postconditions; any failure raises."""
    from feasibility.common import isolation, ownership
    post: dict = {}
    head = _need(_git(repo, ["rev-parse", "HEAD"]), "post HEAD").strip()
    tree = _need(_git(repo, ["rev-parse", "HEAD^{tree}"]), "post tree").strip()
    post["head"] = head
    post["tree"] = tree
    if head != expected_head:
        raise RuntimeError(f"post HEAD changed: {head} != {expected_head}")
    if tree != expected_tree:
        raise RuntimeError(f"post tree changed: {tree} != {expected_tree}")
    status = _need(_git(repo, ["status", "--porcelain=v1", "--untracked-files=all"]), "post status")
    post["clean_state_lines"] = len([x for x in status.splitlines() if x])
    if status:
        raise RuntimeError("post-execution worktree is not clean")
    post["ownership"] = ownership.validate_repository(repo, BASE)
    post["ownership_r1"] = ownership.validate_repository(repo, r1_start) if r1_start else None
    post["protected_identities_unchanged"] = bool(protected_identity(repo))
    post_metadata = isolation.protected_metadata(protected_paths)
    post["protected_metadata"] = post_metadata
    if post_metadata != record.get("default_database_pre_metadata"):
        raise RuntimeError("protected default database/sidecar metadata changed")
    # The fail-closed gate must still observe complete absence after tests.
    isolation.validate_protected_state(protected_paths)
    post["protected_metadata_unchanged"] = True
    for required_audit in (accounting_path, attestation_path):
        if required_audit is None or not Path(required_audit).is_file():
            raise RuntimeError(f"connection audit artifact missing: {required_audit}")
    accounting = isolation.reconcile_connection_accounting(accounting_path, attestation_path)
    post["connection_accounting"] = accounting
    if accounting["connection_accounting_result"] != "PASS":
        raise RuntimeError("connection accounting failed: " + json.dumps(accounting))
    if accounting["persisted_attestation_count"] == 0:
        raise RuntimeError("no persisted connection attestations")
    if private_root is not None:
        if private_root.exists():
            post["private_root_removed"] = False
            raise RuntimeError("private root still exists")
        post["private_root_removed"] = True
        post["private_root"] = str(private_root)
        # Revalidate the assigned path without creating it. A nonexistent
        # destination is checked through its trusted parent and literal
        # containment rules; protected/other-lane overlap is rejected.
        isolation.validate_private_destination(
            private_root, repo_root=repo, protected_paths=protected_paths,
            create=False)
        post["private_root_containment"] = True
    else:
        post["private_root_removed"] = True
        post["private_root"] = None
        post["private_root_containment"] = "N/A_NO_PRIVATE_ROOT"
    missing = [p for p in evidence_files_written if not Path(p).is_file()]
    if missing:
        raise RuntimeError(f"evidence writing incomplete: {missing}")
    post["evidence_files_verified"] = sorted(evidence_files_written)
    post["mandatory_post_gate"] = "PASS"
    return post


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", required=True)
    parser.add_argument("--evidence-dir", required=True)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument("--expected-tree", required=True)
    parser.add_argument("--expected-start-head")
    parser.add_argument("--r1-start-head", default=R1_START)
    parser.add_argument("--allow-dirty-entry", action="store_true",
                        help="development-only; authoritative R1 rejects dirty entry")
    args = parser.parse_args(argv)

    repo = Path(args.repo_root).resolve()
    sys.path = [str(A6_ROOT)] + [p for p in sys.path if p not in ("", os.getcwd())]
    os.chdir(A6_ROOT)
    install_import_guards()
    from feasibility.common import isolation, ownership

    record = {"stage": "A6-CP01-R1", "entry": {}, "runtime": runtime_identity(),
              "expected_start_head": args.expected_start_head,
              "actual_start_head": None,
              "r1_start_head": args.r1_start_head}
    exit_code = 0
    private_root = None
    evidence = None
    accounting_path = None
    attestation_path = None
    pre_metadata = None
    post = {}
    evidence_files_written: list[str] = []
    default_db = repo / R_REL / "data" / "agrisense_state.sqlite3"
    protected_paths = [default_db] + [Path(str(default_db) + s) for s in ("-wal", "-shm", "-journal")]
    try:
        # R01-A: validate protected state before evidence creation, test
        # dispatch, private root creation, or any SQLite connection.
        pre_gate = protected_state_entry_gate(repo)
        record["entry"]["protected_state_gate"] = pre_gate
        record["default_database_pre_metadata"] = pre_gate["observations"]
        # Repository/identity entry gate before creating caller destinations.
        record["entry"] = {**record["entry"], **entry_checks(
            repo, args.expected_head, args.expected_tree,
            args.expected_start_head, args.r1_start_head)}
        record["actual_start_head"] = record["entry"]["head"]
        if args.allow_dirty_entry:
            raise RuntimeError("--allow-dirty-entry is not authorized for authoritative R1")
        record["protected_identities"] = protected_identity(repo)
        record["frozen_branches"] = frozen_branch_identities()
        record["ownership_entry"] = ownership.validate_repository(repo, BASE)
        record["ownership_entry_r1"] = ownership.validate_repository(repo, args.r1_start_head)
        record["ownership_negative_controls"] = ownership.negative_controls(repo)
        if APP_ENV in os.environ:
            raise RuntimeError("AGRISENSE_DB_PATH must be unset for standalone probes")
        isolation.check_environment()
        # R01-B: validate evidence destination before creating anything. The
        # destination must not already contain prior evidence for this run.
        evidence = isolation.validate_private_destination(
            args.evidence_dir, repo_root=repo, protected_paths=protected_paths,
            create=not Path(args.evidence_dir).exists())
        if any(evidence.iterdir()):
            raise RuntimeError("evidence destination is not empty; refusing to reuse")
        (evidence / "test-results").mkdir(mode=0o700)
        os.chmod(evidence, 0o700)
        private_root = isolation.create_private_root()
        record["private_root"] = str(private_root)
        record["private_root_stat"] = isolation.metadata_only(private_root)
        record["decoy_controls"] = isolation.safe_decoy_control(private_root)
        accounting_path = private_root / "connection-accounting.jsonl"
        attestation_path = private_root / "database-attestations.jsonl"
        accounting_path.touch(mode=0o600)
        attestation_path.touch(mode=0o600)
        os.environ["A6_PRIVATE_ROOT"] = str(private_root)
        os.environ[isolation.ACCOUNTING_ENV] = str(accounting_path)
        os.environ[isolation.ATTESTATION_ENV] = str(attestation_path)
        os.environ["A6_EXECUTED_CANDIDATE"] = record["entry"]["head"]

        import feasibility.tests.support  # noqa: F401  (ensures common path used)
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
        output_path = evidence / "test-results" / "unittest-output.txt"
        stream = open(output_path, "w", encoding="utf-8")
        runner = unittest.TextTestRunner(stream=stream, verbosity=2,
                                         resultclass=ResultCollector)
        with warnings.catch_warnings(record=True) as caught_warnings:
            warnings.simplefilter("always")
            result = runner.run(suite)
        observed_warnings = [str(w.message) for w in caught_warnings]
        stream.flush()
        os.fsync(stream.fileno())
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
            "warnings": len(observed_warnings),
            "warning_messages": observed_warnings,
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
        if evidence is None:
            # Fatal before a validated private evidence destination existed.
            # Emit only to stderr; never create an unvalidated caller path.
            print(f"FATAL_BEFORE_EVIDENCE {type(exc).__name__}: {exc}",
                  file=sys.stderr)
    finally:
        try:
            # Copy durable child/connection records before validated cleanup.
            if private_root is not None and evidence is not None:
                for src_name, dst_name in (
                    ("connection-accounting.jsonl", "connection-accounting.jsonl"),
                    ("database-attestations.jsonl", "database-attestations.jsonl"),
                ):
                    src = private_root / src_name
                    if src.exists():
                        shutil.copyfile(src, evidence / dst_name)
                        os.chmod(evidence / dst_name, 0o600)
                        evidence_files_written.append(str(evidence / dst_name))
                leftovers = sorted(p.name for p in Path(private_root).iterdir())
                post["private_root_leftovers_before_removal"] = leftovers
                post["sidecars_before_removal"] = [
                    n for n in leftovers if n.endswith(("-wal", "-shm", "-journal"))]
                post["database_files_before_removal"] = [n for n in leftovers if ".sqlite3" in n]
                post["private_root_removed"] = isolation.remove_private_root(private_root)
                post["private_root"] = str(private_root)
            # Base evidence artifacts.
            if evidence is not None:
                pre_metadata = record.get("default_database_pre_metadata")
                if pre_metadata is not None:
                    (evidence / "protected-integrity-before.txt").write_text(
                        json.dumps(pre_metadata, indent=2), encoding="utf-8")
                    evidence_files_written.append(str(evidence / "protected-integrity-before.txt"))
                if "protected_identities" in record:
                    (evidence / "source-identities.json").write_text(json.dumps({
                        "protected_git_blobs": record.get("protected_identities"),
                        "frozen_branches": record.get("frozen_branches"),
                        "baseline": BASE,
                        "baseline_tree": BASE_TREE,
                        "r1_start": args.r1_start_head,
                    }, indent=2), encoding="utf-8")
                    evidence_files_written.append(str(evidence / "source-identities.json"))
                if record.get("entry", {}).get("head"):
                    (evidence / "candidate-identity.txt").write_text(
                        f"EXECUTED_CANDIDATE={record['entry'].get('head')}\n"
                        f"EXECUTED_TREE={record['entry'].get('tree')}\n"
                        f"CANDIDATE_PARENT={_git(repo, ['rev-parse', 'HEAD^']).stdout.strip()}\n"
                        f"EXPECTED_START_HEAD={args.expected_start_head}\n"
                        f"ACTUAL_START_HEAD={record.get('actual_start_head')}\n"
                        f"R1_START_HEAD={args.r1_start_head}\n"
                        f"COMMON_BASELINE_ANCESTRY=VERIFIED\n", encoding="utf-8")
                    evidence_files_written.append(str(evidence / "candidate-identity.txt"))
                if "ownership_entry" in record:
                    (evidence / "ownership-verification.txt").write_text(json.dumps({
                        "entry_baseline": record.get("ownership_entry"),
                        "entry_r1": record.get("ownership_entry_r1"),
                        "negative_controls": record.get("ownership_negative_controls"),
                    }, indent=2), encoding="utf-8")
                    evidence_files_written.append(str(evidence / "ownership-verification.txt"))
                (evidence / "entry-gate-controls.json").write_text(json.dumps({
                    "protected_state_gate": record.get("entry", {}).get("protected_state_gate"),
                    "decoy_controls": record.get("decoy_controls"),
                    "ownership_negative_controls": record.get("ownership_negative_controls"),
                }, indent=2), encoding="utf-8")
                evidence_files_written.append(str(evidence / "entry-gate-controls.json"))
                (evidence / "test-results" / "results.json").write_text(
                    json.dumps(record.get("tests", {}), indent=2), encoding="utf-8")
                evidence_files_written.append(str(evidence / "test-results" / "results.json"))
                record["process_accounting"] = {
                    "producer_exit": exit_code,
                    "logging_exit": 0,
                    "tee_exit": "N/A_RUNNER_DOES_NOT_PIPE",
                    "wrapper_exit": "N/A_EXTERNAL_WRAPPER_RECORDS",
                    "enclosing_exit": "N/A_EXTERNAL_WRAPPER_RECORDS",
                }
                # Mandatory post gate runs before final evidence serialization.
                post = _mandatory_post_gate(
                    repo, record, expected_head=args.expected_head,
                    expected_tree=args.expected_tree, r1_start=args.r1_start_head,
                    private_root=private_root, protected_paths=protected_paths,
                    # Reconcile the durable copies in the validated evidence
                    # root; the private-root originals are removed with the
                    # exact runner-assigned disposable root.
                    accounting_path=(evidence / "connection-accounting.jsonl"),
                    attestation_path=(evidence / "database-attestations.jsonl"),
                    evidence_files_written=evidence_files_written)
                record["post_execution"] = post
                record["connection_accounting"] = post.get("connection_accounting")
                (evidence / "connection-accounting.json").write_text(
                    json.dumps(post.get("connection_accounting"), indent=2), encoding="utf-8")
                evidence_files_written.append(str(evidence / "connection-accounting.json"))
                (evidence / "post-gate-controls.json").write_text(json.dumps({
                    "post_gate": post,
                    "process_accounting": record["process_accounting"],
                }, indent=2), encoding="utf-8")
                evidence_files_written.append(str(evidence / "post-gate-controls.json"))
                (evidence / "isolation-attestation.json").write_text(json.dumps({
                    "entry_gate": record.get("entry", {}).get("protected_state_gate"),
                    "private_root": record.get("private_root"),
                    "private_root_stat": record.get("private_root_stat"),
                    "decoy_controls": record.get("decoy_controls"),
                    "runtime": record.get("runtime"),
                    "connection_accounting": post.get("connection_accounting"),
                    "post_execution": post,
                }, indent=2), encoding="utf-8")
                evidence_files_written.append(str(evidence / "isolation-attestation.json"))
                (evidence / "execution-record.json").write_text(
                    json.dumps({**record, "exit_code": exit_code}, indent=2), encoding="utf-8")
                evidence_files_written.append(str(evidence / "execution-record.json"))
                (evidence / "protected-integrity-after.txt").write_text(
                    json.dumps(post.get("protected_metadata"), indent=2), encoding="utf-8")
                evidence_files_written.append(str(evidence / "protected-integrity-after.txt"))
                print(json.dumps({k: record[k] for k in (
                    "entry", "runtime", "tests", "post_execution", "exit_code")
                    if k in record}, indent=2)[:7000])
                if "fatal" in record:
                    print("FATAL", record["fatal"])
        except BaseException as exc:
            print(f"POSTCHECK_FAILURE {type(exc).__name__}: {exc}")
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())