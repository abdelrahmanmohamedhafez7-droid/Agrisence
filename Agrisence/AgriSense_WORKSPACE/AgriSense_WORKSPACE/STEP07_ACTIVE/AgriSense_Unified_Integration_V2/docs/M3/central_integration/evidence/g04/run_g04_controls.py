#!/usr/bin/env python3
"""GC-G04-S01 / CP05-CP06: execute the G04 controls and write the evidence artifacts.

What this script does, in order:

1. records the runtime identity it is executing in (and states plainly what it is *not*);
2. runs the G04 suite through pytest with a JUnit artifact (`JUNIT_G04_CONTROLS.xml`);
3. runs the A6 campaign in-process on a fresh allocation and records the reconciliation;
4. maps every executed check onto the requirement ledger, classifying each result as
   `executed-passed`, `executed-failed`, `environment-blocked` or `not-executed`;
5. writes `G04_CONTROLS.json` and `G04_QUALIFICATION.json`.

Nothing here decides whether G04 is accepted. It reports what executed, and the acceptance flag it
writes is `G04_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW` because acceptance is Central's call.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

EVIDENCE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = subprocess.run(["git", "-C", EVIDENCE_DIR, "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True).stdout.strip()


def _lane_root(start: str) -> str:
    """The lane root, found by its layout rather than by counting directory levels."""
    current = os.path.abspath(start)
    while current != os.path.dirname(current):
        if os.path.isdir(os.path.join(current, "services", "g04")) and os.path.isdir(
                os.path.join(current, "tests", "g04")):
            return current
        current = os.path.dirname(current)
    raise SystemExit(f"lane root not found from {start!r}")


LANE_ROOT = _lane_root(EVIDENCE_DIR)

#: The requirement ledger's checks. Each requirement names the executed checks that would
#: evidence it; a check absent from the JUnit artifact is `not-executed`, not `passed`.
REQUIREMENTS: dict[str, dict] = {
    "G04-R01": {
        "title": "P7 adoption is by identity and refuses an unverified component",
        "checks": ["test_g04_contracts.py::test_pinned_p7_blobs_match_their_recorded_digests",
                   "test_g04_contracts.py::"
                   "test_adapter_is_executed_from_the_pinned_ref_not_copied_into_the_lane",
                   "test_g04_contracts.py::test_adoption_record_states_what_was_not_adopted_and_why"],
    },
    "G04-R02": {
        "title": "Alert identity is deterministic and excludes producer state",
        "checks": ["test_g04_contracts.py::"
                   "test_candidate_identity_excludes_state_so_a_conflicting_replay_cannot_be_a_"
                   "new_event",
                   "test_g04_contracts.py::test_candidate_identity_separates_scope_and_tenant",
                   "test_g04_contracts.py::test_p7_vocabulary_is_enforced_for_f02c_families"],
    },
    "G04-R03": {
        "title": "Alert admission is durable, atomic with its notifications, and scoped",
        "checks": ["test_g04_lifecycle.py::"
                   "test_admission_creates_alert_incident_and_outbox_intent_in_one_transaction",
                   "test_g04_lifecycle.py::"
                   "test_a_failure_mid_transaction_leaves_no_alert_and_no_notification",
                   "test_g04_lifecycle.py::"
                   "test_recipients_are_scoped_and_cross_scope_delivery_is_not_enqueued",
                   "test_g04_lifecycle.py::test_a_revoked_recipient_receives_nothing_new"],
    },
    "G04-R04": {
        "title": "Replay is deduplicated; distinct events are not merged; storms are suppressed "
                 "without losing the cause",
        "checks": ["test_g04_lifecycle.py::"
                   "test_the_same_event_replayed_is_one_alert_and_the_replay_is_recorded",
                   "test_g04_lifecycle.py::"
                   "test_a_conflicting_replay_with_a_different_state_is_still_the_same_event",
                   "test_g04_lifecycle.py::test_distinct_producer_events_are_distinct_alerts",
                   "test_g04_lifecycle.py::test_a_storm_is_suppressed_without_losing_the_first_"
                   "cause"],
    },
    "G04-R05": {
        "title": "Acknowledging is not resolving; resolution needs producer recovery evidence",
        "checks": ["test_g04_lifecycle.py::"
                   "test_an_acknowledgement_does_not_resolve_and_the_incident_stays_open",
                   "test_g04_lifecycle.py::"
                   "test_resolution_requires_producer_emitted_recovery_evidence",
                   "test_g04_lifecycle.py::test_recovery_evidence_must_match_the_alert_scope",
                   "test_g04_lifecycle.py::"
                   "test_mute_is_independent_of_resolution_and_of_the_alert_state"],
    },
    "G04-R06": {
        "title": "Refusals are explicit: stale, unavailable, unknown and unscoped facts never "
                 "become alerts",
        "checks": ["test_g04_lifecycle.py::"
                   "test_stale_unavailable_and_unknown_facts_are_refused_by_reason",
                   "test_g04_lifecycle.py::test_a_fact_without_a_farm_is_refused_rather_than_"
                   "defaulted",
                   "test_g04_outbox.py::"
                   "test_an_unknown_provider_outcome_is_refused_rather_than_recorded",
                   "test_g04_indicators.py::"
                   "test_a_fabricated_or_contradicted_receipt_is_refused"],
    },
    "G04-R07": {
        "title": "Durable audit history is a verifiable hash chain across restart",
        "checks": ["test_g04_lifecycle.py::"
                   "test_state_survives_a_restart_and_the_audit_chain_still_verifies",
                   "test_g04_lifecycle.py::test_a_tampered_audit_row_breaks_the_chain_detectably",
                   "test_g04_lifecycle.py::"
                   "test_open_alerts_and_audit_are_readable_after_concurrent_writers"],
    },
    "G04-R08": {
        "title": "G02 handoffs are consumed read-only; recovery is evidence, never an alert",
        "checks": ["test_g04_consumers.py::"
                   "test_g02_handoffs_are_read_only_from_the_accepted_store",
                   "test_g04_consumers.py::"
                   "test_terminal_and_uncertain_dispositions_become_alerts_and_recovery_does_not",
                   "test_g04_consumers.py::"
                   "test_recovery_is_used_as_evidence_to_close_the_alert_it_recovers",
                   "test_g04_consumers.py::test_consuming_the_same_handoffs_twice_is_idempotent"],
    },
    "G04-R09": {
        "title": "Producer unavailability stays unavailable and invents no alert",
        "checks": ["test_g04_consumers.py::"
                   "test_a_missing_g02_store_is_unavailable_and_invents_no_alert",
                   "test_g04_consumers.py::test_g03_an_unknown_capture_yields_nothing_and_no_"
                   "exception",
                   "test_g04_indicators.py::test_green_requires_evidence_and_is_never_the_default"],
    },
    "G04-R10": {
        "title": "G03 evidence is consumed through G03's durable rows and its boundary control is "
                 "respected; degradation is not inferred from pending inference",
        "checks": ["test_g04_consumers.py::test_g03_pending_inference_is_not_degradation",
                   "test_g04_consumers.py::"
                   "test_inference_degradation_is_admitted_from_a_failed_stage",
                   "test_g04_consumers.py::"
                   "test_the_stage_crosswalk_agrees_with_g03s_own_projection",
                   "test_g04_consumers.py::test_a_g03_fact_carrying_no_scope_is_refused"],
    },
    "G04-R11": {
        "title": "Notification intent is durable and delivered only on a provider `delivered`",
        "checks": ["test_g04_outbox.py::test_each_eligible_recipient_gets_exactly_one_intent",
                   "test_g04_outbox.py::"
                   "test_delivery_requires_the_provider_to_say_delivered",
                   "test_g04_outbox.py::"
                   "test_delivery_is_recorded_once_per_attempt_with_the_provider_reference"],
    },
    "G04-R12": {
        "title": "Leasing is exclusive and recovers after a crash",
        "checks": ["test_g04_outbox.py::"
                   "test_two_workers_claim_disjoint_sets_and_never_the_same_intent",
                   "test_g04_outbox.py::"
                   "test_a_delivery_outcome_can_only_come_from_the_lease_holder",
                   "test_g04_outbox.py::test_an_expired_lease_returns_the_intent_to_the_queue"],
    },
    "G04-R13": {
        "title": "Retry, backoff and terminal failure are recorded, not promised",
        "checks": ["test_g04_outbox.py::"
                   "test_a_provider_error_backs_off_and_is_not_claimable_before_its_time",
                   "test_g04_outbox.py::test_exhausted_attempts_are_terminal_and_named"],
    },
    "G04-R14": {
        "title": "An unavailable provider is reported as unavailable, never as delivered",
        "checks": ["test_g04_outbox.py::"
                   "test_a_provider_that_is_unavailable_is_reported_as_unavailable_not_failed",
                   "test_g04_outbox.py::test_no_dispatcher_means_provider_unavailable_and_the_"
                   "intent_is_not_abandoned",
                   "test_g04_outbox.py::"
                   "test_a_dispatcher_that_raises_is_a_provider_error_not_a_lost_intent"],
    },
    "G04-R15": {
        "title": "Recipient revocation terminates their pending intents",
        "checks": ["test_g04_outbox.py::"
                   "test_revoking_a_recipient_terminates_their_pending_intents"],
    },
    "G04-R16": {
        "title": "Red intent for an open critical alert; ack does not silence the buzzer",
        "checks": ["test_g04_indicators.py::"
                   "test_an_open_s1_alert_turns_the_intent_red_and_the_buzzer_critical",
                   "test_g04_indicators.py::test_acknowledging_does_not_silence_the_buzzer"],
    },
    "G04-R17": {
        "title": "Mute is independent of resolution and never hides the alert",
        "checks": ["test_g04_indicators.py::"
                   "test_muting_silences_the_buzzer_without_changing_the_intent_or_the_alert"],
    },
    "G04-R18": {
        "title": "Yellow follows a durable upload receipt for two seconds, not inference",
        "checks": ["test_g04_indicators.py::"
                   "test_yellow_follows_a_durable_upload_receipt_and_expires_after_two_seconds",
                   "test_g04_indicators.py::"
                   "test_yellow_is_not_triggered_by_inference_completion"],
    },
    "G04-R19": {
        "title": "Green requires evidence and fresh conditions; intent never mutates the alert",
        "checks": ["test_g04_indicators.py::test_a_breach_or_a_stale_fact_prevents_green",
                   "test_g04_indicators.py::"
                   "test_the_intent_never_mutates_the_alert_it_reports_on",
                   "test_g04_indicators.py::"
                   "test_an_intent_needs_a_node_and_a_scope_mismatch_cannot_widen_it"],
    },
    "G04-R20": {
        "title": "No physical actuation path exists in G04",
        "checks": ["test_g04_contracts.py::test_g04_has_no_physical_actuation_path",
                   "test_g04_contracts.py::"
                   "test_g04_does_not_open_a_database_of_its_own_outside_the_ledger",
                   "test_g04_contracts.py::test_only_declared_operations_can_be_opened"],
    },
    "G04-R21": {
        "title": "A6 accounting reconciles every open it declares on one shared ledger",
        "checks": ["test_g04_a6.py::test_the_campaign_reconciles_the_declared_population",
                   "test_g04_a6.py::"
                   "test_no_operation_is_undeclared_and_both_classes_are_populated",
                   "test_g04_a6.py::test_the_population_is_pinned_so_a_control_flow_drift_fails",
                   "test_g04_a6.py::test_a_wrong_declaration_fails_the_same_reconciler"],
    },
    "G04-R22": {
        "title": "The campaign exercises the reported behaviour end to end",
        "checks": ["test_g04_a6.py::test_the_campaign_exercised_the_behaviour_it_reports"],
    },
}


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", REPO_ROOT, *args], capture_output=True,
                          text=True, check=False).stdout.strip()


def runtime_identity() -> dict:
    return {
        "python": sys.version.split()[0],
        "python_implementation": platform.python_implementation(),
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "lane_branch": git("rev-parse", "--abbrev-ref", "HEAD"),
        "lane_head": git("rev-parse", "HEAD"),
        "lane_tree": git("rev-parse", "HEAD^{tree}"),
        "repo_root": REPO_ROOT,
        "executed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "canonical_p1_runtime": False,
        "model_qualification_claimed": False,
        "physical_capture_claimed": False,
        "note": ("this is the sandbox CPython 3.11 test runtime, not the canonical P1 runtime; "
                 "G03's canonical A06 qualification remains OPEN_ENVIRONMENT_BLOCKED and nothing "
                 "here is evidence for it"),
    }


def run_pytest(junit_path: str) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([LANE_ROOT, os.path.join(LANE_ROOT, "tests")])
    command = [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider",
               os.path.join(LANE_ROOT, "tests", "g04"), "-q",
               f"--junitxml={junit_path}", "-o", "junit_family=xunit2"]
    completed = subprocess.run(command, cwd=LANE_ROOT, env=env, capture_output=True, text=True)
    results: dict[str, dict] = {}
    if os.path.isfile(junit_path):
        tree = ET.parse(junit_path)
        for case in tree.iter("testcase"):
            classname = case.get("classname") or os.path.basename(case.get("file") or "unknown")
            module = classname.rsplit(".", 1)[-1]
            if not module.endswith(".py"):
                module = f"{module}.py"
            name = f"{module}::{case.get('name')}"
            outcome = "executed-passed"
            detail = ""
            for child in case:
                tag = child.tag
                if tag in ("failure", "error"):
                    outcome = "executed-failed"
                    detail = (child.get("message") or "")[:400]
                elif tag == "skipped":
                    outcome = "not-executed"
                    detail = (child.get("message") or "")[:200]
            results[name] = {"result": outcome, "detail": detail,
                             "seconds": float(case.get("time") or 0.0)}
    return {"exit_code": completed.returncode, "stdout_tail": completed.stdout.strip().splitlines()
            [-12:], "stderr_tail": completed.stderr.strip().splitlines()[-12:],
            "results": results}


def run_campaign_control() -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([LANE_ROOT, os.path.join(LANE_ROOT, "tests")])
    snippet = f"""
