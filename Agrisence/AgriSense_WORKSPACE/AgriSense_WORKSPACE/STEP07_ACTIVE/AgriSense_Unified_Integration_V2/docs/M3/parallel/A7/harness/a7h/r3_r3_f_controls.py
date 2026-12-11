"""A7-CP01-R3-R3 Residual F controls: unreachable is not denied, and an empty list is not a bound.

Two defects were named against the accepted R3-R2 evidence:

  F1  ``outside_reachability.probes`` were four TEST-NET / benchmarking addresses, every one returning
      ``OSError: [Errno 101] Network is unreachable``. That result proves *no route exists* to
      addresses nobody owns. It does not prove that external reachability is *denied*, because the
      same refusal would be observed from any context, including one with full network access. The
      claim and the measurement were different claims.

  F2  ``in_namespace_listener`` recorded ``listeners: []``, ``owned_pids: []``, ``listener_count: 0``
      and treated that as success. An empty list is the absence of a measurement. It is not a
      measured bound on what the namespace can do.

These controls drive the real functions. They do not re-assert the conclusion; they check the shape
of the evidence, and they include negative controls showing the *old* shapes are rejected, so a
regression cannot pass silently.

Run:  python3 -m a7h.r3_r3_f_controls      (from the harness directory)
Exit: 0 only when every control records OK.
"""
from __future__ import annotations

import json
import socket
import sys
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent


def _a7_root() -> Path:
    """The A7 workspace root, derived from this file's own package location.

    Not from ``git rev-parse --show-toplevel``: the harness may live inside a nested checkout whose
    toplevel is several directories above A7, so a toplevel-relative path silently resolves to a
    directory that does not exist.
    """
    return HERE.parent.parent


class Controls:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def record(self, name: str, ok: bool, observed: Any, detail: str = "") -> None:
        self.rows.append({"control": name, "ok": bool(ok), "observed": observed, "detail": detail})

    def run(self, name: str, fn: Callable[[], Any], detail: str = "") -> None:
        try:
            observed = fn()
            self.record(name, True, observed, detail)
        except AssertionError as exc:
            self.record(name, False, {"assertion": str(exc)}, detail)
        except Exception as exc:  # recorded, never hidden
            self.record(name, False, {"error": f"{type(exc).__name__}: {exc}"}, detail)

    def summary(self) -> dict[str, Any]:
        failed = [r["control"] for r in self.rows if not r["ok"]]
        return {"schema": "a7-r3-r3-residual-f-controls/1",
                "controls": self.rows,
                "total": len(self.rows),
                "passed": len(self.rows) - len(failed),
                "failed": failed,
                "ok": not failed}


def _imports() -> tuple[Any, Any]:
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from a7h import ns_worker, r3_cli  # noqa: PLC0415

    return ns_worker, r3_cli


