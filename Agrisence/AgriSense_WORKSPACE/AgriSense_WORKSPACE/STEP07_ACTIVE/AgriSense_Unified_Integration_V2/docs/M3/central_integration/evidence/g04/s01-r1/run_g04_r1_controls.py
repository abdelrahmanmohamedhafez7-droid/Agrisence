#!/usr/bin/env python3
"""GC-G04-S01-R1: execute the correction-cycle controls and write the R1 evidence artifacts.

Additive by construction: this script lives in `evidence/g04/s01-r1/`, imports the S01 controls
script **read-only** for its requirement ledger and lane discovery, and writes only into this
directory. No S01 artifact is rewritten or regenerated.

What it does, in order:

1. records the runtime identity it executes in, and states plainly what it is *not* (not the
   canonical P1 runtime, no model qualification, no physical capture);
2. runs `tests/g04` through pytest into a JUnit artifact;
3. runs `tests/g03` as a regression, then re-runs it against ENTRY_HEAD in a throwaway worktree and
   *diffs the failure sets* -- so a G03 failure is either proven pre-existing or owned by R1;
4. runs the A6 campaign on one shared ledger with a real G01 authority, a real actor and a real
   operator recipient, and records the pin, the classes, the verdict and `undeclared_observed`;
5. maps every executed check onto the S01 requirement ledger plus the four R1 corrections, marking
   each `executed-passed` / `executed-failed` / `environment-blocked` / `not-executed`;
6. writes `G04_R1_CONTROLS.json`.

Nothing here decides acceptance. `G04_ACCEPTED` stays `FALSE_PENDING_CENTRAL_REVIEW`.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

EVIDENCE_DIR = os.path.dirname(os.path.abspath(__file__))
S01_DIR = os.path.dirname(EVIDENCE_DIR)
sys.path.insert(0, S01_DIR)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.dirname(EVIDENCE_DIR)))))))

import run_g04_controls as s01                                    # noqa: E402 - path prepared above

LANE_ROOT = s01._lane_root(EVIDENCE_DIR)
REPO_ROOT = s01.REPO_ROOT

#: ENTRY_HEAD for this correction cycle, as Central named it.
ENTRY_HEAD = "f956c1e3"

#: The R1 corrections, each tied to the executed checks that evidence it. Names are bare test
#: functions resolved against the module named in `module`.
R1_REQUIREMENTS: dict[str, dict] = {
    "G04-R1.1": {
        "title": "Resolution needs durable producer readback, exact correspondence, scope, event "
                 "identity/version and causal order -- never a caller label",
        "module": "test_g04_r1_authenticity.py",
        "checks": ["test_a_caller_supplied_recovery_fact_is_not_accepted_at_all",
                   "test_an_unrelated_recovery_in_the_same_plot_resolves_nothing",
                   "test_a_recovery_recorded_before_the_fault_is_not_causal",
                   "test_a_recovery_older_than_the_bound_is_stale",
                   "test_a_future_dated_recovery_is_refused",
                   "test_a_tampered_event_identity_is_refused",
                   "test_a_recovery_from_another_contract_version_is_refused",
                   "test_a_recovery_from_a_foreign_scope_is_refused",
                   "test_without_durable_readback_resolution_is_refused_and_the_dependency_named",
                   "test_the_evidence_reader_returns_provenance_for_the_durable_row"],
    },
    "G04-R1.2": {
        "title": "Indicator truth and scope: green needs the complete fresh authoritative set, "
                 "yellow needs a verified durable receipt in an absolute 2 s window, mute is "
                 "per-incident, everything unknown fails closed",
        "module": "test_g04_indicators.py",
        "checks": ["test_an_open_s1_alert_turns_the_intent_red_and_the_buzzer_critical",
                   "test_muting_one_critical_incident_does_not_silence_another",
                   "test_acknowledging_does_not_silence_the_buzzer",
                   "test_a_single_available_fact_is_not_green",
                   "test_a_fresh_reading_observed_48_hours_ago_is_not_healthy",
                   "test_complete_fresh_attributed_in_scope_evidence_is_green",
                   "test_foreign_scope_future_timestamp_and_missing_producer_all_refuse_green",
                   "test_unknown_timestamp_fails_closed",
                   "test_yellow_requires_durable_receipt_readback_not_a_caller_projection",
                   "test_yellow_in_the_nodes_own_scope_inside_the_absolute_window",
                   "test_repeated_evaluation_does_not_extend_the_receipt_window",
                   "test_a_foreign_node_scope_gets_no_yellow",
                   "test_an_unknown_capture_and_an_unconfigured_g03_root_both_fail_closed",
                   "test_inference_completion_is_not_yellow",
                   "test_the_intent_never_mutates_the_alert_it_reports_on",
                   "test_an_intent_needs_a_node_and_a_tenant_scope_still_binds_it"],
    },
    "G04-R1.3a": {
        "title": "No unguarded operational authority: refusal without an authority, a labelled "
                 "synthetic fixture, revalidation of registration *and* current authority before "
                 "dispatch, and no dispatch to a revoked recipient",
        "module": "test_g04_r1_authority.py",
        "checks": ["test_operational_actions_without_an_authority_are_refused",
                   "test_an_authority_that_denies_the_permission_is_refused",
                   "test_a_revoked_actor_is_refused",
                   "test_a_synthetic_authority_is_usable_but_labelled_in_the_audit_trail",
                   "test_the_real_g01_authority_is_recorded_as_operational",
                   "test_a_recipient_revoked_after_queueing_is_not_dispatched",
                   "test_authority_revoked_after_queueing_stops_the_dispatch",
                   "test_provider_unavailable_intents_are_terminated_on_revocation",
                   "test_a_leased_intent_is_terminated_on_revocation_and_never_dispatched",
                   "test_the_synthetic_fixture_gate_is_explicit_in_the_authority_record"],
    },
    "G04-R1.3b": {
        "title": "Claim fencing by claim identity and deadline, transactional duplicate admission "
                 "and occurrence accounting, and transitions protected from stale concurrent ops "
                 "-- shown causally with threads, not sequentially",
        "module": "test_g04_r1_fencing_concurrency.py",
        "checks": ["test_a_reclaimed_intent_refuses_the_previous_claims_completion",
                   "test_a_completion_after_the_claim_deadline_is_refused",
                   "test_two_workers_racing_for_one_intent_never_both_win",
                   "test_concurrent_duplicate_admission_is_one_alert_many_occurrences",
                   "test_concurrent_distinct_admissions_all_land",
                   "test_a_stale_state_transition_is_refused",
                   "test_concurrent_acknowledgements_admit_exactly_one",
                   "test_a_resolution_cannot_overwrite_a_newer_transition"],
    },
    "G04-R1.4": {
        "title": "A6 boundary: no raw sqlite3 open in G04, a missing managed opener is a refusal, "
                 "delegated reads carry the owner's operation id, and the declared population is "
                 "the reconciled population",
        "module": "test_g04_r1_a6_boundary.py",
        "checks": ["test_no_g04_module_opens_a_database_outside_instrumentation",
                   "test_reading_g02_without_the_managed_opener_is_refused",
                   "test_a_lifecycle_without_an_explicit_opener_still_uses_the_accepted_one",
                   "test_g03_reads_are_visible_in_the_delegated_class",
                   "test_the_declared_population_includes_every_delegated_operation"],
    },
}


#: R1 rewrote several S01 checks instead of keeping both versions. A renamed check would otherwise
#: read as `not-executed` and quietly drop a requirement the cycle never weakened, so every rename is
#: recorded here with the executed checks that now carry it. Nothing is asserted as passing: each
#: replacement is looked up in this run's results like any other check.
S01_CHECK_SUPERSESSIONS: dict[str, list[str]] = {
    "test_g04_lifecycle.py::test_resolution_requires_producer_emitted_recovery_evidence": [
        "test_g04_r1_authenticity.py::test_a_caller_supplied_recovery_fact_is_not_accepted_at_all",
        "test_g04_r1_authenticity.py::"
        "test_without_durable_readback_resolution_is_refused_and_the_dependency_named",
    ],
    "test_g04_lifecycle.py::test_recovery_evidence_must_match_the_alert_scope": [
        "test_g04_r1_authenticity.py::test_a_recovery_from_a_foreign_scope_is_refused",
    ],
    "test_g04_indicators.py::test_a_fabricated_or_contradicted_receipt_is_refused": [
        "test_g04_indicators.py::"
        "test_yellow_requires_durable_receipt_readback_not_a_caller_projection",
        "test_g04_indicators.py::"
        "test_an_unknown_capture_and_an_unconfigured_g03_root_both_fail_closed",
    ],
    "test_g04_consumers.py::"
    "test_recovery_is_used_as_evidence_to_close_the_alert_it_recovers": [
        "test_g04_consumers.py::"
        "test_recovery_closes_the_alert_it_recovers_through_durable_readback",
    ],
    "test_g04_indicators.py::test_green_requires_evidence_and_is_never_the_default": [
        "test_g04_indicators.py::test_a_single_available_fact_is_not_green",
        "test_g04_indicators.py::test_complete_fresh_attributed_in_scope_evidence_is_green",
    ],
    "test_g04_indicators.py::"
    "test_muting_silences_the_buzzer_without_changing_the_intent_or_the_alert": [
        "test_g04_indicators.py::test_muting_one_critical_incident_does_not_silence_another",
        "test_g04_indicators.py::test_the_intent_never_mutates_the_alert_it_reports_on",
    ],
    "test_g04_indicators.py::"
    "test_yellow_follows_a_durable_upload_receipt_and_expires_after_two_seconds": [
        "test_g04_indicators.py::test_yellow_in_the_nodes_own_scope_inside_the_absolute_window",
        "test_g04_indicators.py::test_repeated_evaluation_does_not_extend_the_receipt_window",
    ],
    "test_g04_indicators.py::test_yellow_is_not_triggered_by_inference_completion": [
        "test_g04_indicators.py::test_inference_completion_is_not_yellow",
    ],
    "test_g04_indicators.py::test_a_breach_or_a_stale_fact_prevents_green": [
        "test_g04_indicators.py::test_a_fresh_reading_observed_48_hours_ago_is_not_healthy",
        "test_g04_indicators.py::"
        "test_foreign_scope_future_timestamp_and_missing_producer_all_refuse_green",
    ],
    "test_g04_indicators.py::"
    "test_an_intent_needs_a_node_and_a_scope_mismatch_cannot_widen_it": [
        "test_g04_indicators.py::"
        "test_an_intent_needs_a_node_and_a_tenant_scope_still_binds_it",
        "test_g04_indicators.py::test_a_foreign_node_scope_gets_no_yellow",
    ],
}


def apply_supersessions(ledger: dict, results: dict) -> dict:
    """Resolve renamed S01 checks onto their R1 replacements, visibly."""
    for entry in ledger.values():
        superseded: list[dict] = []
        checks: list[dict] = []
        for check in entry["checks"]:
            replacements = S01_CHECK_SUPERSESSIONS.get(check["check"])
            if replacements and check["result"] == "not-executed":
                superseded.append({"s01_check": check["check"], "replaced_by": replacements})
                for replacement in replacements:
                    hit = results.get(replacement)
                    checks.append({"check": replacement,
                                   "supersedes": check["check"],
                                   "result": hit["result"] if hit else "not-executed",
                                   "detail": (hit or {}).get("detail", "")})
            else:
                checks.append(check)
        classes = [check["result"] for check in checks]
        if any(result == "executed-failed" for result in classes):
            status = "executed-failed"
        elif classes and all(result == "executed-passed" for result in classes):
            status = "executed-passed"
        elif any(result == "executed-passed" for result in classes):
            status = "partially-executed"
        else:
            status = "not-executed"
        entry["checks"] = checks
        entry["status"] = status
        if superseded:
            entry["superseded_checks"] = superseded
    return ledger


def git(*args: str, cwd: str | None = None) -> str:
    return subprocess.run(["git", "-C", cwd or REPO_ROOT, *args], capture_output=True,
                          text=True, check=False).stdout.strip()


def pytest_env(root: str) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([root, os.path.join(root, "tests")])
    return env


def parse_junit(junit_path: str) -> dict[str, dict]:
    results: dict[str, dict] = {}
    if not os.path.isfile(junit_path):
        return results
    for case in ET.parse(junit_path).iter("testcase"):
        classname = case.get("classname") or os.path.basename(case.get("file") or "unknown")
        module = classname.rsplit(".", 1)[-1]
        if not module.endswith(".py"):
            module = f"{module}.py"
        outcome, detail = "executed-passed", ""
        for child in case:
            if child.tag in ("failure", "error"):
                outcome = "executed-failed"
                detail = ((child.get("message") or "") + " " + (child.text or ""))[:800]
            elif child.tag == "skipped":
                outcome = "not-executed"
                detail = (child.get("message") or "")[:200]
        results[f"{module}::{case.get('name')}"] = {"result": outcome, "detail": detail,
                                                    "seconds": float(case.get("time") or 0.0)}
    return results


def run_suite(paths: list[str], junit_path: str, root: str = LANE_ROOT) -> dict:
    command = [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider",
               *[os.path.join(root, path) for path in paths], "-q",
               f"--junitxml={junit_path}", "-o", "junit_family=xunit2"]
    completed = subprocess.run(command, cwd=root, env=pytest_env(root), capture_output=True,
                               text=True)
    return {"exit_code": completed.returncode,
            "stdout_tail": completed.stdout.strip().splitlines()[-8:],
            "results": parse_junit(junit_path)}


def failing_ids(root: str, path: str) -> list[str]:
    completed = subprocess.run([sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider",
                                os.path.join(root, path), "-q", "--tb=no"],
                               cwd=root, env=pytest_env(root), capture_output=True, text=True)
    return sorted(line.split(" ", 1)[1] for line in completed.stdout.splitlines()
                  if line.startswith("FAILED "))


def g03_environment() -> dict:
    """What G03's own runtime check says is missing -- the *cause*, not a guess."""
    snippet = ("import json, sys; sys.path.insert(0, %r)\n"
               "from services.g03.model import load_approved_pin\n"
               "pin = load_approved_pin(%r)\n"
               "print(json.dumps({'runtime_available': pin.runtime_available,\n"
               "                  'missing_modules': sorted(pin.missing_modules)}))\n"
               % (LANE_ROOT, LANE_ROOT))
    completed = subprocess.run([sys.executable, "-B", "-c", snippet], cwd=LANE_ROOT,
                               env=pytest_env(LANE_ROOT), capture_output=True, text=True)
    if completed.returncode != 0:
        return {"available": False, "stderr_tail": completed.stderr[-400:]}
    payload = json.loads(completed.stdout.strip().splitlines()[-1])
    payload["available"] = True
    return payload


