"""Residual B normal-path controls: identity binding and real artifact content checks.

Two things are tested here, and neither can be satisfied by a status string.

1. *Identity binding.* Every mandatory record must carry ``CANDIDATE_HEAD``, ``CANDIDATE_TREE``,
   ``RUN_ID``, ``INVOCATION_ID``, the exact pytest node, the exact parameter case and ``CONTROL_ID``,
   and the verifier must **refuse** a record where any of them is absent. The accepted verifier used
   ``cand not in (None, expected)``, which read absence as consent.

2. *Artifact content.* A control's PASS must depend on decidable facts inside the artifacts it names.
   The checks here are driven through the real verifier entry point against isolated fixture runs, so
   what is measured is the verifier's decision, not this module's opinion.

Nothing here touches the real remote, the real run directory, or another lane's evidence.
"""

from __future__ import annotations

import base64
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve()
A7_ROOT = HERE.parents[2]
_GUESS = HERE.parents[10]
REPO_ROOT = Path(subprocess.run(["git", "-C", str(_GUESS), "rev-parse", "--show-toplevel"],
                                capture_output=True, text=True).stdout.strip() or _GUESS)

CANDIDATE_HEAD = "717fe74918e6f324470cbfc9bd7b45587073ae08"
CANDIDATE_TREE = "502f04d614b78528dfcf4a092193e6657c635c46"
RUN_ID = "a7cp01-run.7JZe7yyS"
INVOCATION_ID = f"{RUN_ID}-producer-1"
NODE = "harness/tests/test_03_negatives.py::test_negative[ A7-N04 ]"
CASE = "[ A7-N04 ]"


def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO_ROOT), *args],
                          capture_output=True, text=True).stdout.strip()


