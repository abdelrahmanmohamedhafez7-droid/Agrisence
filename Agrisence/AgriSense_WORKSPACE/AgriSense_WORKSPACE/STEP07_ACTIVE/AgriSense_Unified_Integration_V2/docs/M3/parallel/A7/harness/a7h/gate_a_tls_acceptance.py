"""Gate A acceptance: the actual TLS consuming rule, through deterministic fixtures.

Every case below is fed to the *real* consumed verifier (``r3_verify._verify_one`` via
``verify_controls``) using the contract this repository actually ships for the control. No rule is
simulated and no verdict is written here by hand.

Two disciplines make these causal rather than decorative:

1. **Only the named predicate changes.** Each mutation alters exactly the field under test and
   leaves every other required positive condition intact, so a refusal cannot be satisfied by an
   unrelated predicate collapsing.

2. **The refusal must name its predicate.** The contract maps each field to the predicate code it is
   refused under, so ``WRONG_LISTENER_IDENTITY`` is only a success if the verdict carries
   ``REFUSED_FOR_LISTENER_IDENTITY`` -- not merely "something failed".

The historical defect this replaces: ``OUTSIDE_OBSERVATION_WINDOW`` previously deleted the required
diagnostic text, so it demonstrated diagnostic-content refusal and was recorded as a window refusal.
Here the window case keeps valid diagnostic text and moves only the window.
"""

from __future__ import annotations

import copy
import json
import shutil
import tempfile
from pathlib import Path

from a7h import r3_verify

#: The real recorded diagnostics, as the qualified development run emitted them. Used as the
#: *content* only; no live broker was run and none is claimed.
RECORDED = {
    "A7-T04": "2026-12-02T20:19:30: Client connection from 127.0.0.1 failed: "
              "error:0A00010B:SSL routines::wrong version number",
    "A7-T06": "2026-12-02T20:19:33: OpenSSL Error[0]: error:0A0000C7:SSL routines::"
              "peer did not return a certificate",
    "A7-T07": "2026-12-02T20:19:36: OpenSSL Error[0]: error:0A000086:SSL routines::"
              "certificate verify failed",
}


def _real_emitter_identity(attribution: dict) -> dict:
    """Identities exactly as the shipped emitter produces them for this listener.

    Calls ``test_04_tls._diagnostic_attribution`` with a broker named the way conftest builds the
    broker these controls connect to. Nothing here is asserted by hand: if the emitter changes its
    identity format, this follows it.
    """
    import sys
    from pathlib import Path
    from a7h.infra import BrokerSpec, ListenerSpec

    harness = Path(__file__).resolve().parents[1]
    for extra in (harness, harness / "tests"):
        if str(extra) not in sys.path:
            sys.path.insert(0, str(extra))
    import test_04_tls

    spec = BrokerSpec(name="tls", listeners=(ListenerSpec(port=1, kind="tls"),),
                      password_file=None, acl_file=Path("/dev/null"))
    broker = type("_EmittedBroker", (), {"spec": spec})()
    emitted = test_04_tls._diagnostic_attribution(
        broker, listener_index=attribution["listener_index"],
        listener_kind=attribution["listener_kind"], attempted="shape probe", client_id="shape-probe",
        mark=0, lines=["probe"], line_offsets=[0])
    # the emitter echoes back only the identity strings it composes; index/kind are its inputs
    for key in ("broker_identity", "listener_identity"):
        if emitted[key] != attribution.get(key):
            raise SystemExit(
                f"emitter/manifest disagreement on {key}: emitter={emitted[key]!r} "
                f"manifest={attribution.get(key)!r}")
    return emitted