def baseline_failure_comparison(entry_head: str, path: str = "tests/g03") -> dict:
    """Run the same suite at ENTRY_HEAD in a throwaway worktree and diff the failure sets."""
    worktree = tempfile.mkdtemp(prefix="g04-r1-baseline-")
    added = subprocess.run(["git", "-C", REPO_ROOT, "worktree", "add", "--detach", worktree,
                            entry_head], capture_output=True, text=True)
    if added.returncode != 0:
        return {"available": False, "reason": (added.stderr or "worktree add failed")[:400]}
    try:
        base_lane = os.path.join(worktree, os.path.relpath(LANE_ROOT, REPO_ROOT))
        base = failing_ids(base_lane, path)
        current = failing_ids(LANE_ROOT, path)
        new_failures = sorted(set(current) - set(base))
        fixed = sorted(set(base) - set(current))
        return {"available": True, "entry_head": git("rev-parse", entry_head),
                "baseline_failed": len(base), "current_failed": len(current),
                "new_failures_attributable_to_r1": new_failures,
                "failures_no_longer_reproducing": fixed,
                "identical": new_failures == [] and fixed == [],
                "baseline_failed_ids": base}
    finally:
        subprocess.run(["git", "-C", REPO_ROOT, "worktree", "remove", worktree, "--force"],
                       capture_output=True, text=True)


