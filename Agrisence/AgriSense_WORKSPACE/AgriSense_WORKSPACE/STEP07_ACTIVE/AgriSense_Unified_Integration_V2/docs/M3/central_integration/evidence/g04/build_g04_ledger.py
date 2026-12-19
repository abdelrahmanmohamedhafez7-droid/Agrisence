#!/usr/bin/env python3
"""Build the CP00 requirement ledger and the CP06 qualification record from executed evidence.

Both artifacts are generated from `G04_CONTROLS.json`, which the control script produced by
running the suite and the A6 campaign. Nothing in the ledger asserts a requirement passed unless a
JUnit check says it did; the generation is therefore the evidence's transcription, not a second
opinion.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

EVIDENCE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = subprocess.run(["git", "-C", EVIDENCE_DIR, "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True).stdout.strip()


def _lane_root(start: str) -> str:
    current = os.path.abspath(start)
    while current != os.path.dirname(current):
        if os.path.isdir(os.path.join(current, "services", "g04")):
            return current
        current = os.path.dirname(current)
    raise SystemExit("lane root not found")


LANE_ROOT = _lane_root(EVIDENCE_DIR)

DEPENDENCIES = [
    {"id": "G04-DEP-01", "state": "OPEN",
     "summary": "P7's CP05 Independent Central disposition is still pending; P7 gates 0/1/4/7/9 "
                "remain open and all 18 P7 interface ids are synthetic/fixture-classed",
     "consequence": "G04 adopts P7's pure evidence adapter by pinned digest and its documented "
                    "policy values only. It does not adopt P7 lifecycle, outbox or indicator "
                    "stores, does not reuse P7 identifiers, and claims no P7 acceptance.",
     "owner": "Central (P7 review)"},
    {"id": "G04-DEP-02", "state": "OPEN",
     "summary": "No accepted scope authority supplies tenant/crop/device labels to an alerting "
                "consumer",
     "consequence": "G04 binds producer farm/plot to allocation-configured tenant/crop/device "
                    "labels (AllocationScope). A production deployment needs an accepted scope "
                    "authority; until then the labels are candidate configuration.",
     "owner": "P5/G01"},
    {"id": "G04-DEP-03", "state": "OPEN",
     "summary": "FCM (or any external provider) is not configured in this environment",
     "consequence": "Delivery is exercised against an in-process provider double; provider-"
                    "unavailable is a first-class outcome. No real push is claimed "
                    "(real_push_delivery_claimed=false).",
     "owner": "Deployment configuration"},
    {"id": "G04-DEP-04", "state": "OPEN",
     "summary": "G01's accepted permission matrix has no alert permissions (14 permissions, "
                "roles owner/operator/viewer)",
     "consequence": "G04 maps its operations onto existing permissions (inventory:read, "
                    "device:manage) rather than extending the accepted matrix. A production "
                    "alerts:* permission needs an owner-approved G01 extension; the smallest "
                    "proposed delta is recorded here and NOT applied.",
     "proposed_delta": "add `alerts:read` and `alerts:act` to G01's PERMISSION_MATRIX with "
                       "viewer=alerts:read, operator=alerts:read+alerts:act, owner=both, and "
                       "re-derive the accepted matrix digest; no other G01 change.",
     "owner": "G01 owner (Central)"},
    {"id": "G04-DEP-05", "state": "OPEN",
     "summary": "P4's per-node indicator contract remains a proposal (`p2-g04-proposed/1.0.0`)",
     "consequence": "G04 emits indicator *intent* only. No GPIO, no firmware, no device binding, "
                    "and no claim that a node displayed anything "
                    "(physical_enablement=false).",
     "owner": "P4/Central"},
    {"id": "G04-DEP-06", "state": "OPEN",
     "summary": "Alert policy numbers are candidate policy, not owner-approved",
     "consequence": "Severity mapping, 300 s dedup window, 20-admission storm limit, 900 s "
                    "freshness bound and the S1/S2 assignment are declared in "
                    "services/g04/constants.py and marked candidate policy. Approval is required "
                    "before production use.",
     "owner": "Central / operations owner"},
    {"id": "G04-DEP-07", "state": "OPEN_ENVIRONMENT_BLOCKED",
     "summary": "G03's canonical A06 qualification remains environment-blocked (payload "
                "unrecoverable, host floors unmet)",
     "consequence": "G04's qualification is bounded engineering evidence in the sandbox runtime. "
                    "It does not qualify G03, does not satisfy the canonical A06 requirement, and "
                    "cannot substitute for it.",
     "owner": "Central / P1 runtime"},
    {"id": "G04-DEP-08", "state": "MONITORED",
     "summary": "G02 handoff consumption depends on `g02-p7-handoff/1` as accepted",
     "consequence": "The consumer maps the four accepted kinds and skips unknown ones by name; a "
                    "handoff version change requires re-running the CP02 controls.",
     "owner": "G02"},
    {"id": "G04-DEP-09", "state": "MONITORED",
     "summary": "G03 projection consumption depends on `g03-consumer-projection/1.0`",
     "consequence": "G04 reads through G03's own ConsumerProjection and treats stage names as "
                    "opaque labels; a G03 contract change requires re-running the CP02 controls.",
     "owner": "G03"},
    {"id": "G04-DEP-11", "state": "OPEN",
     "summary": "G03's accepted boundary control forbids any service outside G03 from importing "
                "`services/g03/projection.py`",
     "consequence": "G04 does not import it. G04 reads the same durable rows G03's projection "
                    "reads (`g03_capture`, `g03_receipt`) through G03's own accepted `G03Store` on "
                    "G04's A6 ledger, and derives the published stage labels with an explicit "
                    "crosswalk that a test pins against G03's own projection output. A production "
                    "consumer contract would be cleaner; that needs a G03 owner decision.",
     "proposed_delta": "G03 exposes an accepted read-only consumer entry point (for example "
                       "`services/g03/consumer.py` re-exporting stage labels plus a receipt view) "
                       "and widens its boundary control to name the sanctioned consumers; no G03 "
                       "behaviour change and no schema change.",
     "owner": "G03 owner (Central)"},
    {"id": "G04-DEP-10", "state": "BOUNDED",
     "summary": "Durability is a single SQLite file on one host",
     "consequence": "BEGIN IMMEDIATE serialisation, WAL, hash-chained audit and lease recovery "
                    "are exercised for one host with concurrent threads. Multi-host or "
                    "multi-writer-over-network operation is out of scope and is not claimed.",
     "owner": "G04"},
]

EXCLUSIONS = [
    "no physical actuation: no GPIO, no firmware, no device write path (PHYSICAL_ENABLEMENT=false)",
    "no external delivery channel activation: no FCM credentials, no provider configured",
    "no scheduling, capture, inference or admission logic: G04 is a consumer of G02 and G03",
    "no modification of G01/G02/G03/F01-F05/A6 or any P7 producer implementation",
    "no G05, G06, TERM1, gate-level or integrated acceptance activity",
    "no merge, deployment, or protected-ref modification",
]

CONTRACTS = {
    "g02_consumer_contract": {
        "version": "g02-p7-handoff/1",
        "read_operation": "g04-g02-handoff-read (delegated, query_only, read-only on g02_audit)",
        "kinds_consumed": ["terminal_failure", "blocked_dependency", "outcome_uncertain",
                           "recovery"],
        "recovery_use": "recovery is evidence for resolution, never an alert cause",
        "unknown_kinds": "skipped by name, with the skip recorded in the admission report",
        "producer_edits": "none",
    },
    "g03_projection_contract": {
        "version": "g03-consumer-projection/1.0",
        "read_operation": "g03-state-read through G03's own G03Store durable reads (delegated, "
                          "read-only, on G04's A6 ledger); the internal projection module is NOT "
                          "imported, per G03's accepted boundary control",
        "stages_consumed": ["NO_ADMITTED_CAPTURE", "PENDING_CAPTURE", "DURABLE_UPLOAD_RECEIPT",
                            "INFERENCE_PENDING", "INFERENCE_RETRY_PENDING", "RESULT_AVAILABLE",
                            "INCONCLUSIVE", "UNAVAILABLE_OR_DEGRADED", "TERMINAL_FAILURE"],
        "yellow_trigger": "DURABLE_UPLOAD_RECEIPT/INFERENCE_PENDING within 2 s of the durable "
                          "receipt; never an inference completion",
        "label_use": "G04 never shows a model label; it only alerts on degradation stages",
        "producer_edits": "none",
    },
}


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", REPO_ROOT, *args], capture_output=True,
                          text=True, check=False).stdout.strip()


def calculate_readiness(requirements: list[dict], controls: dict) -> dict:
    statuses = {entry["status"] for entry in requirements}
    open_dependencies = [entry["id"] for entry in DEPENDENCIES
                         if entry["state"] != "BOUNDED"]
    executed_failed = controls["result_classes"].get("executed-failed", 0)
    not_executed = controls["result_classes"].get("not-executed", 0)
    if executed_failed:
        verdict = "G04_BOUNDED_ENGINEERING_CANDIDATE_WITH_FAILURES"
    elif not_executed or statuses - {"executed-passed"}:
        verdict = "G04_BOUNDED_ENGINEERING_CANDIDATE_PARTIALLY_QUALIFIED"
    else:
        verdict = "G04_BOUNDED_ENGINEERING_CANDIDATE_EXECUTED_PASSED_PENDING_CENTRAL_REVIEW"
    return {
        "verdict": verdict,
        "requirements_executed_passed": sum(1 for entry in requirements
                                            if entry["status"] == "executed-passed"),
        "requirements_total": len(requirements),
        "executed_checks_passed": controls["result_classes"].get("executed-passed", 0),
        "executed_checks_failed": executed_failed,
        "checks_not_executed": not_executed,
        "open_dependencies": open_dependencies,
        "acceptance": "FALSE_PENDING_CENTRAL_REVIEW",
        "derived_from": ["G04_CONTROLS.json", "JUNIT_G04_CONTROLS.xml"],
        "not_derived_from": ["declaration", "prior intent", "the campaign's own status field"],
    }


def main() -> int:
    with open(os.path.join(EVIDENCE_DIR, "G04_CONTROLS.json"), encoding="utf-8") as handle:
        controls = json.load(handle)
    requirements = [{"id": key, "title": value["title"], "status": value["status"],
                     "checks": [{"check": check["check"], "result": check["result"]}
                                for check in value["checks"]]}
                    for key, value in sorted(controls["requirements"].items())]
    sys.path.insert(0, LANE_ROOT)
    from services.g04 import p7_adoption

    ledger = {
        "artifact_version": "g04-requirement-ledger/1",
        "campaign": "GC-G04-S01",
        "entry_state": {
            "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
            "head": git("rev-parse", "HEAD"),
            "tree": git("rev-parse", "HEAD^{tree}"),
            "protected_state_preserved": {
                "G01_ACCEPTED": True, "G02_ACCEPTED_BOUNDED": True,
                "G03_CANONICAL_A06": "OPEN_ENVIRONMENT_BLOCKED",
                "G03_ACCEPTED": "FALSE_PENDING_CANONICAL_QUALIFICATION",
                "G04_ACCEPTED": "FALSE_PENDING_CENTRAL_REVIEW",
                "G05_STARTED": False, "G06_STARTED": False, "TERM1_ACCEPTED": False,
                "GATE_SW_ACCEPTED": False, "GATE_FULL_ACCEPTED": False,
                "PHYSICAL_ENABLEMENT": False}},
        "p7_adoption": p7_adoption.adoption_facts(),
        "consumer_contracts": CONTRACTS,
        "requirements": requirements,
        "dependencies": DEPENDENCIES,
        "exclusions": EXCLUSIONS,
        "unresolved_dependency_register": [entry["id"] for entry in DEPENDENCIES],
    }
    with open(os.path.join(EVIDENCE_DIR, "G04_REQUIREMENT_LEDGER.json"), "w",
              encoding="utf-8") as handle:
        json.dump(ledger, handle, indent=2, sort_keys=True)
        handle.write("\n")

    readiness = calculate_readiness(requirements, controls)
    qualification = {
        "artifact_version": "g04-qualification/1",
        "campaign": "GC-G04-S01",
        "runtime_identity": controls["runtime_identity"],
        "result_classes": controls["result_classes"],
        "readiness": readiness,
        "a6_reconciliation": {
            "campaign_id": controls["a6_campaign"].get("campaign_id"),
            "declared_opens": controls["a6_campaign"].get("campaign_opens_declared"),
            "observed_opens": controls["a6_campaign"].get("campaign_opens_observed"),
            "verdict_ok": controls["a6_campaign"].get("verdict_ok"),
            "verdict_errors": controls["a6_campaign"].get("verdict_errors"),
            "observed_by_operation": controls["a6_campaign"].get("observed_by_operation"),
            "undeclared_observed": controls["a6_campaign"].get("undeclared_observed"),
            "attestations": controls["a6_campaign"].get("attestations"),
            "failures": controls["a6_campaign"].get("failures"),
            "additive": ("a fresh campaign id on a fresh allocation; G03's own reconciliation "
                         "artifacts are neither reused nor rewritten"),
        },
        "honest_tiers": controls["honest_tiers"],
        "protected_state": ledger["entry_state"]["protected_state_preserved"],
        "unresolved_dependencies": [entry for entry in DEPENDENCIES
                                    if entry["state"] != "BOUNDED"],
        "not_claimed": [
            "G04 acceptance (Central review pending)",
            "canonical A06 / G03 qualification",
            "real push delivery or any external provider activation",
            "physical device behaviour (no GPIO, no firmware)",
            "multi-host durability",
        ],
    }
    with open(os.path.join(EVIDENCE_DIR, "G04_QUALIFICATION.json"), "w",
              encoding="utf-8") as handle:
        json.dump(qualification, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps({"ledger": "G04_REQUIREMENT_LEDGER.json",
                      "qualification": "G04_QUALIFICATION.json",
                      "verdict": readiness["verdict"],
                      "requirements": f"{readiness['requirements_executed_passed']}/"
                                      f"{readiness['requirements_total']}"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