import json, tempfile, pathlib, sys
sys.path.insert(0, {LANE_ROOT!r}); sys.path.insert(0, {os.path.join(LANE_ROOT, 'tests')!r})
from tests.g04 import _support as support
from services.g04.a6 import run_g04_campaign
root = pathlib.Path(tempfile.mkdtemp(prefix="g04-cp05-"))
clock = support.FakeClock()
g02 = support.provision_g02(root / "g02", moment=clock())
g03 = support.provision_g03(root / "g03world")
out = run_g04_campaign(g04_root=str(root / "g04"), g02_root=g02["root"],
                       g03_root=g03["root"], capture_id=g03["capture_id"],
                       allocation=support.allocation_scope(), clock=clock)
keep = {{k: out[k] for k in ("campaign_id", "campaign_opens_declared", "campaign_opens_observed",
    "verdict_ok", "verdict_errors", "verdict_facts", "observed_by_operation",
    "reconciled_class_observed", "delegated_class_observed", "undeclared_observed",
    "attestations", "failures", "stage_failures", "anchor_issuer", "stages",
    "duplicate_admission", "acknowledged_state", "resolved_state",
    "g03_projection_stage", "g03_yellow_eligible", "indicator", "delivery", "summary",
    "status")}}
print(json.dumps(keep, default=str, sort_keys=True))
"""
    completed = subprocess.run([sys.executable, "-B", "-c", snippet], env=env, cwd=LANE_ROOT,
                               capture_output=True, text=True)
    if completed.returncode != 0:
        return {"result": "executed-failed", "stderr_tail": completed.stderr[-1500:]}
    payload = json.loads(completed.stdout.strip().splitlines()[-1])
    payload["result"] = "executed-passed" if payload.get("verdict_ok") else "executed-failed"
    return payload


def classify_requirements(results: dict) -> dict:
    ledger: dict[str, dict] = {}
    for requirement, spec in REQUIREMENTS.items():
        checks = []
        for check in spec["checks"]:
            entry = results.get(check)
            if entry is None:
                checks.append({"check": check, "result": "not-executed",
                               "detail": "the check produced no result in this run"})
            else:
                checks.append({"check": check, **entry})
        classes = [entry["result"] for entry in checks]
        if any(result == "executed-failed" for result in classes):
            status = "executed-failed"
        elif all(result == "executed-passed" for result in classes):
            status = "executed-passed"
        elif any(result == "executed-passed" for result in classes):
            status = "partially-executed"
        else:
            status = "not-executed"
        ledger[requirement] = {"title": spec["title"], "status": status, "checks": checks}
    return ledger


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=EVIDENCE_DIR)
    arguments = parser.parse_args()
    os.makedirs(arguments.out, exist_ok=True)
    junit_path = os.path.join(arguments.out, "JUNIT_G04_CONTROLS.xml")

    identity = runtime_identity()
    suite = run_pytest(junit_path)
    campaign = run_campaign_control()
    ledger = classify_requirements(suite["results"])

    counts: dict[str, int] = {}
    for entry in suite["results"].values():
        counts[entry["result"]] = counts.get(entry["result"], 0) + 1
    counts["executed-failed"] = counts.get("executed-failed", 0) + (
        0 if campaign.get("result") == "executed-passed" else 1)
    counts["executed-passed"] = counts.get("executed-passed", 0) + (
        1 if campaign.get("result") == "executed-passed" else 0)

    controls = {
        "artifact_version": "g04-controls/1",
        "campaign": "GC-G04-S01",
        "generated_at_utc": identity["executed_at_utc"],
        "runtime_identity": identity,
        "junit_artifact": os.path.basename(junit_path),
        "junit_present": os.path.isfile(junit_path),
        "pytest_exit_code": suite["exit_code"],
        "pytest_stdout_tail": suite["stdout_tail"],
        "pytest_stderr_tail": suite["stderr_tail"],
        "result_classes": counts,
        "a6_campaign": campaign,
        "requirements": ledger,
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
        "honest_tiers": {"model_qualification_claimed": False,
                         "physical_capture_claimed": False,
                         "real_push_delivery_claimed": False,
                         "canonical_runtime_claimed": False},
    }
    controls_path = os.path.join(arguments.out, "G04_CONTROLS.json")
    with open(controls_path, "w", encoding="utf-8") as handle:
        json.dump(controls, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps({"controls": controls_path, "result_classes": counts,
                      "verdict_ok": campaign.get("verdict_ok"),
                      "requirements_passed": sum(1 for entry in ledger.values()
                                                 if entry["status"] == "executed-passed"),
                      "requirements_total": len(ledger)}, indent=2))
    failures = counts.get("executed-failed", 0) + counts.get("not-executed", 0)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
