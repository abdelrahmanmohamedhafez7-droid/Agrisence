"""Measured, fail-closed stage driver for CP01-B-R4.

The driver itself imports no project modules. It runs only argv arrays named in a
stage spec after checking fresh candidate-bound authority. Application execution
must still use the project's accepted A3 safety wrapper as the producer command.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import stat
from typing import Any

from stage_protocol import authority_issues, evaluate_stage


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink():
        raise RuntimeError(f"refusing symlink output: {path}")
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_json(path: Path, obj: object) -> None:
    atomic_write(path, (json.dumps(obj, sort_keys=True, indent=2) + "\n").encode())


def read_json(path: Path) -> object:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or symlink JSON evidence: {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def git_identity(repo: Path) -> tuple[str, str]:
    head = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    tree = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD^{tree}"], text=True).strip()
    return head, tree


def run_logged(argv: object, *, cwd: Path, log: Path, env: dict[str, str]) -> tuple[int | None, int]:
    """Return (measured command exit, measured log status); never use a shell."""
    if not isinstance(argv, list) or not argv or any(not isinstance(x, str) or not x for x in argv):
        return None, 1
    if log.exists() or log.is_symlink():
        return None, 1
    try:
        log.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError:
        return None, 1
    try:
        with os.fdopen(fd, "wb") as stream:
            try:
                proc = subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                      stdout=stream, stderr=subprocess.STDOUT, check=False)
                stream.flush()
                os.fsync(stream.fileno())
                return proc.returncode, 0
            except OSError as exc:
                stream.write((f"SPAWN_ERROR={type(exc).__name__}\n").encode())
                stream.flush()
                os.fsync(stream.fileno())
                return 127, 0
            except BaseException:
                return 127, 1
    except OSError:
        return 127, 1


def _child_environment(spec: dict[str, Any]) -> dict[str, str]:
    """Use explicit env values; drop Python/test and DB authority from parent."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    overrides = spec.get("environment", {})
    if not isinstance(overrides, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in overrides.items()):
        raise ValueError("environment must be a string-to-string object")
    forbidden = {"PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTEST_ADDOPTS", "PYTEST_PLUGINS",
                 "AGRISENSE_DB_PATH", "AGRISENCE_DB_PATH", "A3_LANE_PROCESS_DIR", "A3_DB_ASSIGNMENT_ROOT"}
    if forbidden.intersection(overrides):
        raise ValueError("stage spec attempts to set a forbidden caller-controlled variable")
    env.update(overrides)
    return env


def stage_file(stage_dir: Path, relative: object) -> Path:
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise ValueError("stage evidence reference must be a non-empty relative path")
    target = (stage_dir / relative).resolve(strict=False)
    if not target.is_relative_to(stage_dir.resolve(strict=True)):
        raise ValueError("stage evidence reference escapes its private output directory")
    return target