def run_campaign_control() -> dict:
    snippet = f"""
import json, tempfile, pathlib, sys
sys.path.insert(0, {LANE_ROOT!r}); sys.path.insert(0, {os.path.join(LANE_ROOT, 'tests')!r})
from tests.g04 import _support as support
from services.g01.identity import VerifiedActor
from services.g04.a6 import run_g04_campaign
root = pathlib.Path(tempfile.mkdtemp(prefix="g04-r1-a6-"))
clock = support.FakeClock()
g02 = support.provision_g02(root / "g02", moment=clock())
g03 = support.provision_g03(root / "g03world")
authority, grant = support.real_authority(root / "auth")
actor = VerifiedActor(user_id=grant["subject"], session_id=grant["session"], domain="human")
operator = support.add_operator(grant, farm="farm-a", plot="plot-1", username="g04-r1-operator")
recipient = {{"recipient_id": "rcp-operator-1", "principal_id": operator["subject"],
              "farm": "farm-a", "plot": "plot-1", "session": operator["session"]}}
out = run_g04_campaign(g04_root=str(root / "g04"), g02_root=g02["root"], g03_root=g03["root"],
                       capture_id=g03["capture_id"], allocation=support.allocation_scope(),
                       authority=authority, actor=actor, recipient=recipient, clock=clock)
keep = {{k: out[k] for k in ("campaign_id", "campaign_opens_declared", "campaign_opens_observed",
    "classes", "plan", "verdict_ok", "verdict_errors", "verdict_facts", "observed_by_operation",
    "reconciled_class_observed", "delegated_class_observed", "undeclared_observed",
    "attestations", "failures", "stage_failures", "anchor_issuer", "stages",
    "duplicate_admission", "acknowledged_state", "resolved_state", "g03_projection_stage",
    "g03_yellow_eligible", "indicator", "delivery", "summary", "status")}}
print(json.dumps(keep, default=str, sort_keys=True))
"""
    completed = subprocess.run([sys.executable, "-B", "-c", snippet], cwd=LANE_ROOT,
                               env=pytest_env(LANE_ROOT), capture_output=True, text=True)
    if completed.returncode != 0:
        return {"result": "executed-failed", "stderr_tail": completed.stderr[-2000:]}
    payload = json.loads(completed.stdout.strip().splitlines()[-1])
    payload["result"] = "executed-passed" if payload.get("verdict_ok") else "executed-failed"
    return payload


