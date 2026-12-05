"""Gate C acceptance: the genuine G04-CASES record and its required mutation matrix.

The record verified here is the one the real node actually emitted, copied unchanged from its run
directory. Nothing in this module reconstructs it: ``R03_EMITTED_CONTROLS``-style transcription is
exactly what Central ruled out, so the run directory is read directly.

Each mutation alters one field of that genuine record and is judged by the normal control verifier
under the consumed 165-control manifest. A mutation counts only when the refusal names the predicate
it changed -- otherwise an unrelated failure would be indistinguishable from the one under test.

The stage mutation is deliberately not a rejection-stage requirement: the emitting node is a bare
structural control with no expected rejection stage, so inventing one would test a contract that does
not exist. It mutates the stage attribution *away* from the declared (absent) stage instead.
"""

from __future__ import annotations

import copy
import json
import shutil
import tempfile
from pathlib import Path

from a7h import r3_verify

CONTROL_ID = "A7-R3R1-G04-CASES"


def _load(manifest_path: Path) -> dict:
    manifest = json.loads(Path(manifest_path).read_text())
    for control in manifest["controls"]:
        if control["control_id"] == CONTROL_ID:
            return control
    raise KeyError(f"{CONTROL_ID} not in the consumed manifest")


def _verify(spec: dict, record: dict, run_dir: Path, expected: dict) -> dict:
    scratch = Path(tempfile.mkdtemp(prefix="gate-c-"))
    try:
        # the artifacts the verifier reads alongside the record
        for name in ("collection.txt",):
            src = run_dir / name
            if src.is_file():
                (scratch / name).write_text(src.read_text())
        verdict = r3_verify.verify_controls(
            manifest={"schema": "a7-r3-control-manifest/1", "controls": [spec]},
            controls_json={"controls": [record]},
            run_dir=scratch,
            expected_candidate=expected["candidate_head"],
            expected_tree=expected["candidate_tree"],
            expected_run_id=expected["run_id"],
            expected_invocation_id=expected["invocation_id"],
        )
        return {"ok": verdict.ok, "refused": not verdict.ok,
                "reasons": sorted(verdict.reasons),
                "violations": [f"{v.code}: {v.detail}" for v in verdict.violations]}
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def run(manifest_path: Path, run_dir: Path) -> dict:
    spec = _load(manifest_path)
    emitted = json.loads((Path(run_dir) / "controls.json").read_text())
    record = emitted["controls"][0]
    expected = {
        "candidate_head": record["candidate_head"],
        "candidate_tree": record["candidate_tree"],
        "run_id": record["run_id"],
        "invocation_id": record["invocation_id"],
    }

    cases: dict[str, dict] = {}

    def case(name: str, mutate, expect_reason: str | None, expect_refusal: bool = True,
             expect_detail: str | None = None) -> None:
        candidate = copy.deepcopy(record)
        mutate(candidate)
        result = _verify(spec, candidate, Path(run_dir), expected)
        result["expectation"] = "REFUSED" if expect_refusal else "ACCEPTED"
        result["expected_reason"] = expect_reason
        result["expected_detail"] = expect_detail
        # report every code: a refusal can legitimately be recorded under more than one, and taking
        # the first would misreport a case whose expected code is the second.
        result["observed_reason"] = (",".join(result["reasons"]) if result["reasons"] else "OK")
        # A real no-op means the mutated object still carries the original values. Comparing
        # serialisations of the whole object is not enough: two different objects can serialise
        # identically while the mutation failed to touch the consumed field at all.
        result["genuine_no_op"] = (candidate == record and expect_refusal)
        if expect_refusal:
            detail_ok = (expect_detail is None
                         or any(expect_detail in v for v in result["violations"]))
            result["passed"] = bool(result["refused"] and expect_reason is not None
                                    and expect_reason in result["reasons"]
                                    and detail_ok
                                    and not result["genuine_no_op"])
        else:
            result["passed"] = bool(result["ok"])
        cases[name] = result

    # -- the genuine record, unmutated -------------------------------------------
    case("GENUINE_RECORD_ACCEPTED", lambda r: None, None, expect_refusal=False)

    # -- execution identity -------------------------------------------------------
    case("WRONG_CANDIDATE_HEAD",
         lambda r: r.__setitem__("candidate_head", "f" * 40), "WRONG_EXECUTION_IDENTITY")
    case("WRONG_CANDIDATE_TREE",
         lambda r: r.__setitem__("candidate_tree", "e" * 40), "WRONG_EXECUTION_IDENTITY")
    case("WRONG_RUN_ID",
         lambda r: r.__setitem__("run_id", "some-other-run"), "WRONG_EXECUTION_IDENTITY")
    case("WRONG_INVOCATION_ID",
         lambda r: r.__setitem__("invocation_id", "some-other-producer"), "WRONG_EXECUTION_IDENTITY")

    # -- case attribution ---------------------------------------------------------
    observed = record["observed"]

    def wrong_case_count(r):
        # cardinality only: a duplicated case keeps the identities a substitution of the same size,
        # so the refusal can only come from the count predicate
        r["observed"]["swapped_nodes"] = r["observed"]["swapped_nodes"] + [
            r["observed"]["swapped_nodes"][0]]

    case("WRONG_CASE_COUNT", wrong_case_count, "CONTRADICTORY_TEST_AND_SEMANTIC_RESULT")

    def wrong_case_identity(r):
        # same cardinality, different membership: only identity reconciliation can see this
        r["observed"]["swapped_nodes"] = [n.replace("C-3", "Z-9")
                                          for n in r["observed"]["swapped_nodes"]]

    case("WRONG_CASE_IDENTITY", wrong_case_identity, "CONTRADICTORY_TEST_AND_SEMANTIC_RESULT")

    def wrong_missing_case(r):
        # drop the attribution of the case that failed to reconcile
        sub = r["observed"]["swapped"]["violations"]
        r["observed"]["swapped"]["violations"] = [v for v in sub
                                                  if v.get("code") != "MISSING_REQUIRED_TEST"]

    case("WRONG_MISSING_CASE_ATTRIBUTION", wrong_missing_case,
         "CONTRADICTORY_TEST_AND_SEMANTIC_RESULT",
         expect_detail="exactly the missing case identities")

    def wrong_unexpected_case(r):
        sub = r["observed"]["swapped"]["violations"]
        r["observed"]["swapped"]["violations"] = [v for v in sub
                                                  if v.get("code") != "UNEXPECTED_TEST_NODE"]

    case("WRONG_UNEXPECTED_CASE_ATTRIBUTION", wrong_unexpected_case,
         "CONTRADICTORY_TEST_AND_SEMANTIC_RESULT",
         expect_detail="exactly the unexpected case identities")

    def wrong_refusal_reason(r):
        # the rule reads the violation CODES, not the derived `reasons` list; retargeting `reasons`
        # would leave the consumed field untouched and prove nothing
        for v in r["observed"]["swapped"]["violations"]:
            if v.get("code") == "MISSING_REQUIRED_TEST":
                v["code"] = "SOME_OTHER_REASON"

    case("WRONG_REQUIRED_REFUSAL_REASON", wrong_refusal_reason,
         "MISSING_REQUIRED_CAUSAL_OBSERVATION")

    # -- contradiction ------------------------------------------------------------
    def contradictory_outcome(r):
        # the swapped collection now claims to have been accepted
        r["observed"]["swapped"]["ok"] = True

    case("CONTRADICTORY_OUTCOME", contradictory_outcome, "MISSING_REQUIRED_CAUSAL_OBSERVATION")

    # -- evidence type ------------------------------------------------------------
    def wrong_evidence_type(r):
        r["observed"]["good_nodes"] = "not-a-list"

    case("WRONG_EVIDENCE_TYPE", wrong_evidence_type, "MISSING_REQUIRED_CAUSAL_OBSERVATION")

    # -- stage: bare structural node, so the applicable stage contract is "none declared" ----
    def wrong_applicable_stage(r):
        # this node's manifest entry declares no expected rejection stage; attributing one is the
        # mutation. Inventing a required stage would be testing a contract that does not exist.
        r["causal_stage"] = "tls_layer"

    # the node declares no required stage, so the refusal for attributing one is the stage waiver
    case("WRONG_APPLICABLE_STAGE", wrong_applicable_stage, "CONTRADICTORY_TEST_AND_SEMANTIC_RESULT")

    return {
        "manifest_path": str(manifest_path),
        "run_dir": str(run_dir),
        "control_id": CONTROL_ID,
        "record": record,
        "expected_identities": expected,
        "cases": cases,
        "all_passed": all(c["passed"] for c in cases.values()),
        "failed": [k for k, c in cases.items() if not c["passed"]],
    }


if __name__ == "__main__":
    import sys
    out = run(Path(sys.argv[1]), Path(sys.argv[2]))
    for key, c in out["cases"].items():
        print(f"{'PASS' if c['passed'] else 'FAIL'} {key:36s} {c['expectation']:9s} "
              f"got={c['observed_reason']}")
    print("\nall passed:", out["all_passed"])
    if out["failed"]:
        print("failed:", out["failed"])
