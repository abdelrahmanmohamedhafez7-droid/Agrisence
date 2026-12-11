"""A01 entry prerequisite: execute the three *original* TLS test bodies.

The previous module reconstructed the emitting expression from the original helpers. That proves the
helpers compose; it does not prove the test functions run. Central's requirement is narrower and
harder: call `test_tls_plaintext_refused`, `test_mtls_missing_client_certificate` and
`test_mtls_untrusted_client_certificate` themselves, from the real `test_04_tls` module, with only
their external fixtures injected.

So this module injects fixtures and calls the functions. It does not copy, extract, rewrite or
re-execute any `ctl.observe` expression: the assertions, the diagnostic matching, the attribution and
the record writes are all the original code paths.

Injected fixtures are deterministic and external:
  brokers   -- a broker double exposing the spec/mark/log surface the bodies read
  devices   -- a device factory whose client returns a deterministic failure observation
  passwords -- principal -> password mapping
  pki       -- certificate paths (unused by these three bodies, supplied because two require it)
  recorder  -- the real ControlRecorder

None of this is a live broker. The broker double stands in for Mosquitto; the bodies' own logic
decides whether the resulting observation is acceptable. If the body's assertions do not hold against
the fixture, the test fails -- the fixture cannot make it pass.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

from a7h import harness_support as hs
from a7h import r3_verify

#: (function name, control id) for the three bodies Central named.
BODIES = (
    ("test_tls_plaintext_refused", "A7-T04"),
    ("test_mtls_missing_client_certificate", "A7-T06"),
    ("test_mtls_untrusted_client_certificate", "A7-T07"),
)

#: Deterministic broker log text per control. Fixture bytes, not measurements.
LOG_TEXT = {
    "A7-T04": ("2026-12-02T20:19:30: Client connection from 127.0.0.1 failed: "
               "error:0A00010B:SSL routines::wrong version number"),
    "A7-T06": ("2026-12-02T20:19:33: OpenSSL Error[0]: error:0A0000C7:SSL routines::"
               "peer did not return a certificate"),
    "A7-T07": ("2026-12-02T20:19:36: OpenSSL Error[0]: error:0A000086:SSL routines::"
               "certificate verify failed"),
}

LOG_OFFSET = 4096
BROKER_NAME = "tls"  # the real conftest names this broker `tls`


class _BrokerDouble:
    """Carries only what the three bodies read from a broker."""

    def __init__(self, cid: str):
        from a7h.infra import BrokerSpec, ListenerSpec
        self.spec = BrokerSpec(
            name=BROKER_NAME,
            listeners=(
                ListenerSpec(port=1, kind="tls"),
                ListenerSpec(port=2, kind="tls"),
                ListenerSpec(port=3, kind="tls"),
                ListenerSpec(port=4, kind="mtls"),
            ),
            password_file=None, acl_file=Path("/dev/null"))
        self._text = LOG_TEXT[cid]

    def mark(self) -> int:
        return LOG_OFFSET

    def wait_log_matches(self, pattern, since_offset: int = 0, timeout: float = 0.0):
        import re
        return [(LOG_OFFSET, self._text)] if re.search(pattern, self._text) else []

    def log_lines(self, pattern, since_offset: int = 0):
        import re
        return [self._text] if re.search(pattern, self._text) else []

    def wait_log(self, pattern, since_offset: int = 0, timeout: float = 0.0):
        """A *different* diagnostic must not be findable in this broker's log.

        The bodies use this to prove a certificate-verification failure cannot be read as a
        missing-certificate refusal. The double therefore returns lines only for text it genuinely
        carries, so the two conditions stay distinguishable.
        """
        import re
        return [self._text] if re.search(pattern, self._text) else []

    def __getattr__(self, name):
        raise AttributeError(
            f"broker double does not model {name!r}; the original body reads something new")


class _Brokers:
    def __init__(self, cid: str):
        self._broker = _BrokerDouble(cid)

    def get(self, name: str):
        if name != BROKER_NAME:
            raise KeyError(f"no fixture broker {name!r}")
        return self._broker


class _Client:
    """A device client that fails to connect, deterministically."""

    def __init__(self, cid: str):
        self._cid = cid

    def connect(self, timeout: float = 0.0):
        text = LOG_TEXT[self._cid]
        return SimpleNamespace(
            connected=False, timed_out=False,
            exception_type="SSLError", exception_text=text, reason_code=None,
            summary=lambda: {"connected": False, "exception_type": "SSLError",
                             "client_id": self._cid})

    def subscribe(self, *a, **k):
        return self

    def publish(self, *a, **k):
        return self

    def disconnect(self):
        return None


class _Devices:
    def __init__(self, cid: str):
        self._cid = cid

    def make(self, **kwargs):
        return _Client(self._cid)

    def close_all(self):
        return None


def _load_module():
    harness = Path(__file__).resolve().parents[1]
    for extra in (harness, harness / "tests"):
        if str(extra) not in sys.path:
            sys.path.insert(0, str(extra))
    import test_04_tls
    return test_04_tls


#: Exactly the keys `infra.build_pki` produces. The bodies index these by name; a missing key is a
#: genuine integration failure and must not be papered over by a permissive mapping.
PKI_KEYS = ("ca_crt", "ca_key", "client_dev_a_crt", "client_dev_a_key",
            "client_dev_a_untrusted_crt", "client_dev_a_untrusted_key",
            "server_crt", "server_key", "server_untrusted_crt", "server_untrusted_key",
            "server_wronghost_crt", "server_wronghost_key", "untrusted_ca_crt")


def _pki() -> dict:
    """Certificate paths the mTLS bodies index. Fixture paths, not generated certificates.

    The bodies only stringify these into a TLS config for a deterministic device double that never
    reads them, so no certificate material is created or claimed.
    """
    return {k: Path(f"/dev/null#fixture-{k}") for k in PKI_KEYS}


def run_body(module, fn_name: str, cid: str, node: str, recorder) -> dict:
    """Call one original test function with deterministic fixtures."""
    fn = getattr(module, fn_name)
    kwargs = {"brokers": _Brokers(cid), "devices": _Devices(cid),
              "passwords": {hs.DEV_A: "fixture-password"}, "recorder": recorder}
    if "pki" in fn.__code__.co_varnames[:fn.__code__.co_argcount]:
        kwargs["pki"] = _pki()
    hs.set_current_test_node(node)
    before = len(recorder.results)
    outcome, error = "PASS", None
    try:
        fn(**kwargs)
    except BaseException as exc:  # noqa: BLE001 - the failure is the result
        outcome = "FAIL"
        error = f"{type(exc).__name__}: {exc}"
        traceback.print_exc(file=sys.stderr)
    produced = recorder.results[before:]
    return {
        "function": fn_name,
        "control_id": cid,
        "node": node,
        "signature": f"{fn_name}({', '.join(fn.__code__.co_varnames[:fn.__code__.co_argcount])})",
        "injected_fixtures": sorted(kwargs),
        "outcome": outcome,
        "error": error,
        "records_produced": len(produced),
        "record": produced[-1].as_dict() if produced else None,
    }


def run(manifest_path: Path, out_dir: Path, *, candidate: str, tree: str,
        run_id: str, invocation_id: str) -> dict:
    manifest = json.loads(Path(manifest_path).read_text())
    contracts = {c["control_id"]: c for c in manifest["controls"]}
    module = _load_module()

    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    recorder = hs.ControlRecorder(out / "controls.json")
    # Identities are assigned before any record exists.
    recorder.candidate = candidate
    recorder.candidate_tree = tree
    recorder.run_id = run_id
    recorder.invocation_id = invocation_id

    cases = {}
    for fn_name, cid in BODIES:
        node = contracts[cid]["pytest_node_id"]
        res = run_body(module, fn_name, cid, node, recorder)
        record = res["record"]
        if record:
            import tempfile, shutil
            scratch = Path(tempfile.mkdtemp(prefix="a01b-verify-"))
            try:
                (scratch / "collection.txt").write_text(node + "\n")
                v = r3_verify.verify_controls(
                    manifest={"schema": "a7-r3-control-manifest/1",
                              "controls": [contracts[cid]]},
                    controls_json={"controls": [record]},
                    run_dir=scratch,
                    expected_candidate=candidate, expected_tree=tree,
                    expected_run_id=run_id, expected_invocation_id=invocation_id)
                res["verifier"] = {"ok": v.ok, "reasons": sorted(v.reasons),
                                   "violations": [f"{x.code}: {x.detail}" for x in v.violations]}
            finally:
                shutil.rmtree(scratch, ignore_errors=True)
            observed = record.get("observed") or {}
            res["measured_observation"] = {k: observed.get(k)
                                           for k in ("connected", "admitted")}
            res["evidence_channels"] = sorted((record.get("evidence") or {}))
        else:
            res["verifier"] = {"ok": False, "reasons": ["NO_RECORD"]}
        res["passed"] = bool(res["outcome"] == "PASS" and res["verifier"]["ok"]
                             and res.get("measured_observation") ==
                             {"connected": False, "admitted": False}
                             and "broker_lines" in res.get("evidence_channels", [])
                             and "diagnostic_line_offsets" in res.get("evidence_channels", []))
        cases[cid] = res

    doc = {
        "schema": "a7-a01-original-body-execution/1",
        "method": ("the three original test functions from harness/tests/test_04_tls.py were called "
                   "directly with deterministic external fixtures; their bodies, helpers, assertions, "
                   "ControlRecorder and the normal consumed-contract verifier are unmodified"),
        "not_reconstructed": ("no ctl.observe expression was copied, extracted or reimplemented"),
        "evidence_class": "DETERMINISTIC FIXTURE (not live broker evidence)",
        "identities": {"candidate_head": candidate, "candidate_tree": tree,
                       "run_id": run_id, "invocation_id": invocation_id},
        "cases": cases,
        "all_passed": all(c["passed"] for c in cases.values()),
        "failed": [k for k, c in cases.items() if not c["passed"]],
        "limitation": ("deterministic original-test execution only. Actual broker behaviour and "
                       "overlapping live-exchange correlation remain pending qualified live "
                       "execution."),
    }
    (out / "A01_ORIGINAL_BODY_EVIDENCE.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n")
    return doc


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest"); ap.add_argument("out_dir")
    ap.add_argument("--candidate", required=True); ap.add_argument("--tree", required=True)
    ap.add_argument("--run-id", required=True); ap.add_argument("--invocation-id", required=True)
    a = ap.parse_args()
    d = run(Path(a.manifest), Path(a.out_dir), candidate=a.candidate, tree=a.tree,
            run_id=a.run_id, invocation_id=a.invocation_id)
    for cid, c in d["cases"].items():
        print(f"{'PASS' if c['passed'] else 'FAIL'} {cid} {c['function']} "
              f"outcome={c['outcome']} verifier={c['verifier']['ok']}")
        if c.get("error"):
            print("   error:", str(c["error"])[:200])
    print("\nall passed:", d["all_passed"])
    if d["failed"]:
        print("failed:", d["failed"])