def main() -> int:
    ns_worker, r3_cli = _imports()
    c = Controls()

    # ---------------------------------------------------------------- F1: denial needs availability
    def f1_owned_resource_is_the_denial_target() -> dict[str, Any]:
        """The denial probe must target an owned resource, not an address nobody owns."""
        outside = ns_worker.probe_owned_outside_resource(None)
        resource = outside["owned_outside_resource"]
        assert resource["host"] == ns_worker.OUTSIDE_RESOURCE_HOST, resource
        assert resource["port"] > 0, resource
        # The documented unroutable addresses may still be named, but must never be the evidence.
        assert outside["documentation_addresses_used_as_evidence"] is False, outside
        banned = {h for h, _ in ns_worker.UNROUTABLE_DOCUMENTATION_PROBES}
        assert resource["host"] not in banned, "the denial target is an unroutable address"
        return {"target": f"{resource['host']}:{resource['port']}",
                "documentation_addresses_used_as_evidence": False,
                "banned_ranges": sorted(banned)}

    c.run("F1-DENIAL_TARGET_IS_AN_OWNED_RESOURCE", f1_owned_resource_is_the_denial_target)

    def f1_availability_is_established_before_denial() -> dict[str, Any]:
        """The owned resource must be observed reachable from its owner first.

        Without a worker the denial half is unavailable; what matters is that availability is still
        positively established, and that the conjunction is *not* reported as ok.
        """
        outside = ns_worker.probe_owned_outside_resource(None)
        assert outside["availability"]["available"] is True, outside["availability"]
        assert outside["availability"]["basis"], outside["availability"]
        assert outside["denial"]["connected"] is None, outside["denial"]
        assert outside["ok"] is False, outside
        assert outside["ordering"] == "availability established first, denial second", outside
        return {"availability": True, "denial": "NOT_ESTABLISHED",
                "conjunction_ok": outside["ok"], "ordering": outside["ordering"]}

    c.run("F1-AVAILABILITY_ESTABLISHED_BEFORE_DENIAL",
          f1_availability_is_established_before_denial)

    def f1_unreachable_is_not_denied() -> dict[str, Any]:
        """A no-route refusal must be classified as unreachable, never as a denial.

        Measured live: connect to a documentation address from this context. Whatever the outcome,
        the classifier must not report it as a denial attributable to the namespace boundary.
        """
        host, port = ns_worker.UNROUTABLE_DOCUMENTATION_PROBES[0]
        try:
            with socket.create_connection((host, port), timeout=2.0):
                reached = True
                err = None
        except OSError as exc:
            reached = False
            err = f"{type(exc).__name__}: {exc}"
        classified = r3_cli_classify_unreachable(None, error=err, connected=reached)
        assert classified["classification"] != "DENIED", classified
        if reached:
            assert classified["classification"] == "UNEXPECTEDLY_REACHED", classified
        else:
            assert classified["classification"] in (
                "UNREACHABLE_NO_ROUTE", "NOT_ESTABLISHED"), classified
        return {"probe": f"{host}:{port}", "connected": reached, "error": err,
                "classification": classified["classification"],
                "may_be_cited_as_denial": classified["may_be_cited_as_denial"]}

    def r3_cli_classify_unreachable(worker: Any, *, error: str | None,
                                    connected: bool | None) -> dict[str, Any]:
        return ns_worker.classify_connection_outcome(
            connected=connected, error=error,
            target_owned=False, availability_established=False)

    c.run("F1-UNREACHABLE_IS_NOT_DENIED", f1_unreachable_is_not_denied)

    def f1_old_probe_shape_is_rejected() -> dict[str, Any]:
        """Negative control: the accepted R3-R2 probe rows must fail the new classification."""
        accepted = {
            "host": "192.0.2.1", "port": 9, "connected": False,
            "error": "OSError: [Errno 101] Network is unreachable",
        }
        classified = ns_worker.classify_connection_outcome(
            connected=accepted["connected"], error=accepted["error"],
            target_owned=False, availability_established=False)
        assert classified["classification"] == "UNREACHABLE_NO_ROUTE", classified
        assert classified["may_be_cited_as_denial"] is False, classified
        return {"old_row": accepted, "classification": classified["classification"],
                "may_be_cited_as_denial": classified["may_be_cited_as_denial"]}

    c.run("F1-OLD_PROBE_SHAPE_IS_REJECTED", f1_old_probe_shape_is_rejected)

    # ------------------------------------------------------- F2: empty list is not a measured bound
    def f2_empty_listener_is_not_a_bound() -> dict[str, Any]:
        """The accepted F2 row must be recorded as NOT_ESTABLISHED, not as success."""
        accepted = {"listeners": [], "owned_pids": [], "listener_count": 0}
        verdict = r3_cli.classify_in_namespace_activity(accepted)
        assert verdict["state"] == "NOT_ESTABLISHED", verdict
        assert verdict["is_a_bound"] is False, verdict
        return {"accepted_row": accepted, "state": verdict["state"],
                "is_a_bound": verdict["is_a_bound"], "reason": verdict["reason"]}

    c.run("F2-EMPTY_LISTENER_IS_NOT_A_BOUND", f2_empty_listener_is_not_a_bound)

    def f2_measured_connection_is_required() -> dict[str, Any]:
        """Only a live connection to a subject-reported address counts as a measured bound."""
        verdict = r3_cli.classify_in_namespace_activity({
            "listeners": ["127.0.0.1:41234"], "owned_pids": [41234],
            "listener_count": 1, "live_connection_observed": True,
            "address_source": "reported by the subject from inside the namespace",
        })
        assert verdict["state"] == "MEASURED", verdict
        assert verdict["is_a_bound"] is True, verdict
        # A listener claimed without a connection is still not established.
        claimed_only = r3_cli.classify_in_namespace_activity({
            "listeners": ["127.0.0.1:41234"], "owned_pids": [41234],
            "listener_count": 1, "live_connection_observed": False,
        })
        assert claimed_only["state"] == "NOT_ESTABLISHED", claimed_only
        return {"measured": verdict["state"], "listener_without_connection": claimed_only["state"],
                "reason": claimed_only["reason"]}

    c.run("F2-MEASURED_CONNECTION_IS_REQUIRED", f2_measured_connection_is_required)

    def f2_stage_never_reports_empty_success() -> dict[str, Any]:
        """The isolation stage must not derive success from an empty listener list."""
        src = (HERE / "r3_cli.py").read_text(encoding="utf-8")
        assert "_find_owned_listener" not in src, "the empty-list listener probe still exists"
        assert "in_namespace_listener" not in src, "the empty-list payload field still exists"
        assert "probe_owned_outside_resource" in src, "the stage does not evaluate the pair"
        assert "probe_in_namespace_loopback_lifetime" in src, "the stage does not measure activity"
        return {"removed": ["_find_owned_listener", "in_namespace_listener"],
                "present": ["probe_owned_outside_resource",
                            "probe_in_namespace_loopback_lifetime"]}

    c.run("F2-STAGE_NEVER_REPORTS_EMPTY_SUCCESS", f2_stage_never_reports_empty_success)

    # --------------------------------------------------------------- F3: the accepted record is stale
    def f3_accepted_evidence_carries_both_defects() -> dict[str, Any]:
        """The accepted artifact must be shown to carry both defects, unchanged."""
        run = (_a7_root() / "development/r3_r2_targeted_final_runner_closure/"
               "bounded_readiness/a7cp01-run.7JZe7yyS")
        data = json.loads((run / "namespace_reachability.json").read_text(encoding="utf-8"))
        probes = data["outside_reachability"]["probes"]
        hosts = sorted({p["host"] for p in probes})
        errno_101 = [p for p in probes if "101" in str(p.get("error") or "")]
        listener = data["in_namespace_listener"]
        assert len(errno_101) == len(probes) == 4, probes
        assert listener["listeners"] == [] and listener["listener_count"] == 0, listener
        return {"probe_hosts": hosts, "all_errno_101": True,
                "listener_count": listener["listener_count"],
                "defects_confirmed": ["F1", "F2"]}

    c.run("F3-ACCEPTED_EVIDENCE_CARRIES_BOTH_DEFECTS",
          f3_accepted_evidence_carries_both_defects)

    def f3_correction_is_recorded_and_reproducible() -> dict[str, Any]:
        """The corrected functions must be importable and self-describing."""
        assert callable(ns_worker.probe_owned_outside_resource)
        assert callable(ns_worker.probe_in_namespace_loopback_lifetime)
        assert callable(ns_worker.classify_connection_outcome)
        assert callable(r3_cli.classify_in_namespace_activity)
        for name in ("OUTSIDE_RESOURCE_HOST", "UNROUTABLE_DOCUMENTATION_PROBES",
                     "LOOPBACK_LIFETIME_PROBE_PROGRAM"):
            assert hasattr(ns_worker, name), name
        return {"callables": ["probe_owned_outside_resource",
                              "probe_in_namespace_loopback_lifetime",
                              "classify_connection_outcome",
                              "r3_cli.classify_in_namespace_activity"]}

    c.run("F3-CORRECTION_IMPORTABLE", f3_correction_is_recorded_and_reproducible)

    summary = c.summary()
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    text = json.dumps(summary, indent=2) + "\n"
    if out is not None:
        out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