def _baseline_record(cid: str, contract: dict) -> dict:
    """A record that satisfies the shipped contract, with genuinely consistent measured offsets."""
    attribution = _tls_rule(contract)["attribution_fields"]
    line = RECORDED[cid]
    # a real log position the line was observed at, and a window that exactly covers it
    start = 4096
    window = {"from_log_offset": start, "to_log_offset": start + len(line),
              "byte_span": len(line), "line_count": 1,
              "offset_units": "character offsets in the broker log"}
    # Derive broker/listener identity from the *real* emitter rather than restating it here. When
    # this dict was hand-written, the harness agreed with the manifest about a broker name
    # ("envelope_tls") that no emitter can produce, and both were wrong together.
    _emitted = _real_emitter_identity(attribution)
    observed = {
        "listener_kind": attribution["listener_kind"],
        "broker_identity": _emitted["broker_identity"],
        "listener_index": attribution["listener_index"],
        "broker_attribution": attribution["broker_attribution"],
        "connection_identity": attribution["connection_identity"],
        "listener_identity": _emitted["listener_identity"],
        "attempt_description": "the attempt this identity belongs to",
        "observation_window": window,
        "connected": False,
        "admitted": False,
    }
    # the control-specific positive observations the shipped contract also requires
    for key, want in (contract.get("required_observations") or {}).items():
        observed.setdefault(key, want)
    if cid == "A7-T04":
        observed.setdefault("broker_reported_tls_failure", True)
        observed["broker_tls_log_lines"] = 1
    if cid == "A7-T06":
        observed["broker_required_client_certificate"] = True
        observed["broker_required_client_certificate_lines"] = 1
        observed["client_certificate_presented"] = False
        observed["broker_certificate_verify_failure_present"] = False
        observed["attempted_connection"] = ("connect to an mTLS listener presenting no client "
                                            "certificate")
    if cid == "A7-T07":
        observed["broker_rejected_untrusted_client_ca"] = True
        observed["broker_untrusted_ca_lines"] = 1
        observed["client_certificate_presented"] = True
        observed["broker_missing_certificate_present"] = False
        observed["attempted_connection"] = ("connect to an mTLS listener presenting a certificate "
                                            "from an untrusted CA")
    return {
        "control_id": cid,
        "node": contract["pytest_node_id"],
        "status": "PASS",
        "candidate_head": "a" * 40,
        "candidate_tree": "b" * 40,
        "run_id": "gate-a-fixture",
        "invocation_id": "gate-a-producer-1",
        "causal_stage": contract["expected_causal_rejection_stage"],
        "observed": observed,
        # the ACTUAL emitter shape: positions travel with the lines, in the evidence channel
        "evidence": {"broker_lines": [line], "diagnostic_line_offsets": [start]},
    }


def _verify(cid: str, contract: dict, record: dict) -> dict:
    run_dir = Path(tempfile.mkdtemp(prefix="gate-a-"))
    try:
        verdict = r3_verify.verify_controls(
            manifest={"schema": "a7-r3-control-manifest/1", "controls": [contract]},
            controls_json={"controls": [record]},
            run_dir=run_dir,
            expected_candidate=record["candidate_head"],
            expected_tree=record["candidate_tree"],
            expected_run_id=record["run_id"],
            expected_invocation_id=record["invocation_id"],
        )
        predicates = sorted({v.evidence.get("predicate")
                             for v in verdict.violations
                             if v.evidence.get("predicate")})
        return {"ok": verdict.ok, "refused": not verdict.ok,
                "reasons": sorted(verdict.reasons), "predicates": predicates,
                "violations": [f"{v.code}: {v.detail}" for v in verdict.violations]}
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


def _tls_rule(contract: dict) -> dict:
    return next(r for r in contract["semantics"]["semantic_rules"]
                if r["rule"] == "tls_diagnostic_content")


