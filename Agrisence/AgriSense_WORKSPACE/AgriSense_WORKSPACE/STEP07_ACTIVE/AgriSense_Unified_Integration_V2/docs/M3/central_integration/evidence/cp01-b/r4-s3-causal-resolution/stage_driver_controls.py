"""Subprocess-level, non-application controls for stage_driver.py."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
DRIVER = HERE / "stage_driver.py"
PROTOCOL = DRIVER
PY = sys.executable


def write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")


def code(text: str) -> list[str]:
    return [PY, "-c", text]


def check_case(name: str, passed: bool, detail: str) -> dict:
    if not passed:
        raise AssertionError(f"{name}: {detail}")
    return {"control": name, "result": "PASS", "detail": detail}


def run_case(root: Path, name: str, *, producer_exit: int = 0, verdict: str = "PASS",
             include_child: bool = True, verifier_exit: int = 0,
             verifier_semantic: str = "PASS", post_exit: int = 0,
             authority_tree: str | None = None) -> tuple[int, dict, Path]:
    repo = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=repo, text=True).strip()
    out = root / name
    out.mkdir(mode=0o700)
    db = str(out / "assignment" / "state.sqlite3")
    child = {
        "status": "PASS", "assigned_database": db, "environment_database": db,
        "app_database": db, "store_database": db, "pragma_main_database": db,
        "child_pid": 202, "parent_pid": 201, "runtime_sha256": "b" * 64,
        "private_root": str(out / "assignment"),
    }
    producer = "import json, pathlib, sys; p=pathlib.Path(sys.argv[1]); p.write_text(json.dumps({'CP01_WRAPPED_RUN':sys.argv[2]})); "
    if include_child:
        producer += "pathlib.Path(sys.argv[3]).write_text(json.dumps(json.loads(sys.argv[4]))); "
    producer += f"raise SystemExit({producer_exit})"
    producer_argv = code(producer) + [str(out / "wrapper.json"), verdict]
    if include_child:
        producer_argv += [str(out / "child.json"), json.dumps(child, sort_keys=True)]
    checker = code("raise SystemExit(0)")
    verifier = code(
        "import json,pathlib,sys; pathlib.Path(sys.argv[1]).write_text(json.dumps({'semantic_result':sys.argv[2]})); raise SystemExit(int(sys.argv[3]))"
    ) + [str(out / "verifier.json"), verifier_semantic, str(verifier_exit)]
    post = code(
        "import json,pathlib,sys; pathlib.Path(sys.argv[1]).write_text(json.dumps({'semantic_result':sys.argv[2]})); raise SystemExit(int(sys.argv[3]))"
    ) + [str(out / "post.json"), "PASS" if post_exit == 0 else "FAIL", str(post_exit)]
    protocol_hash = hashlib.sha256(PROTOCOL.read_bytes()).hexdigest()
    auth = {
        "status": "PASS", "scope": "NON_APPLICATION_CONTROL", "attempt_id": f"NON-APP-{name}",
        "nonce": "synthetic-control-nonce-not-for-application-dispatch", "created_ns": 1,
        "candidate_head": head, "candidate_tree": authority_tree or tree,
        "protocol_sha256": protocol_hash,
    }
    auth_path = out / "authority.json"; write(auth_path, auth)
    spec = {
        "schema": "central-cp01-b-r4-stage-spec-v1", "repo": str(repo), "stage_dir": str(out),
        "cwd": str(repo), "stage_id": name, "candidate_head": head, "candidate_tree": tree,
        "authority_file": str(auth_path), "environment": {}, "producer_argv": producer_argv,
        "wrapper_check_argv": checker, "wrapper_verdict_file": "wrapper.json",
        "child_attestation_file": "child.json", "verifier_argv": verifier,
        "verifier_result_file": "verifier.json", "postcondition_argv": post,
        "postcondition_result_file": "post.json",
    }
    spec_path = out / "spec.json"; write(spec_path, spec)
    proc = subprocess.run([PY, str(DRIVER), "--spec", str(spec_path)], cwd=repo,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    result_path = out / "stage-result.json"
    record = json.loads(result_path.read_text()) if result_path.exists() else {}
    return proc.returncode, record, out


def run_controls() -> dict:
    results = []
    with tempfile.TemporaryDirectory(prefix="cp01b-r4-stage-controls-") as td:
        root = Path(td)
        rc, r, p = run_case(root, "success")
        results.append(check_case("successful_producer_and_verifier", rc == 0 and r["measured"]["verifier_ran"] and (p/"verifier.log").is_file(), "actual subprocess exits and PASS semantics propagated"))

        rc, r, p = run_case(root, "producer-failure", producer_exit=9)
        results.append(check_case("failed_producer", rc == 1 and not r["measured"]["verifier_ran"] and not (p/"verifier.log").exists(), "exit 9 preserved; verifier not dispatched"))

        rc, r, p = run_case(root, "verifier-failure", verifier_exit=7, verifier_semantic="FAIL")
        results.append(check_case("failed_verifier", rc == 1 and r["measured"]["verifier_exit"] == 7 and r["measured"]["verifier_semantic_result"] == "FAIL", "verifier process and semantic failures both retained"))

        rc, r, p = run_case(root, "wrapper-failure", verdict="FAIL")
        results.append(check_case("wrapper_failure_blocks_verifier", rc == 1 and not r["measured"]["verifier_ran"], "wrapper FAIL blocks composed verifier"))

        rc, r, p = run_case(root, "missing-child", include_child=False)
        results.append(check_case("missing_child_attestation", rc == 1 and not r["measured"]["verifier_ran"], "missing child report fails closed"))

        rc, r, p = run_case(root, "postcondition-failure", post_exit=5)
        results.append(check_case("postcondition_failure", rc == 1 and r["measured"]["postcondition_exit"] == 5, "postcondition exit preserved"))

        rc, r, p = run_case(root, "invalid-authority", authority_tree="f"*40)
        results.append(check_case("invalid_authority_prevents_dispatch", rc == 1 and r.get("dispatch") == "BLOCKED_BEFORE_SUBPROCESS" and not (p/"producer.log").exists(), "no producer subprocess launched"))

        # Simulate a successful diagnostic after a failed primary stage. Its
        # status is not an input to the stage decision and cannot rewrite it.
        rc, r, p = run_case(root, "later-success-cannot-overwrite", producer_exit=4)
        diagnostic = subprocess.run(code("raise SystemExit(0)"), check=False).returncode
        results.append(check_case("later_success_does_not_overwrite_failure", rc == 1 and diagnostic == 0 and (p/"stage.exit").read_text().strip() == "1", "later independent success leaves stage exit failed"))

    return {
        "schema": "central-cp01-b-r4-stage-driver-controls-v1",
        "scope": "NON_APPLICATION_STAGE_DRIVER_SUBPROCESS_CONTROLS",
        "application_code_imported": False, "runtime_used": False,
        "authority": "synthetic control-only authority; never valid for application dispatch",
        "controls_passed": len(results), "controls_failed": 0, "results": results,
    }


if __name__ == "__main__":
    report = run_controls()
    print(json.dumps(report, indent=2, sort_keys=True))