def execute(spec_path: Path) -> tuple[int, dict[str, Any]]:
    spec = read_json(spec_path)
    if not isinstance(spec, dict) or spec.get("schema") != "central-cp01-b-r4-stage-spec-v1":
        raise ValueError("invalid stage spec schema")
    repo = Path(spec["repo"]).resolve(strict=True)
    raw_stage_dir = Path(spec["stage_dir"])
    if raw_stage_dir.is_symlink():
        raise ValueError("stage output directory must not be a symlink")
    stage_dir = raw_stage_dir.resolve(strict=False)
    stage_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    stage_info = stage_dir.stat()
    if not stage_dir.is_dir() or stage_info.st_uid != os.getuid() or stat.S_IMODE(stage_info.st_mode) & 0o077:
        raise ValueError("stage output directory is not private and owned by this process")
    authority = read_json(Path(spec["authority_file"]))
    protocol = Path(__file__).resolve(strict=True)
    actual_head, actual_tree = git_identity(repo)
    auth_errors = authority_issues(authority, head=actual_head, tree=actual_tree,
                                   protocol_sha256=sha256(protocol),
                                   spec_sha256=sha256(spec_path))
    expected_head, expected_tree = spec.get("candidate_head"), spec.get("candidate_tree")
    if actual_head != expected_head or actual_tree != expected_tree:
        auth_errors.append("checkout does not match exact stage candidate subject/tree")
    if isinstance(authority, dict) and authority.get("scope") == "APPLICATION_STAGE":
        if authority.get("attempt_id") == "CENTRAL-INTEGRATION-CP01-B-ARENA-ATTEMPT-002":
            auth_errors.append("historical failed-attempt authority cannot authorize R4 execution")
    elif isinstance(authority, dict) and authority.get("scope") != "NON_APPLICATION_CONTROL":
        auth_errors.append("application command requires fresh APPLICATION_STAGE authority")
    env = _child_environment(spec)
    cwd = Path(spec.get("cwd", str(repo))).resolve(strict=True)
    outputs = {name: stage_dir / name for name in (
        "producer.log", "wrapper-check.log", "verifier.log", "postcondition.log",
        "producer.exit", "logging.exit", "wrapper-check.exit", "verifier.exit",
        "postcondition.exit", "stage.exit", "enclosing.exit", "stage-result.json")}
    wrapper_verdict_path = stage_file(stage_dir, spec.get("wrapper_verdict_file"))
    child_attestation_path = stage_file(stage_dir, spec.get("child_attestation_file"))
    verifier_result_path = stage_file(stage_dir, spec.get("verifier_result_file"))
    postcondition_result_path = stage_file(stage_dir, spec.get("postcondition_result_file"))
    if any(p.exists() or p.is_symlink() for p in outputs.values()):
        raise ValueError("stage output artifacts already exist; use a fresh private stage directory")

    if auth_errors:
        blocked_record = {
            "schema": "central-cp01-b-r4-stage-result-v1",
            "stage_id": spec.get("stage_id"), "candidate_head": actual_head,
            "candidate_tree": actual_tree, "authority_sha256": sha256(Path(spec["authority_file"])),
            "protocol_sha256": sha256(protocol), "dispatch": "BLOCKED_BEFORE_SUBPROCESS",
            "authority_errors": auth_errors,
        }
        write_json(outputs["stage-result.json"], blocked_record)
        atomic_write(outputs["stage.exit"], b"1\\n")
        atomic_write(outputs["enclosing.exit"], b"1\\n")
        return 1, blocked_record

    producer_exit, producer_log = run_logged(spec.get("producer_argv"), cwd=cwd,
                                              log=outputs["producer.log"], env=env)
    wrapper_exit, wrapper_log = run_logged(spec.get("wrapper_check_argv"), cwd=cwd,
                                            log=outputs["wrapper-check.log"], env=env)
    logging_exit = producer_log or wrapper_log
    evidence: dict[str, Any] = {
        "producer_exit": producer_exit,
        "logging_exit": logging_exit,
        "wrapper_exit": wrapper_exit,
        "wrapper_verdict": None,
        "child_attestation": None,
        "verifier_ran": False,
        "verifier_exit": None,
        "verifier_semantic_result": None,
        "postcondition_exit": None,
        "postcondition_result": None,
    }
    try:
        verdict_obj = read_json(wrapper_verdict_path)
        if not isinstance(verdict_obj, dict):
            raise ValueError("wrapper verdict is not an object")
        # Both supported producer formats are explicit. Unknown verdict schemas fail.
        verdict = verdict_obj.get("CP01_WRAPPED_RUN", verdict_obj.get("A3_WRAPPER_FINAL"))
        evidence["wrapper_verdict"] = "PASS" if verdict == "PASS" else "FAIL"
    except (ValueError, OSError, KeyError, json.JSONDecodeError):
        evidence["wrapper_verdict"] = "MISSING_OR_INVALID"
    try:
        evidence["child_attestation"] = read_json(child_attestation_path)
    except (ValueError, OSError, KeyError, json.JSONDecodeError):
        evidence["child_attestation"] = None

    from stage_protocol import verifier_prerequisites
    can_verify, _ = verifier_prerequisites(evidence, auth_errors)
    if can_verify:
        v_exit, v_log = run_logged(spec.get("verifier_argv"), cwd=cwd,
                                   log=outputs["verifier.log"], env=env)
        evidence["verifier_ran"] = True
        evidence["verifier_exit"] = v_exit
        logging_exit = logging_exit or v_log
        try:
            semantic = read_json(verifier_result_path)
            evidence["verifier_semantic_result"] = semantic.get("semantic_result") if isinstance(semantic, dict) else None
        except (ValueError, OSError, KeyError, json.JSONDecodeError):
            evidence["verifier_semantic_result"] = "MISSING_OR_INVALID"
    else:
        evidence["verifier_ran"] = False

    post_exit, post_log = run_logged(spec.get("postcondition_argv"), cwd=cwd,
                                     log=outputs["postcondition.log"], env=env)
    logging_exit = logging_exit or post_log
    evidence["logging_exit"] = logging_exit
    evidence["postcondition_exit"] = post_exit
    try:
        post = read_json(postcondition_result_path)
        evidence["postcondition_result"] = post.get("semantic_result") if isinstance(post, dict) else None
    except (ValueError, OSError, KeyError, json.JSONDecodeError):
        evidence["postcondition_result"] = "MISSING_OR_INVALID"

    for key, value in (("producer.exit", producer_exit), ("logging.exit", logging_exit),
                       ("wrapper-check.exit", wrapper_exit), ("verifier.exit", evidence["verifier_exit"]),
                       ("postcondition.exit", post_exit)):
        if value is not None:
            atomic_write(outputs[key], f"{value}\n".encode())
    decision = evaluate_stage(evidence, auth_errors)
    evidence["enclosing_exit"] = decision.stage_exit
    final_decision = evaluate_stage(evidence, auth_errors)
    record = {
        "schema": "central-cp01-b-r4-stage-result-v1",
        "stage_id": spec.get("stage_id"),
        "candidate_head": actual_head,
        "candidate_tree": actual_tree,
        "authority_sha256": sha256(Path(spec["authority_file"])),
        "protocol_sha256": sha256(protocol),
        "measured": evidence,
        "derived": final_decision.as_dict(),
    }
    write_json(outputs["stage-result.json"], record)
    atomic_write(outputs["stage.exit"], f"{final_decision.stage_exit}\n".encode())
    atomic_write(outputs["enclosing.exit"], f"{final_decision.stage_exit}\n".encode())
    # Re-read every required final status so missing or contradictory records fail.
    stage_exit = int(outputs["stage.exit"].read_text().strip())
    enclosing_exit = int(outputs["enclosing.exit"].read_text().strip())
    if stage_exit != enclosing_exit or stage_exit != final_decision.stage_exit:
        raise RuntimeError("written stage/enclosing exit evidence contradicts the derived result")
    return stage_exit, record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", type=Path, required=True)
    args = parser.parse_args()
    try:
        rc, record = execute(args.spec.resolve(strict=True))
    except Exception as exc:
        print(json.dumps({"stage_driver": "FAIL_CLOSED", "error": f"{type(exc).__name__}: {exc}"}, sort_keys=True), file=sys.stderr)
        return 1
    print(json.dumps({"stage_driver": "PASS" if rc == 0 else "FAIL", "stage_exit": rc,
                      "stage_id": record.get("stage_id"), "result_file": "stage-result.json"}, sort_keys=True))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