def run(manifest_path: Path) -> dict:
    manifest = json.loads(Path(manifest_path).read_text())
    by_id = {c["control_id"]: c for c in manifest["controls"]}
    cases: dict[str, dict] = {}

    for cid in ("A7-T04", "A7-T06", "A7-T07"):
        contract = by_id[cid]
        base = _baseline_record(cid, contract)

        def case(name: str, mutate, *, expect_predicate: str, expect_refusal: bool = True) -> None:
            record = copy.deepcopy(base)
            mutate(record)
            observed, evidence = record["observed"], record["evidence"]
            result = _verify(cid, contract, record)
            result["control"] = cid
            result["expectation"] = ("REFUSED" if expect_refusal else "ACCEPTED")
            result["expected_predicate"] = expect_predicate
            # a mutation that changed nothing proves nothing
            unchanged = json.dumps(record, sort_keys=True) == json.dumps(base, sort_keys=True)
            # For a mutation, "nothing changed" means the proof is void. For the positive
            # acceptance case, being unchanged is the entire point.
            result["genuine_no_op"] = bool(unchanged and expect_refusal)
            result["predicate_satisfied"] = (expect_predicate in result["predicates"]
                                             if expect_refusal else result["ok"])
            result["passed"] = bool(result["predicate_satisfied"]
                                    and result["refused"] == expect_refusal
                                    and not result["genuine_no_op"])
            key = f"{name}__{cid}"
            cases[key] = result

        # -- accepted baseline -----------------------------------------------------
        case("VALID_ATTRIBUTED_DIAGNOSTIC", lambda r: None,
             expect_predicate="ACCEPTED", expect_refusal=False)

        # -- listener identity ONLY: the index and kind are untouched, so the refusal cannot be
        #    explained by a changed index or a changed listener kind.
        def wrong_listener(r):
            # a genuinely different identity string, while the index and kind stay correct. The
            # first attempt rebuilt the identity from the unchanged index and kind, which reproduced
            # the original string exactly -- a no-op that would have "passed" as a refusal had an
            # unrelated predicate been failing.
            idx, kind = r["observed"]["listener_index"], r["observed"]["listener_kind"]
            # a different listener, built in the emitter's own format rather than an invented one
            r["observed"]["listener_identity"] = (
                f"{r['observed']['broker_identity']}:listener[{idx + 1}]:{kind}")
            # assert the mutation is identity-only: if it also moved the index or the kind, a refusal
            # could be earned by the wrong causal predicate and this case would prove nothing.
            assert r["observed"]["listener_index"] == idx, "index must not move"
            assert r["observed"]["listener_kind"] == kind, "kind must not move"
        case("WRONG_LISTENER_IDENTITY_ONLY", wrong_listener,
             expect_predicate="REFUSED_FOR_LISTENER_IDENTITY")

        # -- connection identity: a different attempt's identity, same diagnostic ---
        case("WRONG_CONNECTION_IDENTITY",
             lambda r: r["observed"].__setitem__("connection_identity", "a7-some-other-attempt"),
             expect_predicate="REFUSED_FOR_CONNECTION_IDENTITY")

        # -- window: valid diagnostic text, window moved off the recorded lines -----
        def outside_window(r):
            # the diagnostic content AND its measured positions stay exactly as emitted; only the
            # window moves away from them. Deleting the content here (as an earlier version did)
            # would demonstrate content refusal and be recorded as a window refusal.
            start = 900_000
            r["observed"]["observation_window"] = {
                "from_log_offset": start, "to_log_offset": start + len(RECORDED[cid]),
                "byte_span": len(RECORDED[cid]), "line_count": 1,
                "offset_units": "character offsets in the broker log"}
        case("VALID_DIAGNOSTIC_OUTSIDE_WINDOW", outside_window,
             expect_predicate="REFUSED_FOR_POSITIONS")

        # -- count: a duplicated line, content and window otherwise valid -----------
        def wrong_count(r):
            r["evidence"]["broker_lines"] = [RECORDED[cid], RECORDED[cid]]
            r["evidence"]["diagnostic_line_offsets"] = [4096, 4096 + len(RECORDED[cid])]
            start = 4096
            r["observed"]["observation_window"] = {
                "from_log_offset": start,
                "to_log_offset": start + 2 * len(RECORDED[cid]),
                "byte_span": 2 * len(RECORDED[cid]), "line_count": 2,
                "offset_units": "character offsets in the broker log"}
        case("INCORRECT_DIAGNOSTIC_COUNT", wrong_count,
             expect_predicate="REFUSED_FOR_COUNT")

        # -- cause: another control's real diagnostic, everything else valid --------
        other = "A7-T07" if cid != "A7-T07" else "A7-T06"
        def wrong_cause(r):
            other_line = RECORDED[other]
            r["evidence"]["broker_lines"] = [other_line]
            r["evidence"]["diagnostic_line_offsets"] = [4096]
            r["observed"]["observation_window"] = {
                "from_log_offset": 4096, "to_log_offset": 4096 + len(other_line),
                "byte_span": len(other_line), "line_count": 1,
                "offset_units": "character offsets in the broker log"}
        case("WRONG_DIAGNOSTIC_CAUSE", wrong_cause,
             expect_predicate="REFUSED_FOR_CAUSE")

        # -- missing: no diagnostic content at all ---------------------------------
        def missing(r):
            r["evidence"]["broker_lines"] = []
            r["evidence"]["diagnostic_line_offsets"] = []
        case("MISSING_DIAGNOSTIC", missing,
             expect_predicate="REFUSED_FOR_MISSING_EVIDENCE")

        # -- A01: positions are REQUIRED, strictly typed, complete and contained ----
        case("MISSING_DIAGNOSTIC_POSITIONS",
             lambda r: r["evidence"].pop("diagnostic_line_offsets", None),
             expect_predicate="REFUSED_FOR_POSITIONS")

        case("WRONG_POSITION_FIELD_LOCATION",
             lambda r: (r["evidence"].pop("diagnostic_line_offsets", None),
                        r["observed"].__setitem__("diagnostic_line_offsets", [4096])),
             expect_predicate="REFUSED_FOR_POSITIONS")

        case("INVALID_POSITION_TYPE",
             lambda r: r["evidence"].__setitem__("diagnostic_line_offsets", ["4096"]),
             expect_predicate="REFUSED_FOR_POSITIONS")

        case("POSITION_COUNT_MISMATCH",
             lambda r: r["evidence"].__setitem__("diagnostic_line_offsets", [4096, 4097]),
             expect_predicate="REFUSED_FOR_POSITIONS")

    summary = {
        "manifest_path": str(manifest_path),
        "consumed_rule": "r3_verify._apply_rule::tls_diagnostic_content",
        "cases": cases,
        "all_passed": all(c["passed"] for c in cases.values()),
        "failed": [k for k, c in cases.items() if not c["passed"]],
    }
    return summary


if __name__ == "__main__":
    import sys
    out = run(Path(sys.argv[1]))
    for key, c in out["cases"].items():
        status = "PASS" if c["passed"] else "FAIL"
        print(f"{status} {key:46s} {c['expectation']:9s} pred={c['expected_predicate']:34s} "
              f"got={c['predicates']}")
    print("\nall passed:", out["all_passed"])
    if out["failed"]:
        print("failed:", out["failed"])
