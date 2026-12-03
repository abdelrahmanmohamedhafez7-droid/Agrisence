"""Non-application controls for stage_protocol.py; no app/runtime code imported."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

from stage_protocol import authority_issues, evaluate_stage

HEAD = "1" * 40
TREE = "2" * 40
PROTOCOL_SHA = hashlib.sha256(Path(__file__).with_name("stage_protocol.py").read_bytes()).hexdigest()


def valid_authority():
    return {
        "status": "PASS", "scope": "NON_APPLICATION_CONTROL",
        "attempt_id": "R4-CONTROL-ONLY-NOT-APPLICATION-AUTHORITY",
        "nonce": "synthetic-control-nonce-not-for-dispatch",
        "created_ns": 1, "candidate_head": HEAD, "candidate_tree": TREE,
        "protocol_sha256": PROTOCOL_SHA,
    }


def authority_errors(authority=None):
    return authority_issues(authority if authority is not None else valid_authority(),
                            head=HEAD, tree=TREE, protocol_sha256=PROTOCOL_SHA)


def attestation():
    p = "/tmp/r4-private-assignment/db.sqlite3"
    return {
        "status": "PASS", "assigned_database": p, "environment_database": p,
        "app_database": p, "store_database": p, "pragma_main_database": p,
        "child_pid": 102, "parent_pid": 101, "runtime_sha256": "a" * 64,
        "private_root": "/tmp/r4-private-assignment",
    }


def passing():
    return {
        "producer_exit": 0, "logging_exit": 0, "wrapper_exit": 0,
        "wrapper_verdict": "PASS", "child_attestation": attestation(),
        "verifier_ran": True, "verifier_exit": 0,
        "verifier_semantic_result": "PASS", "postcondition_exit": 0,
        "postcondition_result": "PASS", "enclosing_exit": 0,
    }


def expect(name, condition, details):
    if not condition:
        raise AssertionError(f"{name}: control failed: {details}")
    return {"control": name, "result": "PASS", "details": details}


def run_controls():
    results = []
    auth_err = authority_errors()
    assert not auth_err

    e = passing()
    d = evaluate_stage(e, auth_err)
    results.append(expect("success_producer_and_verifier", d.stage_exit == 0 and d.verifier_may_run, d.as_dict()))

    e = passing(); e.update(producer_exit=1, verifier_ran=False, verifier_exit=None,
                            verifier_semantic_result=None, enclosing_exit=1)
    d = evaluate_stage(e, auth_err)
    results.append(expect("failed_producer", d.stage_exit == 1 and not d.verifier_may_run, d.as_dict()))

    e = passing(); e.update(verifier_exit=7, verifier_semantic_result="FAIL", enclosing_exit=1)
    d = evaluate_stage(e, auth_err)
    results.append(expect("failed_verifier_after_successful_producer", d.stage_exit == 1 and d.verifier_may_run, d.as_dict()))

    for label, change in (
        ("failed_wrapper", {"wrapper_exit": 3, "wrapper_verdict": "FAIL", "verifier_ran": False,
                             "verifier_exit": None, "verifier_semantic_result": None, "enclosing_exit": 1}),
        ("missing_child_attestation", {"child_attestation": None, "verifier_ran": False,
                                        "verifier_exit": None, "verifier_semantic_result": None, "enclosing_exit": 1}),
    ):
        e = passing(); e.update(change)
        d = evaluate_stage(e, auth_err)
        results.append(expect(label, d.stage_exit == 1 and not d.verifier_may_run, d.as_dict()))

    for label, change in (
        ("logging_failure", {"logging_exit": 1, "verifier_ran": False,
                              "verifier_exit": None, "verifier_semantic_result": None, "enclosing_exit": 1}),
        ("postcondition_failure", {"postcondition_exit": 5, "postcondition_result": "FAIL", "enclosing_exit": 1}),
    ):
        e = passing(); e.update(change)
        d = evaluate_stage(e, auth_err)
        results.append(expect(label, d.stage_exit == 1, d.as_dict()))

    e = passing(); del e["logging_exit"]
    d = evaluate_stage(e, auth_err)
    results.append(expect("missing_status_evidence", d.stage_exit == 1, d.as_dict()))
    e = passing(); e["enclosing_exit"] = 1
    d = evaluate_stage(e, auth_err)
    results.append(expect("contradictory_status_evidence", d.stage_exit == 1, d.as_dict()))

    invalid = valid_authority(); invalid["candidate_tree"] = "f" * 40
    invalid_err = authority_errors(invalid)
    e = passing()
    d = evaluate_stage(e, invalid_err)
    results.append(expect("invalid_candidate_authority", bool(invalid_err) and d.stage_exit == 1, d.as_dict()))

    e = passing(); e.update(producer_exit=1, wrapper_exit=3, wrapper_verdict="FAIL",
                            verifier_ran=False, verifier_exit=None,
                            verifier_semantic_result=None, postcondition_exit=0,
                            postcondition_result="PASS", enclosing_exit=1)
    d = evaluate_stage(e, auth_err)
    results.append(expect("failed_prerequisite_blocks_downstream_verifier",
                          not d.verifier_may_run and e["verifier_exit"] is None and d.stage_exit == 1,
                          d.as_dict()))

    return {
        "schema": "central-cp01-b-r4-stage-protocol-controls-v1",
        "scope": "NON_APPLICATION_PROTOCOL_CONTROLS_ONLY",
        "application_code_imported": False,
        "runtime_used": False,
        "authority": "synthetic negative/positive control envelope; NOT dispatch authority",
        "protocol_sha256": PROTOCOL_SHA,
        "controls_passed": len(results),
        "controls_failed": 0,
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = run_controls()
    data = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(data, encoding="utf-8")
    sys.stdout.write(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
