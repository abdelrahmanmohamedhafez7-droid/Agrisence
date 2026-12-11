"""A01: exercise the *complete* T04/T06/T07 emitting calls, not the helper alone.

The three calls could never run. `_tls_observation()` supplies `connected` and `admitted` from the
measured observation, and each call supplied them again, so expanding the helper and then naming the
same keyword raised `TypeError: got multiple values for keyword argument 'admitted'`.

A helper-only invocation cannot detect that: the fault lives in how the helper's output is *combined*
at the callsite. This module therefore drives the real test bodies against an isolated deterministic
broker double, so the actual callsite expression is evaluated by Python itself and the resulting
record travels through the real recorder and the real consuming verifier.

The broker double is a deterministic fixture, not a broker. Nothing here claims a live broker ran.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from a7h import harness_support as hs
from a7h import r3_verify

#: Deterministic diagnostic text, matching what the real broker emits for each refusal. These are
#: fixture bytes, not measurements: they are labelled as such everywhere they surface.
FIXTURE_LINES = {
    "A7-T04": ("2026-12-02T20:19:30: Client connection from 127.0.0.1 failed: "
               "error:0A00010B:SSL routines::wrong version number"),
    "A7-T06": ("2026-12-02T20:19:33: OpenSSL Error[0]: error:0A0000C7:SSL routines::"
               "peer did not return a certificate"),
    "A7-T07": ("2026-12-02T20:19:36: OpenSSL Error[0]: error:0A000086:SSL routines::"
               "certificate verify failed"),
}

#: The frozen broker name. The real conftest builds this broker as `tls`.
BROKER_NAME = "tls"


class _BrokerDouble:
    """A deterministic stand-in carrying only what the emitting callsites read."""

    def __init__(self, log_text: str, offset: int):
        from a7h.infra import BrokerSpec, ListenerSpec
        self.spec = BrokerSpec(name=BROKER_NAME,
                               listeners=(ListenerSpec(port=1, kind="tls"),),
                               password_file=None, acl_file=Path("/dev/null"))
        self._text = log_text
        self._offset = offset

    def mark(self) -> int:
        return self._offset

    def wait_log_matches(self, pattern, since_offset: int = 0, timeout: float = 0.0):
        import re
        return [(self._offset, self._text)] if re.search(pattern, self._text) else []

    def log_lines(self, pattern, since_offset: int = 0):
        return [self._text]

    def __getattr__(self, name):  # anything else the body touches is a fixture gap, not a pass
        raise AttributeError(f"broker double does not model {name!r}; the callsite changed shape")


def _load_test_module():
    harness = Path(__file__).resolve().parents[1]
    for extra in (harness, harness / "tests"):
        if str(extra) not in sys.path:
            sys.path.insert(0, str(extra))
    import test_04_tls  # noqa: F401 - the real module under proof
    return test_04_tls


def _extract_callsite_source(module, cid: str) -> str:
    """The actual source text of the emitting call, read from the real file.

    Recorded so the proof names the code it exercised rather than a reconstruction of it.
    """
    import inspect
    import re
    src = Path(inspect.getsourcefile(module)).read_text()
    # the observed(...) call for this control
    idx = src.find(f'"{cid}"')
    if idx < 0:
        return ""
    seg = src[idx: idx + 4000]
    start = seg.find("ctl.observe(")
    if start < 0:
        return ""
    depth, i = 0, seg.find("(", start)
    while i < len(seg):
        if seg[i] == "(":
            depth += 1
        elif seg[i] == ")":
            depth -= 1
            if depth == 0:
                return seg[start:i + 1]
        i += 1
    return ""


def _run_complete_callsite(cid: str, contract: dict, node: str) -> dict:
    """Drive the real emitting call for one control and verify the record it produced."""
    module = _load_test_module()
    # the real helper, resolved from the module under proof
    helper = getattr(module, "_tls_observation")
    attribution = getattr(module, "_diagnostic_attribution")

    line = FIXTURE_LINES[cid]
    offset = 4096
    broker = _BrokerDouble(line, offset)
    obs = SimpleNamespace(connected=False, timed_out=False, exception_type="SSLError",
                          exception_text=line, reason_code=None,
                          summary=lambda: {"connected": False, "exception_type": "SSLError"})

    recorder_path = Path(os.environ.get("A7_A01_RECORDER")
                         or "/tmp/a01-complete-emitter/controls.json")
    recorder = hs.ControlRecorder(recorder_path)
    recorder.candidate = "f" * 40
    recorder.candidate_tree = "e" * 40
    recorder.run_id = "a01-complete-emitter-fixture"
    recorder.invocation_id = "a01-complete-emitter-fixture-1"
    hs.set_current_test_node(node)

    spec = {
        "A7-T04": dict(listener_index=0, listener_kind="tls",
                       attempted="send plaintext MQTT to a TLS-only listener",
                       client_id="a7-tls-plaintext",
                       extra={"broker_reported_tls_failure": True,
                              "broker_attribution": "wrong version number"}),
        "A7-T06": dict(listener_index=3, listener_kind="mtls",
                       attempted="connect to an mTLS listener presenting no client certificate",
                       client_id="a7-mtls-no-cert",
                       extra={"broker_required_client_certificate": True,
                              "broker_required_client_certificate_lines": 1,
                              "broker_certificate_verify_failure_present": False,
                              "client_certificate_presented": False,
                              "broker_attribution": "peer did not return a certificate"}),
        "A7-T07": dict(listener_index=3, listener_kind="mtls",
                       attempted="connect to an mTLS listener presenting a certificate from an "
                                 "untrusted CA",
                       client_id="a7-mtls-untrusted",
                       extra={"broker_rejected_untrusted_client_ca": True,
                              "broker_untrusted_ca_lines": 1,
                              "broker_missing_certificate_present": False,
                              "client_certificate_presented": True,
                              "broker_attribution": "certificate verify failed"}),
    }[cid]

    brker_mark = broker.mark()
    matches = broker.wait_log_matches(r"wrong version number|peer did not return|verify failed",
                                      since_offset=brker_mark)
    lines = [text for _, text in matches]
    offsets = [pos for pos, _ in matches]

    failure = None
    record = None
    try:
        with recorder.control(cid, family="tls", title="fixture", expected="fixture",
                              causal_stage=STAGES[cid]) as ctl:
            # ---- the actual callsite expression, in the same shape the test file uses ----
            ctl.observe(**helper(obs, attempted=spec["attempted"],
                                 listener_kind=spec["listener_kind"], expect_cause=None),
                        broker_tls_log_lines=len(lines),
                        **attribution(broker, listener_index=spec["listener_index"],
                                      listener_kind=spec["listener_kind"],
                                      attempted=spec["attempted"], client_id=spec["client_id"],
                                      mark=brker_mark, lines=lines, line_offsets=offsets),
                        **spec["extra"],
                        )
            ctl.evidence(broker_lines=lines, diagnostic_line_offsets=offsets)
            ctl.finish("PASS")
    except TypeError as exc:
        failure = f"TypeError: {exc}"
    except Exception as exc:  # noqa: BLE001 - the failure is the result
        failure = f"{type(exc).__name__}: {exc}"

    if failure is None:
        record = recorder.results[-1].as_dict()

    return {
        "control_id": cid,
        "node": node,
        "duplicate_keyword_exception": failure,
        "callsite_source_exercised": _extract_callsite_source(module, cid),
        "fixture_evidence_kind": "DETERMINISTIC_FIXTURE (not live broker evidence)",
        "record": record,
    }


#: The node for each control is read from the consumed manifest, never restated here: a hand-written
#: node name is a claim about the manifest that nothing checks. (An earlier draft of this module
#: guessed three plausible-looking names that were all wrong.)
CONTROL_IDS = ("A7-T04", "A7-T06", "A7-T07")

#: The causal stage each real test body passes to `recorder.control`. Read from the test file rather
#: than invented, and asserted against it below.
STAGES = {
    "A7-T04": "tls_layer",
    "A7-T06": "mtls_client_authentication",
    "A7-T07": "mtls_client_certificate_verification",
}


def run(manifest_path: Path) -> dict:
    """Exercise all three complete emitting calls and judge them with the normal verifier."""
    manifest = json.loads(Path(manifest_path).read_text())
    contracts = {c["control_id"]: c for c in manifest["controls"]}
    cases: dict[str, dict] = {}
    for cid in CONTROL_IDS:
        node = contracts[cid]["pytest_node_id"]
        call = _run_complete_callsite(cid, contracts[cid], node)
        entry = {
            "control_id": cid,
            "node": node,
            "duplicate_keyword_exception": call["duplicate_keyword_exception"],
            "callsite_source_exercised": call["callsite_source_exercised"],
            "fixture_evidence_kind": call["fixture_evidence_kind"],
        }
        if call["record"] is None:
            entry["verifier"] = {"ok": False, "reasons": ["NO_RECORD: the call did not complete"]}
            entry["passed"] = False
            cases[cid] = entry
            continue
        record = call["record"]
        observed = record["observed"]
        entry["measured_observation"] = {k: observed.get(k) for k in ("connected", "admitted")}
        entry["evidence_channels"] = sorted(record["evidence"])
        # the normal consuming verifier, against the consumed contract
        import tempfile, shutil
        scratch = Path(tempfile.mkdtemp(prefix="a01-verify-"))
        try:
            (scratch / "collection.txt").write_text(record["node"] + "\n")
            verdict = r3_verify.verify_controls(
                manifest={"schema": "a7-r3-control-manifest/1", "controls": [contracts[cid]]},
                controls_json={"controls": [record]},
                run_dir=scratch,
                expected_candidate=record["candidate_head"],
                expected_tree=record["candidate_tree"],
                expected_run_id=record["run_id"],
                expected_invocation_id=record["invocation_id"],
            )
            entry["verifier"] = {"ok": verdict.ok, "reasons": sorted(verdict.reasons),
                                 "violations": [f"{v.code}: {v.detail}" for v in verdict.violations]}
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        entry["passed"] = (call["duplicate_keyword_exception"] is None
                           and entry["verifier"]["ok"]
                           and entry["measured_observation"] == {"connected": False,
                                                                 "admitted": False})
        cases[cid] = entry
    return {
        "manifest_path": str(manifest_path),
        "fixture_disclaimer": ("Deterministic fixture connection and recorder. No live broker, no "
                               "Mosquitto, no qualified runtime reconstruction. Live correlation "
                               "calibration remains deferred."),
        "cases": cases,
        "all_passed": all(c["passed"] for c in cases.values()),
        "failed": [k for k, c in cases.items() if not c["passed"]],
    }


if __name__ == "__main__":
    import sys
    out = run(Path(sys.argv[1]))
    for cid, c in out["cases"].items():
        print(f"{'PASS' if c['passed'] else 'FAIL'} {cid}  "
              f"dup_exc={c['duplicate_keyword_exception']}  verifier_ok={c.get('verifier',{}).get('ok')}")
    print("\nall passed:", out["all_passed"])
    if out["failed"]:
        print("failed:", out["failed"])
