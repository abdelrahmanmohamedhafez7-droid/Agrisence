"""Gate B acceptance: the expiry authority helper, reached through the real verifier.

The residual Central identified is specific: ``r2_authority`` existed and its own tests passed, but
the normal verifier still did ``if not corrected:`` -- any truthy value satisfied a causal-isolation
claim. A helper nothing in the consumed path calls is not a connected implementation.

Every case below therefore goes through ``r3_verify.verify_controls`` for the real
``A7-R2R1-G03``-family contract, and the verdict is the verifier's. Nothing here calls the helper
directly to *decide* an outcome; the helper is only ever reached via the record's own field.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import tempfile
from pathlib import Path

from a7h import r2_authority, r3_verify

#: Contract that carries the expiry qualification and the corrected-authority hook.
CONTRACT_ID = "A7-R2R1-G03C"


def _find_contract(manifest: dict, cid: str) -> dict:
    for control in manifest["controls"]:
        if control["control_id"] == cid:
            return control
    raise KeyError(f"{cid} is not in the consumed manifest")


JOURNAL_PATH = "boundaries/r1-r2r1-exp-late/journal.jsonl"

#: A retained delivery whose absence is explained by expiry: elapsed past the published limit.
#: This is the shape the shipped `retention` check reads -- an elapsed/limit relation, not a boolean.
JOURNAL_ROWS = [
    {"seq": 1, "record": "message", "retain": True, "elapsed_s": 4.0, "limit_s": 3.0,
     "topic": "nodes/a/telemetry", "decision": {"admitted": True}},
]


def _baseline(contract: dict, authority_ref) -> dict:
    """A record that reproduces the qualified *historical* observation, not causal proof.

    The shape is the one the shipped contract actually consumes: the present-field list, the
    disposition labels, and the expiry interval the claim depends on.
    """
    expiring_sha = "1" * 64
    control_sha = "2" * 64
    disposition = {
        # the historical experiment really did publish twice to one topic; this record reproduces
        # that non-causal classification, which is the qualified state
        "causal_isolation_achieved": False,
        "SAME_TOPIC_OVERWRITE_CONFOUNDING": True,
        "CAUSAL_BROKER_EXPIRY_NOT_ESTABLISHED_BY_THIS_EXPERIMENT": True,
        "classification": "EXPIRY_CAUSAL_VERIFICATION_NOT_ESTABLISHED",
        "reason": "SAME_TOPIC_OVERWRITE_CONFOUNDING",
        # the confounder must be named in the disposition itself, not merely implied by a label
        "source_basis": {"late_read": "the retained store holds only the superseding/latest value "
                                      "for the rewritten topic"},
    }
    record = {
        "control_id": CONTRACT_ID,
        "node": contract["pytest_node_id"],
        "status": "PASS",
        "candidate_head": "c" * 40,
        "candidate_tree": "d" * 40,
        "run_id": "gate-b-fixture",
        "invocation_id": "gate-b-producer-1",
        "causal_stage": contract.get("expected_causal_rejection_stage"),
        "observed": {
            "disposition": disposition,
            "early_delivery": {"retain": True, "raw_sha256": expiring_sha, "admitted": True},
            # the late observer retained the *comparison* value and nothing for the expiring topic;
            # a non-empty list is required for the field to be present at all
            "late_observer": {"retained_shas": [control_sha], "admitted_sentinel": True},
            "control_payload_sha256": control_sha,
            "expiring_payload": {"raw_sha256": expiring_sha, "message_expiry_interval": 3},
        },
        "evidence": {},
    }
    if authority_ref is not None:
        record["observed"]["corrected_expiry_experiment"] = authority_ref
    return record


def _verify(contract: dict, record: dict, evidence_root: Path, *,
            foreign_cwd: bool = False, unmodified: bool = True) -> dict:
    """Judge one record with the normal full verifier.

    ``foreign_cwd`` enters an unrelated working directory *before* the verifier is invoked and stays
    there for the whole invocation, so any cwd-relative resolution inside the verifier happens in the
    foreign directory. Computing a resolved path outside and then changing directory would prove
    nothing about the code under test.

    ``unmodified`` keeps the published contract exactly as consumed; the evidence root is not
    injected, so what is exercised is the shipped resolution path.
    """
    run_dir = Path(tempfile.mkdtemp(prefix="gate-b-"))
    cwd_before = os.getcwd()
    foreign_dir = None
    try:
        journal = run_dir / JOURNAL_PATH
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text("".join(json.dumps(r) + "\n" for r in JOURNAL_ROWS))
        # the helper resolves the authority root from the contract, exactly as the shipped
        # implementation does; the fixture root is injected the same way
        contract = copy.deepcopy(contract)
        rule = next(r for r in contract["semantics"]["semantic_rules"]
                    if r["rule"] == "expiry_qualification_preserved")
        if not unmodified:
            rule["authority_evidence_base"] = str(evidence_root.parent)
            rule["authority_evidence_root"] = evidence_root.name
        if foreign_cwd:
            foreign_dir = tempfile.mkdtemp(prefix="gate-b-foreign-cwd-")
            os.chdir(foreign_dir)
        verdict = r3_verify.verify_controls(
            manifest={"schema": "a7-r3-control-manifest/1", "controls": [contract]},
            controls_json={"controls": [record]},
            run_dir=run_dir,
            expected_candidate=record["candidate_head"],
            expected_tree=record["candidate_tree"],
            expected_run_id=record["run_id"],
            expected_invocation_id=record["invocation_id"],
        )
        return {"ok": verdict.ok, "refused": not verdict.ok,
                "reasons": sorted(verdict.reasons),
                "violations": [f"{v.code}: {v.detail}" for v in verdict.violations],
                "authority_refusals": [v.evidence.get("authority_refusal")
                                       for v in verdict.violations
                                       if v.evidence.get("authority_refusal")],
                "authority_scope": [s for s in verdict.content_scope.get(CONTRACT_ID, [])
                                    if "corrected_expiry_authority" in str(s)],
                "cwd_during_verification": os.getcwd()}
    finally:
        os.chdir(cwd_before)
        shutil.rmtree(run_dir, ignore_errors=True)
        if foreign_dir:
            shutil.rmtree(foreign_dir, ignore_errors=True)


def run(manifest_path: Path, evidence_root: Path) -> dict:
    manifest = json.loads(Path(manifest_path).read_text())
    contract = _find_contract(manifest, CONTRACT_ID)
    cases: dict[str, dict] = {}

    accepted_ref = r2_authority.accepted_reference()

    def case(name, record, expect_refusal, expect_reason=None):
        result = _verify(contract, record, Path(evidence_root), unmodified=False)
        result["expectation"] = "REFUSED" if expect_refusal else "ACCEPTED"
        result["expected_reason"] = expect_reason
        result["observed_refusal"] = (result["authority_refusals"][0]
                                      if result["authority_refusals"] else
                                      (result["reasons"][0] if result["reasons"] else None))
        if expect_refusal:
            # A refusal only counts if the *specific* refusal Central named is what fired. Matching
            # the generic verdict code would let any unrelated failure stand in for the predicate
            # under test.
            result["passed"] = bool(result["refused"] and expect_reason is not None
                                    and expect_reason in result["observed_refusal"])
        else:
            result["passed"] = bool(result["ok"])
        cases[name] = result

    # -- the qualified historical observation, still non-causal -------------------
    case("QUALIFIED_HISTORICAL_RECORD", _baseline(contract, None), expect_refusal=False)

    # -- a genuine, fully-identified corrected authority --------------------------
    case("VALID_SEPARATE_CORRECTED_AUTHORITY", _baseline(contract, accepted_ref),
         expect_refusal=False)

    # -- arbitrary truthy reference: the exact defect Central named ---------------
    case("ARBITRARY_TRUTHY_REFERENCE", _baseline(contract, "yes"), expect_refusal=True,
         expect_reason="ARBITRARY_TRUTHY_REFERENCE_REFUSED")

    # -- a reference missing a required identity ----------------------------------
    partial = dict(accepted_ref)
    partial.pop("node", None)
    case("MISSING_REQUIRED_REFERENCE_IDENTITY", _baseline(contract, partial), expect_refusal=True,
         expect_reason="MISSING_REQUIRED_REFERENCE_IDENTITY")

    # -- wrong candidate / run / control ------------------------------------------
    wrong_cand = dict(accepted_ref, candidate="a5e26bbab77b85239baec0049af5759d0f5b05fa")
    case("WRONG_CANDIDATE", _baseline(contract, wrong_cand), expect_refusal=True,
         expect_reason="WRONG_CANDIDATE")
    wrong_run = dict(accepted_ref, run_id="r2r2-final-narrow-closure.attempt-01")
    case("WRONG_RUN", _baseline(contract, wrong_run), expect_refusal=True,
         expect_reason="WRONG_RUN_OR_CONTROL")
    wrong_control = dict(accepted_ref, control_id="A7-R2R2-G04")
    case("WRONG_CONTROL", _baseline(contract, wrong_control), expect_refusal=True,
         expect_reason="WRONG_RUN_OR_CONTROL")

    # -- wrong evidence path / digest ---------------------------------------------
    wrong_digest = dict(accepted_ref)
    wrong_digest["evidence_digests"] = dict(accepted_ref["evidence_digests"])
    wrong_digest["evidence_digests"]["focused_execution/controls.json"] = "0" * 64
    case("WRONG_EVIDENCE_DIGEST", _baseline(contract, wrong_digest), expect_refusal=True,
         expect_reason="EVIDENCE_DIGEST_MISMATCH")

    # a digest that is valid but bound to the *other* evidence object must not satisfy this one
    swapped = dict(accepted_ref)
    paths = list(accepted_ref["evidence_digests"])
    swapped["evidence_digests"] = {
        paths[0]: accepted_ref["evidence_digests"][paths[1]],
        paths[1]: accepted_ref["evidence_digests"][paths[0]],
    }
    case("WRONG_EVIDENCE_PATH_BINDING", _baseline(contract, swapped), expect_refusal=True,
         expect_reason="EVIDENCE_DIGEST_MISMATCH")

    # -- the confounded experiment must never be upgraded to causal proof --------
    confounded = _baseline(contract, accepted_ref)
    confounded["observed"]["disposition"]["causal_isolation_achieved"] = True
    # accepted authority + a causal claim: the reference resolves, so the refusal must come from the
    # confounded-experiment contract itself rather than from authority resolution
    case("HISTORICAL_CAUSAL_ISOLATION_CLAIM", confounded, expect_refusal=True,
         expect_reason="MISSING_REQUIRED_CAUSAL_OBSERVATION")

    # -- B01: the trusted repository anchor, proven through the unmodified manifest ----
    # These cases do not inject ``authority_evidence_base``. They drive the contract exactly as it is
    # published, and they do NOT call the authority helper directly: a helper-only invocation proves
    # the helper. What has to hold is that the *normal full verifier* resolves the authority, because
    # that is the path a real record travels. The earlier version of this block called
    # ``retrieve_expiry_authority`` itself, and computed ``resolved`` before entering the foreign
    # working directory, so the directory change could not have affected resolution even in principle.
    def unmodified_case(name, reference, expect_refusal, expect_reason=None, *, foreign_cwd=False):
        """Judge a record with the full verifier, optionally from an unrelated working directory."""
        contract_u = _find_contract(manifest, CONTRACT_ID)
        record = _baseline(contract_u, reference)
        result = _verify(contract_u, record, Path(evidence_root), foreign_cwd=foreign_cwd)
        result["expectation"] = "REFUSED" if expect_refusal else "ACCEPTED"
        result["expected_reason"] = expect_reason
        result["foreign_cwd"] = foreign_cwd
        result["cwd_during_verification"] = result.get("cwd_during_verification")
        result["observed_refusal"] = (result["authority_refusals"][0]
                                      if result["authority_refusals"] else
                                      (result["reasons"][0] if result["reasons"] else None))
        if expect_refusal:
            # a refusal counts only when the predicate Central named is the one that fired
            result["passed"] = bool(result["refused"] and expect_reason is not None
                                    and expect_reason in str(result["observed_refusal"]))
        else:
            result["passed"] = bool(result["ok"])
        cases[name] = result

    unmodified_case("VALID_CORRECTED_AUTHORITY", accepted_ref, expect_refusal=False)
    unmodified_case("VALID_AUTHORITY_FROM_FOREIGN_WORKING_DIRECTORY", accepted_ref,
                    expect_refusal=False, foreign_cwd=True)
    unmodified_case("VALID_AUTHORITY_FROM_DIFFERENT_WORKING_DIRECTORY", accepted_ref,
                    expect_refusal=False, foreign_cwd=True)

    no_identity = dict(accepted_ref)
    for key in ("candidate", "tree", "parent", "publication", "run_id", "control_id", "node"):
        no_identity.pop(key, None)
    unmodified_case("MISSING_REQUIRED_AUTHORITY", no_identity, expect_refusal=True,
                    expect_reason="WRONG_CANDIDATE")

    for field, value in (("publication", "0" * 40), ("parent", "1" * 40),
                         ("publication", "b06ff9c")):
        altered = dict(accepted_ref, **{field: value})
        unmodified_case(f"WRONG_FULL_PUBLICATION_IDENTITY__{field}__{value[:7]}", altered,
                        expect_refusal=True, expect_reason="WRONG_RUN_OR_CONTROL")

    wrong_digest_b01 = dict(accepted_ref)
    wrong_digest_b01["evidence_digests"] = dict(accepted_ref["evidence_digests"])
    wrong_digest_b01["evidence_digests"]["focused_execution/controls.json"] = "f" * 64
    unmodified_case("WRONG_EVIDENCE_DIGEST__UNMODIFIED_MANIFEST", wrong_digest_b01,
                    expect_refusal=True, expect_reason="EVIDENCE_DIGEST_MISMATCH")

    # -- a missing evidence root cannot resolve an authority ---------------------
    missing_root = Path(tempfile.mkdtemp(prefix="gate-b-empty-"))
    try:
        result = _verify(contract, _baseline(contract, accepted_ref), missing_root,
                         unmodified=False)
        result["expectation"] = "REFUSED"
        result["expected_reason"] = "EXPIRY_EVIDENCE_ROOT_ABSENT"
        refusals = [v.evidence.get("authority_refusal") for v in []
                    ] or result["authority_refusals"]
        result["observed_refusal"] = refusals[0] if refusals else None
        result["passed"] = bool(result["refused"]
                                and "EXPIRY_EVIDENCE_ROOT_ABSENT" in str(result["observed_refusal"]))
        cases["MISSING_EVIDENCE_ROOT"] = result
    finally:
        shutil.rmtree(missing_root, ignore_errors=True)

    return {
        "contract": CONTRACT_ID,
        "consuming_path": "r3_verify._apply_rule::expiry_qualification_preserved -> r2_authority",
        "evidence_root": str(evidence_root),
        "cases": cases,
        "all_passed": all(c["passed"] for c in cases.values()),
        "failed": [k for k, c in cases.items() if not c["passed"]],
    }


if __name__ == "__main__":
    import sys
    out = run(Path(sys.argv[1]), Path(sys.argv[2]))
    for key, c in out["cases"].items():
        print(f"{'PASS' if c['passed'] else 'FAIL'} {key:40s} {c['expectation']:9s} "
              f"reasons={c['reasons']}")
    print("\nall passed:", out["all_passed"])
    if out["failed"]:
        print("failed:", out["failed"])
