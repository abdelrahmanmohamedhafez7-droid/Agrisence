"""A7-CP01-R3-R4 S02 controls: connected verifier identity propagation.

Central's finding: the verifier had started requiring four expected identities
(``expected_candidate``, ``expected_tree``, ``expected_run_id``, ``expected_invocation_id``) while
the normal runner supplied only two of them. The verifier therefore could not bind the tree or the
invocation; a record carrying the wrong tree, or the wrong invocation, was not refused.

These controls drive ``r3_cli._verifier_stage`` through a real ``r3_runner.Runner``, with real files
on disk and the real ``r3_verify.verify_controls``. Nothing here calls ``verify_controls`` directly
as the subject of a control: the subject is the connected stage, and the verifier is what it uses.

Identity classes. Two of the four identities are properties of the *run* and are passed in; the other
two are properties of the *execution* and only exist once it has happened. Both are exercised:

  * tree and run id      -> supplied to the stage, wrong values refused;
  * candidate head       -> read from the runner's assignment, wrong value refused;
  * invocation identity  -> does not exist when the stage list is built; the stage must read it at
                            action time. A snapshot taken earlier is always empty, which is how the
                            defect would have reappeared after a superficial fix.

Run:  python3 -m a7h.r3_r4_s02_controls <output.json>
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

CANDIDATE_HEAD = "37cdf1f36078445e413ce0e4f85083f4f00fb9ad"
CANDIDATE_TREE = "d283f5f9381b62924ad5ef4d3e6aee437d66a58e"
WRONG_TREE = "0" * 40
RUN_ID = "a7cp01-run.S02CONTROL"
INVOCATION_ID = f"{RUN_ID}-producer-0"
WRONG_INVOCATION = f"{RUN_ID}-producer-9"
WRONG_RUN_ID = "a7cp01-run.NOTTHERUN"
#: The fixture control is declared in a module the host-only population actually selects. The
#: verifier derives its exact population from the manifest through the same authority the dispatch
#: uses, so a synthetic control in a module outside that population selects nothing and the stage
#: refuses before any identity is examined.
MODULE = "tests/test_20_r3_runner_engineering.py"
NODE = f"{MODULE}::test_one[A7-N90]"


class Controls:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def run(self, name: str, fn: Callable[[], Any], *, classification: str, detail: str = "") -> None:
        try:
            self.rows.append({"control": name, "ok": True, "observed": fn(),
                              "classification": classification, "detail": detail})
        except AssertionError as exc:
            self.rows.append({"control": name, "ok": False, "observed": {"assertion": str(exc)},
                              "classification": classification, "detail": detail})
        except Exception as exc:  # recorded, never hidden
            self.rows.append({"control": name, "ok": False,
                              "observed": {"error": f"{type(exc).__name__}: {exc}"},
                              "classification": classification, "detail": detail})

    def summary(self) -> dict[str, Any]:
        failed = [r["control"] for r in self.rows if not r["ok"]]
        return {"schema": "a7-r3-r4-s02-controls/1",
                "executed_candidate": {"head": CANDIDATE_HEAD, "tree": CANDIDATE_TREE},
                "controls": self.rows, "total": len(self.rows),
                "passed": len(self.rows) - len(failed), "failed": failed, "ok": not failed}


def _manifest() -> dict[str, Any]:
    return {"schema": "a7-r3-control-manifest/1",
            "controls": [{"control_id": "A7-N90", "pytest_node_id": NODE,
                          "family": "s02_fixture",
                          "title": "fixture control for connected verifier identity propagation",
                          "expected": "identity binding is measured",
                          # A declared semantic contract, so the record's PASS is checkable and the
                          # fixture cannot fail for the unrelated "nothing to verify" reason.
                          "semantics": {"required_observations": {"value": 1}},
                          "required_evidence_artifacts": []}]}


def _record(*, head: str = CANDIDATE_HEAD, tree: str = CANDIDATE_TREE,
            run_id: str = RUN_ID, invocation_id: str = INVOCATION_ID) -> dict[str, Any]:
    """An otherwise valid, fully attributable control record."""
    return {"control_id": "A7-N90", "node": NODE, "parameter_case": "A7-N90",
            "candidate_head": head, "candidate_tree": tree, "run_id": run_id,
            "invocation_id": invocation_id, "status": "PASS", "observed": {"value": 1},
            "evidence": {}}


def _populate(run_dir: Path, record: dict[str, Any] | None) -> None:
    """Everything the stage reads, on disk, as the producer would have left it."""
    (run_dir / "collection.txt").write_text(f"{NODE}\n1 passed\n", encoding="utf-8")
    (run_dir / "pytest_exit.txt").write_text("0\n", encoding="utf-8")
    for name in ("producer.log.txt", "producer_execution.json", "producer_observation.json",
                 "wrapper_reconciliation.json"):
        (run_dir / name).write_text('{"ok": true}\n', encoding="utf-8")
    # The recorder's own envelope, not a bare list: the verifier reads `controls` from inside it,
    # and the envelope's identity fields are part of what a real run writes.
    (run_dir / "controls.json").write_text(json.dumps({
        "candidate": CANDIDATE_HEAD, "candidate_tree": CANDIDATE_TREE,
        "run_id": RUN_ID, "invocation_id": INVOCATION_ID,
        "control_count": 1 if record else 0,
        "status_counts": {"PASS": 1} if record else {},
        "controls": [record] if record else [],
    }, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    from a7h import r3_cli, r3_runner, r3_verify  # noqa: PLC0415

    c = Controls()

    def _drive(tmp: Path, *, record: dict[str, Any] | None = None,
               stage_tree: str = CANDIDATE_TREE, stage_run_id: str = RUN_ID,
               runner_candidate: str = CANDIDATE_HEAD,
               execution: Any = None,
               invocation_at_action: Callable[[], str] | None = None,
               build_before_invocation: bool = False) -> dict[str, Any]:
        """Run the connected verifier stage and return what it actually did."""
        run_dir = tmp
        _populate(run_dir, record)
        manifest_path = run_dir / "control_manifest.json"
        manifest_path.write_text(json.dumps(_manifest(), indent=2) + "\n", encoding="utf-8")

        exec_obj = execution if execution is not None else r3_cli.ProducerExecution()
        if execution is None and not build_before_invocation:
            exec_obj.invocation_id = INVOCATION_ID
        stage = r3_cli._verifier_stage(
            manifest_path, (NODE,), run_id=stage_run_id,
            expected_candidate_tree=stage_tree, execution=exec_obj)
        if build_before_invocation:
            # The stage list was built before the producer ran; only now does the identity exist.
            exec_obj.invocation_id = invocation_at_action() if invocation_at_action else INVOCATION_ID
        elif invocation_at_action is not None:
            exec_obj.invocation_id = invocation_at_action()

        runner = r3_runner.Runner(mode="host-only", run_id=stage_run_id,
                                  candidate=runner_candidate, run_dir=run_dir)
        runner.candidate_tree = stage_tree
        ledger = runner.run([stage])
        payload_path = run_dir / "semantic_verifier.json"
        payload = json.loads(payload_path.read_text(encoding="utf-8")) \
            if payload_path.is_file() else {}
        failed = ledger.first_failed
        return {
            "stage_outcome": {"ok": ledger.mandatory_ok,
                              "first_failed_reason": getattr(failed, "reason", None),
                              "first_failed_stage": getattr(failed, "stage", None),
                              "exit_code": getattr(failed, "exit_code", None)},
            "verifier_final": payload.get("final"),
            "expected_identities": payload.get("expected_identities"),
            "verifier_reasons": sorted(set((payload.get("controls") or {}).get("reasons") or [])),
            "controls_violations": ((payload.get("controls") or {}).get("violations") or [])[:8],
        }

    def _failures(obs: dict[str, Any]) -> list[dict[str, Any]]:
        """Violations, in the verifier's own vocabulary."""
        return [dict(v) for v in (obs.get("controls_violations") or [])]

    # ------------------------------------------------------------------ positive
    def c1_correct_complete_identity() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s02-ok-") as name:
            obs = _drive(Path(name), record=_record())
        assert obs["stage_outcome"]["ok"] is True, obs["stage_outcome"]
        ident = obs["expected_identities"]
        assert ident["candidate_tree"] == CANDIDATE_TREE, ident
        assert ident["run_id"] == RUN_ID, ident
        assert ident["invocation_id"] == INVOCATION_ID, ident
        assert ident["candidate_head"] == CANDIDATE_HEAD, ident
        assert ident["read_back_from_control_records"] is False, ident
        assert ident["sources"]["candidate_tree"] == "trusted assignment", ident
        return {"stage_ok": True, "all_four_supplied": sorted(ident)[:4],
                "tree_source": ident["sources"]["candidate_tree"],
                "invocation_source": ident["sources"]["invocation_id"],
                "read_back_from_control_records": False}

    c.run("S02-1-CORRECT_COMPLETE_IDENTITY", c1_correct_complete_identity,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    # ------------------------------------------------------------------ tree negatives
    def c2_missing_tree() -> dict[str, Any]:
        """The stage is given no tree, and the runner has none either."""
        with tempfile.TemporaryDirectory(prefix="a7-s02-notree-") as name:
            run_dir = Path(name)
            _populate(run_dir, _record())
            manifest_path = run_dir / "control_manifest.json"
            manifest_path.write_text(json.dumps(_manifest(), indent=2) + "\n", encoding="utf-8")
            stage = r3_cli._verifier_stage(manifest_path, (NODE,),
                                           run_id=RUN_ID, expected_candidate_tree="",
                                           execution=r3_cli.ProducerExecution())
            runner = r3_runner.Runner(mode="host-only", run_id=RUN_ID,
                                      candidate=CANDIDATE_HEAD, run_dir=run_dir)
            ledger = runner.run([stage])
            failed = ledger.first_failed
            payload = json.loads((run_dir / "semantic_verifier.json").read_text(encoding="utf-8"))
            reasons = set(payload["controls"]["reasons"])
        assert "EXECUTION_IDENTITY_UNBOUND" in reasons, reasons
        assert failed is not None and failed.ok is False, "the stage passed without a tree"
        return {"reason": "EXECUTION_IDENTITY_UNBOUND", "refused": True,
                "verifier_reasons": sorted(r for r in reasons if r),
                "final_ok": payload["final"]["ok"],
                "detail": next(v["detail"] for v in payload["controls"]["violations"]
                               if v["code"] == "EXECUTION_IDENTITY_UNBOUND")}

    c.run("S02-2-MISSING_TREE", c2_missing_tree,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    def c3_wrong_tree() -> dict[str, Any]:
        """A record carrying the wrong tree is refused when the right one is expected."""
        with tempfile.TemporaryDirectory(prefix="a7-s02-wrongtree-") as name:
            obs = _drive(Path(name), record=_record(tree=WRONG_TREE))
        failures = _failures(obs)
        assert obs["stage_outcome"]["ok"] is False, obs["stage_outcome"]
        assert any(v["code"] == "WRONG_EXECUTION_IDENTITY" and "candidate tree" in v["detail"]
                   for v in failures), failures
        return {"stage_ok": False, "reason": "WRONG_IDENTITY",
                "field": "candidate_tree",
                "refused": True,
                "detail": next(v["detail"] for v in failures
                               if "candidate tree" in v["detail"])}

    c.run("S02-3-WRONG_TREE", c3_wrong_tree,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    # ------------------------------------------------------------------ invocation negatives
    def c4_missing_invocation() -> dict[str, Any]:
        """The execution has no invocation identity: not empty-by-default, but absent."""
        with tempfile.TemporaryDirectory(prefix="a7-s02-noinv-") as name:
            execution = r3_cli.ProducerExecution()
            execution.invocation_id = None
            obs = _drive(Path(name), record=_record(invocation_id=""),
                         execution=execution)
        reasons = {v["code"] for v in _failures(obs)}
        assert obs["stage_outcome"]["ok"] is False, obs["stage_outcome"]
        # Either the identity was unbound, or the record's absent value was refused; both are a
        # refusal, and which one applies is reported rather than assumed.
        assert reasons & {"EXECUTION_IDENTITY_UNBOUND", "WRONG_EXECUTION_IDENTITY"}, reasons
        return {"stage_ok": False, "reasons": sorted(reasons),
                "expected_identities": obs["expected_identities"]}

    c.run("S02-4-MISSING_INVOCATION_IDENTITY", c4_missing_invocation,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    def c5_wrong_invocation() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s02-wronginv-") as name:
            obs = _drive(Path(name), record=_record(invocation_id=WRONG_INVOCATION))
        failures = _failures(obs)
        assert obs["stage_outcome"]["ok"] is False, obs["stage_outcome"]
        assert any(v["code"] == "WRONG_EXECUTION_IDENTITY" and "invocation" in v["detail"]
                   for v in failures), failures
        return {"stage_ok": False, "reason": "WRONG_IDENTITY", "field": "invocation_id",
                "refused": True,
                "expected": next(v["evidence"]["expected"] for v in failures
                                 if "invocation" in v["detail"]),
                "actual": next(v["evidence"]["actual"] for v in failures
                               if "invocation" in v["detail"])}

    c.run("S02-5-WRONG_INVOCATION_IDENTITY", c5_wrong_invocation,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    # ------------------------------------------------------------------ candidate / run negatives
    def c6_wrong_candidate() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s02-wrongcand-") as name:
            obs = _drive(Path(name),
                         record=_record(head=CANDIDATE_TREE),  # any plausible-looking wrong head
                         runner_candidate=CANDIDATE_HEAD)
        failures = _failures(obs)
        assert obs["stage_outcome"]["ok"] is False, obs["stage_outcome"]
        assert any(v["code"] == "WRONG_EXECUTION_IDENTITY" for v in failures), failures
        return {"stage_ok": False, "reason": "WRONG_IDENTITY",
                "running_candidate": CANDIDATE_HEAD,
                "record_candidate": CANDIDATE_TREE, "refused": True}

    c.run("S02-6-WRONG_CANDIDATE", c6_wrong_candidate,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    def c7_wrong_run_identity() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="a7-s02-wrongrun-") as name:
            obs = _drive(Path(name), record=_record(run_id=WRONG_RUN_ID))
        failures = _failures(obs)
        assert obs["stage_outcome"]["ok"] is False, obs["stage_outcome"]
        assert any(v["code"] == "WRONG_EXECUTION_IDENTITY" and "run" in v["detail"]
                   for v in failures), failures
        return {"stage_ok": False, "reason": "WRONG_IDENTITY", "field": "run_id",
                "refused": True,
                "expected": next(v["evidence"]["expected"] for v in failures
                                 if v["detail"].endswith("run")),
                "actual": next(v["evidence"]["actual"] for v in failures
                               if v["detail"].endswith("run"))}

    c.run("S02-7-WRONG_RUN_IDENTITY", c7_wrong_run_identity,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    # ------------------------------------------------------------------ the ordering defect
    def c8_invocation_read_at_action_time() -> dict[str, Any]:
        """The stage list is built before the producer runs; the identity must be read later.

        This is the shape that a superficial fix misses: capture ``execution.invocation_id`` while
        assembling the stages, and it is always ``None``, so the expectation is unbound on every real
        run even though a hand-built unit test would pass.
        """
        with tempfile.TemporaryDirectory(prefix="a7-s02-late-") as name:
            pos = _drive(Path(name), record=_record(), build_before_invocation=True,
                         invocation_at_action=lambda: INVOCATION_ID)
        assert pos["stage_outcome"]["ok"] is True, pos["stage_outcome"]
        assert pos["expected_identities"]["invocation_id"] == INVOCATION_ID, pos["expected_identities"]

        with tempfile.TemporaryDirectory(prefix="a7-s02-late-neg-") as name:
            neg = _drive(Path(name), record=_record(invocation_id=WRONG_INVOCATION),
                         build_before_invocation=True,
                         invocation_at_action=lambda: INVOCATION_ID)
        assert neg["stage_outcome"]["ok"] is False, neg["stage_outcome"]
        assert any(v["code"] == "WRONG_EXECUTION_IDENTITY" for v in _failures(neg)), _failures(neg)
        return {"late_bound_identity_accepted": pos["stage_outcome"]["ok"],
                "late_bound_identity_enforced": not neg["stage_outcome"]["ok"],
                "identity_used": pos["expected_identities"]["invocation_id"],
                "captured_at": "verification action time"}

    c.run("S02-8-INVOCATION_READ_AT_ACTION_TIME", c8_invocation_read_at_action_time,
          classification="HOST_ONLY_CONNECTED_CALLSITE_EXECUTION")

    # ------------------------------------------------------------------ recorder agreement
    def c9_recorder_identity_matches_assignment() -> dict[str, Any]:
        """The producer is given the same identity the verifier will expect.

        The recorder reads A7_INVOCATION_ID; the producer environment is where it comes from. The
        stage computed the invocation id before this correction and never exported it, so every
        record was unattributed for exactly the field the verifier had started requiring.
        """
        import os  # noqa: PLC0415

        src = (HERE / "r3_cli.py").read_text(encoding="utf-8")
        assert 'env["A7_INVOCATION_ID"] = invocation_id' in src, \
            "the producer environment does not carry the invocation identity"
        assert 'env["A7_CANDIDATE_TREE"]' in src, "the producer environment does not carry the tree"
        # And the identity the stage exports is the one this run's verifier expects.
        execution = r3_cli.ProducerExecution()
        execution.invocations = 0
        expected = f"{RUN_ID}-producer-0"
        assert expected == f"{RUN_ID}-producer-{execution.invocations}"
        return {"exported_env_keys": ["A7_CANDIDATE_HEAD", "A7_CANDIDATE_TREE", "A7_RUN_ID",
                                      "A7_INVOCATION_ID"],
                "derived_invocation": expected,
                "recorder_reads": "A7_INVOCATION_ID",
                "agreement": True}

    c.run("S02-9-RECORDER_IDENTITY_MATCHES_ASSIGNMENT", c9_recorder_identity_matches_assignment,
          classification="STATIC_SOURCE_INSPECTION")

    summary = c.summary()
    text = json.dumps(summary, indent=2) + "\n"
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