# ---------------------------------------------------------------------------
# fixture construction
# ---------------------------------------------------------------------------
def _envelope(inner: bytes, *, session: str = "session-1") -> bytes:
    """The wire form the boundary sees: canonical content plus its own digest."""
    canonical = json.dumps({"a7_payload_b64": base64.b64encode(inner).decode()},
                           sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return canonical


def _message_record(*, inner: bytes, wire_override_len: int | None = None,
                    topic: str = "a7/trusted/a7/v1/synth-tenant-alpha/synth-node-a/heartbeat",
                    origin: str = "a7/v1/synth-tenant-alpha/synth-node-a/heartbeat",
                    admitted: bool = True, stage: str = "trusted_context.accepted",
                    principal: str = "synth-principal-dev-a", payload_sha: str | None = None,
                    payload_len: int | None = None) -> dict[str, Any]:
    digest = hashlib.sha256(inner).hexdigest()
    return {
        "record": "message",
        "seq": 6,
        "utc": "2026-12-04T00:00:44.000000Z",
        "boundary": "n04",
        "observed": {
            "topic": topic,
            "payload_len": wire_override_len if wire_override_len is not None else len(inner),
            "payload_sha256": payload_sha or digest,
            "qos": 1, "retain": False, "dup": False, "mid": 1,
            "user_properties": [], "other_properties": {},
            "received_utc": "2026-12-04T00:00:43.999000Z",
        },
        "decision": {
            "admitted": admitted, "stage": stage, "reason": "synthetic fixture",
            "f01_outcome": "accepted", "f01_rejection_stage": None, "f01_rejection_reason": None,
            "trusted": {
                "trusted_principal": principal,
                "trusted_node_id": "synth-node-a",
                "trusted_tenant_id": "synth-tenant-alpha",
                "trusted_role": "main",
                "trusted_session_id": "session-1",
                "trusted_source_topic": origin,
            },
        },
        "repeat_observation": None,
        # What the boundary actually writes: the *inner* payload, authenticated as such.
        "raw_b64": base64.b64encode(inner).decode("ascii"),
        "raw_sha256": digest,
        "raw_len": len(inner),
    }


ARTIFACT = "boundaries/n04/journal.jsonl"

ARTIFACT_CHECKS: list[dict[str, Any]] = [
    {"check": "principal", "record_type": "message",
     "field": "decision.trusted.trusted_principal", "expect": "synth-principal-dev-a"},
    {"check": "topic_identity", "record_type": "message",
     "origin_field": "decision.trusted.trusted_source_topic",
     "receiver_field": "observed.topic", "expect_receiver_prefix": "a7/trusted/"},
    {"check": "payload_identity", "record_type": "message"},
    {"check": "boundary_decision", "record_type": "message", "expect_admitted": True,
     "expect_stage": "trusted_context.accepted"},
    {"check": "journal_occurrence", "record_type": "message", "expect_count": 1},
    {"check": "profile", "record_type": "authority", "field": "mode", "expect": "envelope"},
]


def _authority_record() -> dict[str, Any]:
    return {"record": "authority", "seq": 1, "utc": "2026-12-04T00:00:43.000000Z",
            "boundary": "n04", "mode": "envelope", "expected_protocol_version": "a7/v1",
            "trusted_prefix": "a7/trusted/", "validator_sha256": "0" * 64}


def write_run(base: Path, *, records: list[dict[str, Any]] | None = None,
              checks: list[dict[str, Any]] | None = None,
              include_check_map: bool = True) -> Path:
    run = base / RUN_ID
    (run / "boundaries" / "n04").mkdir(parents=True, exist_ok=True)
    body = records if records is not None else [_authority_record(),
                                                _message_record(inner=b'{"a7":1}')]
    (run / ARTIFACT).write_text("".join(json.dumps(r) + "\n" for r in body), encoding="utf-8")
    spec = {
        "control_id": "A7-B-FIXTURE",
        "pytest_node_id": NODE,
        "parameter_case": CASE,
        "expected_invocation_id": INVOCATION_ID,
        "mandatory": True,
        "required_evidence_artifacts": [ARTIFACT],
        "semantics": {"required_observations": {"admitted": True}},
    }
    if include_check_map:
        spec["required_evidence_checks"] = {
            ARTIFACT: checks if checks is not None else ARTIFACT_CHECKS,
        }
    (base / "manifest.json").write_text(json.dumps(
        {"schema": "a7-r3-control-manifest/1", "control_count": 1, "test_node_count": 1,
         "controls": [spec]}, indent=2) + "\n", encoding="utf-8")
    record = {
        "control_id": "A7-B-FIXTURE",
        "node": NODE,
        "parameter_case": CASE,
        "candidate_head": CANDIDATE_HEAD,
        "candidate_tree": CANDIDATE_TREE,
        "run_id": RUN_ID,
        "invocation_id": INVOCATION_ID,
        "status": "PASS",
        "observed": {"admitted": True},
    }
    (base / "controls.json").write_text(json.dumps(
        {"candidate": CANDIDATE_HEAD, "candidate_tree": CANDIDATE_TREE, "run_id": RUN_ID,
         "control_count": 1, "controls": [record]}, indent=2) + "\n", encoding="utf-8")
    return run


def _verdict(base: Path) -> dict[str, Any]:
    from a7h import r3_verify  # noqa: PLC0415

    manifest = json.loads((base / "manifest.json").read_text())
    controls = json.loads((base / "controls.json").read_text())
    v = r3_verify.verify_controls(
        manifest=manifest, controls_json=controls, run_dir=base / RUN_ID,
        expected_candidate=CANDIDATE_HEAD, expected_tree=CANDIDATE_TREE,
        expected_run_id=RUN_ID, expected_invocation_id=INVOCATION_ID)
    return v.as_dict()


# ---------------------------------------------------------------------------
# controls
# ---------------------------------------------------------------------------
def _control(control_id: str, base: Path, mutate: Callable[[], None] | None,
             expected_reason: str | None) -> dict[str, Any]:
    """Build, perturb and verify one isolated fixture run.

    ``expected_reason is None`` means the verdict must be *clean*: this is the positive sibling, and
    without it a refusal proves only that the verifier rejects everything.
    """
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    _CURRENT_BASE[0] = base
    mutate() if mutate is not None else write_run(base)
    verdict = _verdict(base)
    reasons = verdict.get("reasons") or []
    if expected_reason is None:
        ok = bool(verdict.get("ok")) and not reasons
    else:
        ok = (not verdict.get("ok")) and expected_reason in reasons
    return {
        "CONTROL_ID": control_id,
        "STAGE": "normal-path-verification",
        "EXPECTED_REASON": expected_reason or "OK",
        "OBSERVED_REASONS": reasons,
        "REFUSED": ok,
        "CHECKED_ARTIFACT_CHECKS": verdict.get("checked_artifact_checks"),
        "CHECKED_EVIDENCE": verdict.get("checked_evidence"),
        "ISOLATED_FIXTURE": str(base),
    }


def _mutate_record_field(field: str, value: Any) -> Callable[[], None]:
    def apply() -> None:
        # ``BASE`` is rebound per control, so the fixture must be built at the directory the caller
        # is actually using rather than at whatever BASE named when this closure was made.
        write_run(_CURRENT_BASE[0])
        path = _CURRENT_BASE[0] / "controls.json"
        doc = json.loads(path.read_text())
        if value is _DELETE:
            doc["controls"][0].pop(field, None)
        else:
            doc["controls"][0][field] = value
        path.write_text(json.dumps(doc, indent=2) + "\n")
    return apply


_DELETE = object()

BASE = Path("/tmp/a7r3b")
#: The directory of the control currently being built. ``_mutate_record_field`` reads it instead of
#: capturing ``BASE`` at closure-creation time, which would make every mutation target the first
#: control's fixture.
_CURRENT_BASE: list[Path] = [BASE]


def controls() -> list[dict[str, Any]]:
    def corrupted_payload() -> None:
        # The digest and length are internally consistent, but the bytes hash differently from what
        # the record declares - the exact substitution a presence-only check cannot see.
        write_run(_CURRENT_BASE[0])
        record = _message_record(inner=b'{"a7":1}')
        record["raw_b64"] = base64.b64encode(b'{"a7":2}').decode()
        body = [_authority_record(), record]
        (_CURRENT_BASE[0] / RUN_ID / ARTIFACT).write_text("".join(json.dumps(r) + "\n" for r in body))

    def wire_length_mismatch() -> None:
        # observed.payload_len is altered while the inner payload is untouched.
        write_run(_CURRENT_BASE[0], records=[_authority_record(),
                                 _message_record(inner=b'{"a7":1}', wire_override_len=999)])
        # deliberately no expected wire length: this control asserts the check does NOT invent one

    def single_topic() -> None:
        # Origin and receiver are the same topic: a rewrite cannot be distinguished from no rewrite.
        write_run(_CURRENT_BASE[0], records=[_authority_record(), _message_record(
            inner=b'{"a7":1}', origin="a7/v1/synth-tenant-alpha/synth-node-a/heartbeat",
            topic="a7/v1/synth-tenant-alpha/synth-node-a/heartbeat")])

    def wrong_principal() -> None:
        write_run(_CURRENT_BASE[0], records=[_authority_record(),
                                 _message_record(inner=b'{"a7":1}', principal="anonymous")])

    def unattributed_refusal() -> None:
        write_run(_CURRENT_BASE[0], records=[_authority_record(),
                                 _message_record(inner=b'{"a7":1}', admitted=False, stage=None)],
                  checks=[{"check": "boundary_decision", "record_type": "message",
                           "expect_admitted": False}])

    def unchecked_artifact() -> None:
        write_run(_CURRENT_BASE[0], include_check_map=False)

    def unknown_check_name() -> None:
        write_run(_CURRENT_BASE[0], checks=[{"check": "payload_identity_typo", "record_type": "message"}])

    def absent_artifact() -> None:
        write_run(_CURRENT_BASE[0])
        (_CURRENT_BASE[0] / RUN_ID / ARTIFACT).unlink()

    def escaping_artifact() -> None:
        write_run(_CURRENT_BASE[0])
        spec = json.loads((_CURRENT_BASE[0] / "manifest.json").read_text())
        spec["controls"][0]["required_evidence_artifacts"] = ["../../outside.jsonl"]
        (_CURRENT_BASE[0] / "manifest.json").write_text(json.dumps(spec, indent=2))

    return [
        _control("B1-VALID_RECORD_AND_ARTIFACT", BASE / "ok", None, None),
        _control("B2-MISSING_CANDIDATE_HEAD", BASE / "m_head",
                 _mutate_record_field("candidate_head", _DELETE), "WRONG_EXECUTION_IDENTITY"),
        _control("B2-MISSING_CANDIDATE_TREE", BASE / "m_tree",
                 _mutate_record_field("candidate_tree", _DELETE), "WRONG_EXECUTION_IDENTITY"),
        _control("B2-MISSING_RUN_ID", BASE / "m_run",
                 _mutate_record_field("run_id", _DELETE), "WRONG_EXECUTION_IDENTITY"),
        _control("B2-MISSING_INVOCATION_ID", BASE / "m_inv",
                 _mutate_record_field("invocation_id", _DELETE), "WRONG_EXECUTION_IDENTITY"),
        _control("B2-MISSING_PARAMETER_CASE", BASE / "m_case",
                 _mutate_record_field("parameter_case", _DELETE), "CONTROL_RECORD_CASE_UNBOUND"),
        _control("B2-WRONG_CANDIDATE_TREE", BASE / "w_tree",
                 _mutate_record_field("candidate_tree", "0" * 40), "WRONG_EXECUTION_IDENTITY"),
        _control("B2-WRONG_NODE", BASE / "w_node",
                 _mutate_record_field("node", "harness/tests/other.py::test_other[A7-N04]"),
                 "CONTROL_RECORD_NODE_MISMATCH"),
        _control("B4-CORRUPTED_PAYLOAD_BYTES", BASE / "corrupt", corrupted_payload,
                 "EVIDENCE_CONTENT_UNSATISFIED"),
        _control("B4-SINGLE_TOPIC_NO_REWRITE", BASE / "one_topic", single_topic,
                 "EVIDENCE_CONTENT_UNSATISFIED"),
        _control("B4-WRONG_PRINCIPAL", BASE / "principal", wrong_principal,
                 "EVIDENCE_CONTENT_UNSATISFIED"),
        _control("B4-UNATTRIBUTED_REFUSAL", BASE / "nostage", unattributed_refusal,
                 "EVIDENCE_CONTENT_UNSATISFIED"),
        _control("B4-ARTIFACT_WITHOUT_CONTENT_CHECK", BASE / "unchecked", unchecked_artifact,
                 "EVIDENCE_ARTIFACT_UNCHECKED"),
        _control("B4-UNKNOWN_CHECK_NAME", BASE / "unknown", unknown_check_name,
                 "EVIDENCE_ARTIFACT_UNCHECKED"),
        _control("B4-ABSENT_ARTIFACT", BASE / "absent", absent_artifact,
                 "MISSING_REQUIRED_EVIDENCE"),
        _control("B4-ARTIFACT_OUTSIDE_RUN", BASE / "escape", escaping_artifact,
                 "EVIDENCE_ARTIFACT_OUTSIDE_RUN_DIRECTORY"),
        _control("B4-WIRE_LENGTH_NOT_INVENTED", BASE / "wire", wire_length_mismatch, None),
    ]


def main(argv: list[str]) -> int:
    sys.path.insert(0, str(A7_ROOT / "harness"))
    out = Path(argv[1])
    rows = controls()
    clean = [r for r in rows if r["EXPECTED_REASON"] == "OK"]
    refusals = [r for r in rows if r["EXPECTED_REASON"] != "OK"]
    payload = {
        "candidate_head": CANDIDATE_HEAD,
        "candidate_tree": CANDIDATE_TREE,
        "control_count": len(rows),
        "refusal_count": len(refusals),
        "refused_count": sum(1 for r in refusals if r["REFUSED"]),
        "positive_accepted": all(r["REFUSED"] for r in clean),
        "artifact_checks_applied": max(r["CHECKED_ARTIFACT_CHECKS"] or 0 for r in rows),
        "controls": rows,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: payload[k] for k in ("control_count", "refusal_count", "refused_count",
                                              "positive_accepted", "artifact_checks_applied")},
                     indent=2))
    return 0 if payload["refused_count"] == len(refusals) and payload["positive_accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
