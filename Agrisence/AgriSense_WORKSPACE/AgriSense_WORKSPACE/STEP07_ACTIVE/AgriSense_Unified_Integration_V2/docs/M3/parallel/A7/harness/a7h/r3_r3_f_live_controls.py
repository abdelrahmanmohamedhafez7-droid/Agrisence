"""A7-CP01-R3-R3 Residual F live controls: the corrected measurements, taken for real.

``r3_r3_f_controls`` verifies the *shape* of the correction and replays the accepted rows through the
new classifiers. This driver takes the measurements themselves, in a live private namespace, because
the sandbox used for this run can create one (``unshare -Urnp``). Where it cannot, every control
records ``NOT_ESTABLISHED`` with the refusal text rather than passing on an assumption.

Run:  python3 -m a7h.r3_r3_f_live_controls <output.json>
Exit: 0 only when every control records OK.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
if str(HERE.parent) not in sys.path:
    sys.path.insert(0, str(HERE.parent))


class Controls:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def run(self, name: str, fn: Callable[[], Any], detail: str = "") -> None:
        try:
            self.rows.append({"control": name, "ok": True, "observed": fn(), "detail": detail})
        except AssertionError as exc:
            self.rows.append({"control": name, "ok": False,
                              "observed": {"assertion": str(exc)}, "detail": detail})
        except Exception as exc:  # recorded, never hidden
            self.rows.append({"control": name, "ok": False,
                              "observed": {"error": f"{type(exc).__name__}: {exc}"},
                              "detail": detail})

    def summary(self) -> dict[str, Any]:
        failed = [r["control"] for r in self.rows if not r["ok"]]
        return {"schema": "a7-r3-r3-residual-f-live-controls/1",
                "environment": "live private namespace in this sandbox (unshare -Urnp --fork)",
                "controls": self.rows, "total": len(self.rows),
                "passed": len(self.rows) - len(failed), "failed": failed, "ok": not failed}


def main() -> int:
    from a7h import ns_worker, r3_cli  # noqa: PLC0415

    c = Controls()
    live: dict[str, Any] = {}

    with tempfile.TemporaryDirectory(prefix="a7f-live-") as tmp:
        run_dir = Path(tmp)
        worker = ns_worker.NamespaceWorker(run_dir=run_dir, port_base=19900)
        try:
            ready = worker.start()
            live["netns"] = ready.get("netns")

            def f1_owned_resource_denied_from_inside() -> dict[str, Any]:
                """The owned resource is reachable from its owner, and refused from the namespace."""
                outside = ns_worker.probe_owned_outside_resource(worker)
                live["outside"] = outside
                verdict = ns_worker.classify_connection_outcome(
                    connected=outside["denial"]["connected"],
                    error=outside["denial"]["error"],
                    target_owned=True,
                    availability_established=bool(outside["availability"]["available"]))
                assert outside["availability"]["available"] is True, outside["availability"]
                assert outside["denial"]["connected"] is False, outside["denial"]
                # Errno 111 is a refusal by a live resource; Errno 101 would have been a route.
                assert "111" in str(outside["denial"]["error"]), outside["denial"]
                assert verdict["classification"] == "DENIED", verdict
                assert verdict["may_be_cited_as_denial"] is True, verdict
                return {"owned_resource": outside["owned_outside_resource"],
                        "availability": outside["availability"]["available"],
                        "denial_error": outside["denial"]["error"],
                        "classification": verdict["classification"]}

            c.run("F1-OWNED_RESOURCE_DENIED_FROM_INSIDE", f1_owned_resource_denied_from_inside)

            def f2_in_namespace_loopback_measured() -> dict[str, Any]:
                """A live connection to a subject-reported address is actually observed."""
                life = ns_worker.probe_in_namespace_loopback_lifetime(worker, run_dir=run_dir)
                live["lifetime"] = life
                verdict = r3_cli.classify_in_namespace_activity(life)
                assert life["established"] is True, life
                assert life["live_connection_observed"] is True, life
                assert life["subject_netns"] == ready.get("netns"), (life, ready)
                assert verdict["state"] == "MEASURED", verdict
                assert verdict["is_a_bound"] is True, verdict
                return {"bound_address": life["bound_address"],
                        "subject_netns_matches_measured_namespace": True,
                        "address_source": life["address_source"],
                        "state": verdict["state"], "is_a_bound": verdict["is_a_bound"]}

            c.run("F2-IN_NAMESPACE_LOOPBACK_MEASURED", f2_in_namespace_loopback_measured)

            def f2_pair_is_internally_consistent() -> dict[str, Any]:
                """The denial and the positive control describe the same namespace, both measured."""
                outside, life = live["outside"], live["lifetime"]
                assert outside["ok"] is True, outside
                assert life["state"] == "MEASURED", life
                assert outside["denial"]["host"] != life["bound_address"].split(":")[0] or \
                    outside["denial"]["port"] != int(life["bound_address"].split(":")[1]), \
                    "the outside and inside probes used the same endpoint"
                return {"outside_port": outside["denial"]["port"],
                        "inside_port": int(life["bound_address"].split(":")[1]),
                        "same_namespace": life["subject_netns"] == ready.get("netns")}

            c.run("F2-PAIR_IS_INTERNALLY_CONSISTENT", f2_pair_is_internally_consistent)

            def f2_old_shape_fails_in_the_same_environment() -> dict[str, Any]:
                """Negative control, live: the accepted F2 shape still yields NOT_ESTABLISHED."""
                accepted_shape = {"listeners": [], "owned_pids": [], "listener_count": 0}
                verdict = r3_cli.classify_in_namespace_activity(accepted_shape)
                assert verdict["state"] == "NOT_ESTABLISHED", verdict
                assert verdict["is_a_bound"] is False, verdict
                return {"accepted_shape": accepted_shape, "state": verdict["state"],
                        "contrast_with_measured": live["lifetime"]["state"]}

            c.run("F2-OLD_SHAPE_FAILS_IN_THE_SAME_ENVIRONMENT",
                  f2_old_shape_fails_in_the_same_environment)
        except Exception as exc:
            c.rows.append({"control": "LIVE-NAMESPACE-AVAILABLE", "ok": False,
                           "observed": {"error": f"{type(exc).__name__}: {exc}",
                                        "state": "NOT_ESTABLISHED"},
                           "detail": "no live namespace; nothing below is claimed"})
        finally:
            live["stop"] = worker.stop()

    summary = c.summary()
    summary["live_run"] = live
    text = json.dumps(summary, indent=2) + "\n"
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