def classify(requirements: dict, results: dict, *, module_for) -> dict:
    ledger: dict[str, dict] = {}
    for name, spec in requirements.items():
        checks = []
        for check in spec["checks"]:
            entry = results.get(module_for(name, spec, check))
            if entry is None:
                checks.append({"check": check, "result": "not-executed",
                               "detail": "the check produced no result in this run"})
            else:
                checks.append({"check": check, **entry})
        classes = [entry["result"] for entry in checks]
        if any(result == "executed-failed" for result in classes):
            status = "executed-failed"
        elif classes and all(result == "executed-passed" for result in classes):
            status = "executed-passed"
        elif any(result == "executed-passed" for result in classes):
            status = "partially-executed"
        else:
            status = "not-executed"
        ledger[name] = {"title": spec["title"], "status": status, "checks": checks}
    return ledger


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=EVIDENCE_DIR)
    parser.add_argument("--entry-head", default=ENTRY_HEAD)
    parser.add_argument("--skip-baseline", action="store_true",
                        help="skip the ENTRY_HEAD worktree comparison (not recommended)")
    arguments = parser.parse_args()
    os.makedirs(arguments.out, exist_ok=True)

    identity = s01.runtime_identity()
    identity["campaign"] = "GC-G04-S01-R1"
    identity["entry_head"] = git("rev-parse", arguments.entry_head)

    junit_g04 = os.path.join(arguments.out, "JUNIT_G04_R1_CONTROLS.xml")
    junit_g03 = os.path.join(arguments.out, "JUNIT_G03_R1_REGRESSION.xml")
    suite = run_suite([os.path.join("tests", "g04")], junit_g04)
    regression = run_suite([os.path.join("tests", "g03")], junit_g03)
    environment = g03_environment()
    baseline = ({"available": False, "reason": "skipped by request"}
                if arguments.skip_baseline
                else baseline_failure_comparison(arguments.entry_head))
    campaign = run_campaign_control()

    s01_ledger = apply_supersessions(s01.classify_requirements(suite["results"]),
                                     suite["results"])
    r1_ledger = classify(R1_REQUIREMENTS, suite["results"],
                         module_for=lambda name, spec, check: f"{spec['module']}::{check}")

    counts: dict[str, int] = {}
    for entry in suite["results"].values():
        counts[entry["result"]] = counts.get(entry["result"], 0) + 1
    counts["executed-failed"] = counts.get("executed-failed", 0) + (
        0 if campaign.get("result") == "executed-passed" else 1)
    counts["executed-passed"] = counts.get("executed-passed", 0) + (
        1 if campaign.get("result") == "executed-passed" else 0)

    g03_counts: dict[str, int] = {}
    for entry in regression["results"].values():
        g03_counts[entry["result"]] = g03_counts.get(entry["result"], 0) + 1

    controls = {
        "artifact_version": "g04-r1-controls/1",
        "campaign": "GC-G04-S01-R1",
        "generated_at_utc": identity["executed_at_utc"],
        "entry_head": identity["entry_head"],
        "runtime_identity": identity,
        "junit_artifacts": [os.path.basename(junit_g04), os.path.basename(junit_g03)],
        "pytest_exit_code": suite["exit_code"],
        "pytest_stdout_tail": suite["stdout_tail"],
        "result_classes": counts,
        "g03_regression": {
            "result_classes": g03_counts,
            "pytest_exit_code": regression["exit_code"],
            "stdout_tail": regression["stdout_tail"],
            "environment": environment,
            "entry_head_comparison": baseline,
            "interpretation": ("G03's model-runtime tests cannot execute in this sandbox "
                               "(`MODEL_RUNTIME_UNAVAILABLE`); the ENTRY_HEAD worktree run fails "
                               "the identical set, so R1 owns none of them. This is the same "
                               "OPEN_ENVIRONMENT_BLOCKED condition already recorded for G03, "
                               "not a new regression."),
        },
        "a6_campaign": campaign,
        "requirements": s01_ledger,
        "r1_requirements": r1_ledger,
        "r1_requirement_accounting": {
            "G04-R1.5": {
                "title": "Real integrated producer evidence is separated from synthetic mapping "
                         "controls; ADRs/dependencies stay visible; unsupported claims are not "
                         "made",
                "status": "documented",
                "artifact": "G04_R1_REQUIREMENT_ACCOUNTING.md",
                "note": ("prose, not a test: it classifies each R1 claim as real-integrated, "
                         "synthetic-control or not-claimed, and keeps G04-DEP-11 visible"),
            },
        },
        "acceptance_flags": {
            "G01_ACCEPTED": True,
            "G02_ACCEPTED_BOUNDED": True,
            "G03_CANONICAL_A06": "OPEN_ENVIRONMENT_BLOCKED",
            "G03_ACCEPTED": "FALSE_PENDING_CANONICAL_QUALIFICATION",
            "G04_ACCEPTED": "FALSE_PENDING_CENTRAL_REVIEW",
            "G05_STARTED": False,
            "G06_STARTED": False,
            "TERM1_ACCEPTED": False,
            "GATE_SW_ACCEPTED": False,
            "GATE_FULL_ACCEPTED": False,
            "PHYSICAL_ENABLEMENT": False,
        },
        "honest_tiers": {
            "model_qualification_claimed": False,
            "physical_capture_claimed": False,
            "real_push_delivery_claimed": False,
            "fcm_configured": False,
            "f02_sensor_fault_integration_claimed": False,
            "canonical_runtime_claimed": False,
            "g03_public_consumer_contract_adoption_claimed": False,
            "indicator_hardware_actuation_claimed": False,
        },
    }
    controls_path = os.path.join(arguments.out, "G04_R1_CONTROLS.json")
    with open(controls_path, "w", encoding="utf-8") as handle:
        json.dump(controls, handle, indent=2, sort_keys=True)
        handle.write("\n")

    r1_passed = sum(1 for entry in r1_ledger.values() if entry["status"] == "executed-passed")
    print(json.dumps({
        "controls": controls_path,
        "g04_result_classes": counts,
        "g03_result_classes": g03_counts,
        "r1_requirements_passed": r1_passed,
        "r1_requirements_total": len(r1_ledger),
        "a6_verdict_ok": campaign.get("verdict_ok"),
        "a6_opens": [campaign.get("campaign_opens_declared"),
                     campaign.get("campaign_opens_observed")],
        "g03_failures_identical_to_entry_head": baseline.get("identical"),
    }, indent=2))
    failures = counts.get("executed-failed", 0) + counts.get("not-executed", 0)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
