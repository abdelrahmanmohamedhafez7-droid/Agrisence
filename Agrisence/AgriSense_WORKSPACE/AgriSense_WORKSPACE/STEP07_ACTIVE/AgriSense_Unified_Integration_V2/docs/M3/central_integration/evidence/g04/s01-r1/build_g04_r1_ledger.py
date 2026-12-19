#!/usr/bin/env python3
"""GC-G04-S01-R1: build the R1 requirement ledger and the R1.5 accounting note.

The S01 ledger (`../G04_REQUIREMENT_LEDGER.json`) is read and never written. This builder adds:

* the status of every S01 requirement **as re-executed in this cycle**, including the renamed checks
  R1 introduced (the rename and its replacement are recorded in the entry, so nothing silently drops
  out of the ledger);
* the four R1 corrections with their executed checks;
* the R1.5 requirement accounting, which separates real integrated producer evidence from synthetic
  mapping controls from claims this cycle does **not** make;
* the dependency register with the dependencies R1 discovered.

Outputs `G04_R1_REQUIREMENT_LEDGER.json` and `G04_R1_REQUIREMENT_LEDGER.md` next to this script.
Exit code is non-zero if any S01 or R1 requirement is not `executed-passed` -- a ledger that reports
a failure is the point; a ledger that hides one is not.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

EVIDENCE_DIR = os.path.dirname(os.path.abspath(__file__))
S01_DIR = os.path.dirname(EVIDENCE_DIR)
REPO_ROOT = subprocess.run(["git", "-C", EVIDENCE_DIR, "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True).stdout.strip()

#: Dependencies R1 discovered while correcting G04. None of them was closed by editing an accepted
#: producer: each is recorded and, where it changes behaviour, the code refuses rather than assumes.
R1_DEPENDENCIES = [
    {"id": "G04-DEP-12", "owner": "G02", "state": "OPEN",
     "summary": ("G02's durable audit does not carry a producer-emitted recovery record for every "
                 "incident class G04 can admit"),
     "consequence": ("R1.1 resolution requires that record. Where it is absent the incident stays "
                     "open and the refusal names this dependency; G02's store was not edited "
                     "(`test_without_durable_readback_resolution_is_refused_and_the_dependency_"
                     "named`).")},
    {"id": "G04-DEP-13", "owner": "G03", "state": "OPEN",
     "summary": ("G03 exposes capture and receipt rows through its store (`G03Store`); no accepted "
                 "public consumer contract is adopted by an alerting consumer"),
     "consequence": ("R1.2 yellow and health evidence are read from G03's durable rows and the "
                     "receipt is verified per read. No consumer-contract adoption is claimed; the "
                     "contract-level dependency stays G04-DEP-09.")},
    {"id": "G04-DEP-14", "owner": "F02 / Central", "state": "OPEN",
     "summary": ("No F02 sensor-fault producer is integrated with G04: `f02c.liveness` states are "
                 "mapped through the pinned P7 vocabulary, which is a mapping control, not an "
                 "integration"),
     "consequence": ("No F02 sensor-fault integration is claimed anywhere in this cycle's evidence, "
                     "in either direction.")},
    {"id": "G04-DEP-15", "owner": "P4 / G05", "state": "MONITORED",
     "summary": ("Indicators remain intent-only: the per-node indicator contract is still the "
                 "proposal `p2-g04-proposed/1.0.0` and no actuation path exists"),
     "consequence": ("Every intent carries `physical_actuation_performed=false`; "
                     "`PHYSICAL_ENABLEMENT=FALSE` is unchanged by R1.")},
    {"id": "G04-DEP-16", "owner": "Deployment configuration", "state": "OPEN",
     "summary": ("No external notification channel exists; delivery is exercised against an "
                 "in-process provider double"),
     "consequence": ("`real_push_delivery_claimed=false`. What R1.3 adds is that a revoked "
                     "recipient's queued *and* provider-unavailable intents are terminated rather "
                     "than left claimable; it adds no channel. Refines G04-DEP-03.")},
]

#: R1.5. Each row is a claim, how it is evidenced, and what it therefore does not show.
ACCOUNTING = [
    {"claim": "Operational authority is the accepted G01 authority, re-derived per action",
     "class": "real-integrated",
     "basis": ["services/g01/identity.py:G01Authority, VerifiedActor",
               "tests/g04/test_g04_r1_authority.py::"
               "test_the_real_g01_authority_is_recorded_as_operational"],
     "not_shown": ("G01's accepted permission matrix has no alert permissions (G04-DEP-04); the "
                   "harness grants `inventory:read` to the operator. The gate is real, the "
                   "permission name is borrowed, and that is recorded rather than hidden.")},
    {"claim": "G02 handoffs are read from the accepted G02 store through the accepted opener",
     "class": "real-integrated",
     "basis": ["tests/g04/test_g04_consumers.py::"
               "test_g02_handoffs_are_read_only_from_the_accepted_store",
               "tests/g04/test_g04_r1_a6_boundary.py::"
               "test_a_lifecycle_without_an_explicit_opener_still_uses_the_accepted_one"],
     "not_shown": ("the producer side is untouched: G04 still cannot make G02 emit a recovery "
                   "record it does not emit (G04-DEP-12).")},
    {"claim": "G03 capture/receipt evidence and the 2 s yellow window come from G03's durable rows",
     "class": "real-integrated",
     "basis": ["tests/g04/test_g04_indicators.py::"
               "test_yellow_in_the_nodes_own_scope_inside_the_absolute_window",
               "tests/g04/test_g04_r1_a6_boundary.py::"
               "test_g03_reads_are_visible_in_the_delegated_class"],
     "not_shown": ("the inference runtime is absent (`torch`, `ultralytics`), so the *model* stage "
                   "is exercised through G03's own stage logic, not through a qualified model; "
                   "`G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED` stands.")},
    {"claim": "The stage crosswalk agrees with G03's own projection",
     "class": "real-integrated-with-test-only-import",
     "basis": ["tests/g04/test_g04_consumers.py::"
               "test_the_stage_crosswalk_agrees_with_g03s_own_projection"],
     "not_shown": ("`services/g03/projection.py` is imported in the *test* only, to compare "
                   "answers. No G04 service module imports it (G04-DEP-11 stays open and "
                   "enforced).")},
    {"claim": "Alert identity and delivery vocabulary follow the pinned P7 adapter",
     "class": "executed-by-digest-from-pinned-ref",
     "basis": ["services/g04/p7_adoption.py", "tests/g04/test_g04_contracts.py::"
               "test_adapter_is_executed_from_the_pinned_ref_not_copied_into_the_lane"],
     "not_shown": ("P7's CP05 disposition is pending, its gates 0/1/4/7/9 remain open and all 18 "
                   "interface ids are synthetic-classed (G04-DEP-01). No P7 acceptance claimed.")},
    {"claim": "Notification intent, retry, backoff, terminal failure and revocation",
     "class": "synthetic-control",
     "basis": ["services/g04/a6.py:MemoryDispatcher",
               "tests/g04/test_g04_outbox.py", "tests/g04/test_g04_r1_authority.py::"
               "test_provider_unavailable_intents_are_terminated_on_revocation"],
     "not_shown": ("FCM is not configured, so nothing here is evidence of push delivery "
                   "(G04-DEP-03/G04-DEP-16). `DELIVERED` means the double said `delivered`.")},
    {"claim": "Indicator intent under mute, ack and outstanding criticals",
     "class": "synthetic-control",
     "basis": ["tests/g04/test_g04_indicators.py::"
               "test_muting_one_critical_incident_does_not_silence_another"],
     "not_shown": ("intent-only: no lamp, buzzer or relay is driven (G04-DEP-15, "
                   "PHYSICAL_ENABLEMENT=FALSE).")},
    {"claim": "F02 sensor-fault integration",
     "class": "not-claimed",
     "basis": [],
     "not_shown": ("absent: `f02c.liveness` is mapped through the pinned P7 vocabulary as a "
                   "mapping control only (G04-DEP-14).")},
    {"claim": "Approved scope authority for tenant/crop/device labels",
     "class": "not-claimed",
     "basis": [],
     "not_shown": ("the labels are candidate allocation configuration (G04-DEP-02).")},
    {"claim": "G03 public consumer-contract adoption",
     "class": "not-claimed",
     "basis": [],
     "not_shown": ("evidence is read from G03's durable store; no contract is adopted "
                   "(G04-DEP-13).")},
    {"claim": "Canonical P1 runtime / G03 canonical A06 qualification",
     "class": "not-claimed",
     "basis": [],
     "not_shown": ("the payload is unrecoverable and the host floors are unmet "
                   "(G04-DEP-07, `G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED`).")},
]


def load(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def table(rows: list[list[str]]) -> str:
    width = [max(len(row[index]) for row in rows) for index in range(len(rows[0]))]
    lines = ["| " + " | ".join(cell.ljust(width[index]) for index, cell in enumerate(rows[0])) + " |",
             "|" + "|".join("-" * (size + 2) for size in width) + "|"]
    for row in rows[1:]:
        lines.append("| " + " | ".join(cell.ljust(width[index])
                                       for index, cell in enumerate(row)) + " |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=EVIDENCE_DIR)
    parser.add_argument("--controls", default=os.path.join(EVIDENCE_DIR,
                                                           "G04_R1_CONTROLS.json"))
    parser.add_argument("--s01-ledger", default=os.path.join(S01_DIR,
                                                             "G04_REQUIREMENT_LEDGER.json"))
    arguments = parser.parse_args()

    controls = load(arguments.controls)
    s01_ledger = load(arguments.s01_ledger)

    s01_requirements = []
    for name, entry in controls["requirements"].items():
        s01_requirements.append({"id": name, "title": entry["title"], "status": entry["status"],
                                 "checks": entry["checks"],
                                 "superseded_checks": entry.get("superseded_checks", [])})
    r1_requirements = [{"id": name, "title": entry["title"], "status": entry["status"],
                        "checks": entry["checks"], "superseded_checks": []}
                       for name, entry in controls["r1_requirements"].items()]

    dependencies = list(s01_ledger["dependencies"]) + R1_DEPENDENCIES
    unresolved = [dependency["id"] for dependency in dependencies
                  if dependency["state"] not in ("MONITORED", "BOUNDED")]

    ledger = {
        "artifact_version": "g04-r1-requirement-ledger/1",
        "campaign": "GC-G04-S01-R1",
        "correction_of": {"campaign": s01_ledger["campaign"],
                          "artifact_version": s01_ledger["artifact_version"],
                          "entry_head": controls["entry_head"],
                          "note": ("S01's ledger is preserved unedited next door; this document "
                                   "re-executes its requirements and records what R1 changed.")},
        "runtime_identity": controls["runtime_identity"],
        "executed_evidence": {"controls": "G04_R1_CONTROLS.json",
                             "junit": controls["junit_artifacts"],
                             "result_classes": controls["result_classes"]},
        "g03_regression": controls["g03_regression"],
        "a6_campaign": {"verdict_ok": controls["a6_campaign"].get("verdict_ok"),
                        "opens_declared": controls["a6_campaign"].get("campaign_opens_declared"),
                        "opens_observed": controls["a6_campaign"].get("campaign_opens_observed"),
                        "observed_by_operation":
                            controls["a6_campaign"].get("observed_by_operation"),
                        "reconciled_class_observed":
                            controls["a6_campaign"].get("reconciled_class_observed"),
                        "delegated_class_observed":
                            controls["a6_campaign"].get("delegated_class_observed"),
                        "undeclared_observed": controls["a6_campaign"].get("undeclared_observed"),
                        "attestations": controls["a6_campaign"].get("verdict_facts", {})
                        .get("attestations"),
                        "failures": controls["a6_campaign"].get("verdict_facts", {}).get("failures")},
        "requirements": s01_requirements,
        "r1_requirements": r1_requirements,
        "requirement_accounting": ACCOUNTING,
        "dependencies": dependencies,
        "unresolved_dependency_register": unresolved,
        "p7_adoption": s01_ledger["p7_adoption"],
        "consumer_contracts": s01_ledger["consumer_contracts"],
        "exclusions": s01_ledger["exclusions"],
        "honest_tiers": controls["honest_tiers"],
        "acceptance_flags": controls["acceptance_flags"],
    }
    json_path = os.path.join(arguments.out, "G04_R1_REQUIREMENT_LEDGER.json")
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(ledger, handle, indent=2, sort_keys=True)
        handle.write("\n")

    identity = controls["runtime_identity"]
    flags = ", ".join(f"`{key}={value}`" for key, value in controls["acceptance_flags"].items())
    s01_passed = sum(1 for entry in s01_requirements if entry["status"] == "executed-passed")
    r1_passed = sum(1 for entry in r1_requirements if entry["status"] == "executed-passed")

    lines = [
        "# GC-G04-S01-R1 — requirement ledger and correction accounting",
        "",
        f"**Status flags:** {flags}.",
        "",
        f"**Correction of:** GC-G04-S01 (entry `{controls['entry_head']}`). S01's artifacts are",
        "preserved unedited in `../`; everything here is additive.",
        "",
        f"**Executed:** {identity['executed_at_utc']} on `{identity['python']}` "
        f"(`{identity['python_executable']}`), lane HEAD `{identity['lane_head'][:12]}`, "
        f"tree `{identity['lane_tree'][:12]}`.",
        "This is the sandbox CPython test runtime, **not** the canonical P1 runtime.",
        "",
        "Machine-readable companion: `G04_R1_REQUIREMENT_LEDGER.json`. Executed evidence:",
        "`G04_R1_CONTROLS.json`, `JUNIT_G04_R1_CONTROLS.xml`, `JUNIT_G03_R1_REGRESSION.xml`.",
        "",
        "---",
        "",
        "## 1. What this cycle corrected",
        "",
        table([["Correction", "What was wrong", "What now holds", "Evidence"],
               ["R1.1 producer authenticity",
                "`resolve()` accepted a caller-supplied provenance label",
                "resolution reads G02's durable audit itself: recomputed `event_id`, contract "
                "version, same `source_record_id`, exact scope, `recorded >= fault`, not future, "
                "age-bounded; absent readback refuses and names the dependency",
                "`test_g04_r1_authenticity.py` (10)"],
               ["R1.2 indicator truth/scope",
                "green came from one fact; yellow accepted a projection handed in by the caller; "
                "muting one critical silenced the buzzer",
                "green needs the complete fresh attributed in-scope set; yellow needs a verified "
                "durable receipt in an absolute `receipt <= now <= receipt + 2 s` window that "
                "re-evaluation cannot extend; unknowns fail closed; the buzzer sounds while any "
                "critical is unmuted",
                "`test_g04_indicators.py` (16)"],
               ["R1.3 authority/fencing",
                "no authority object meant no authority checks; recipients were not revalidated "
                "before dispatch; claims were not fenced; admission raced",
                "operational actions refuse without an authority; the synthetic fixture is "
                "labelled in the audit trail; registration *and* current authority are revalidated "
                "before dispatch (including leased and provider-unavailable intents); revocation "
                "terminates pending intents; claims carry claim identity and a deadline; duplicate "
                "admission is arbitrated by the UNIQUE key; transitions are version-fenced",
                "`test_g04_r1_authority.py` (10), "
                "`test_g04_r1_fencing_concurrency.py` (8)"],
               ["R1.4 A6 boundary",
                "`facts.g02_handoff_events` fell back to a raw `sqlite3.connect`; G04 declared an "
                "operation id the accepted producer actually emits",
                "no `sqlite3.connect` in any G04 module (checked by AST); a missing managed opener "
                "is `EVIDENCE_NOT_DURABLE`; delegated reads carry the owner's id (`g03-state-read`); "
                "G04's own opens are fenced to its own operations",
                "`test_g04_r1_a6_boundary.py` (5)"],
               ["R1.5 accounting",
                "the S01 ledger did not separate real producer evidence from synthetic controls",
                "section 4 classifies every claim; the dependencies R1 discovered are DEP-12..16",
                "this document"]])
        ,
        "",
        "## 2. Requirements as re-executed",
        "",
        f"**{s01_passed}/{len(s01_requirements)}** S01 requirements `executed-passed`; "
        f"**{r1_passed}/{len(r1_requirements)}** R1 requirements `executed-passed`.",
        "",
        "Renamed checks are shown with the checks that now carry them, so a rename cannot look like "
        "a requirement quietly disappearing.",
        "",
        table([["Requirement", "Status", "Checks", "Superseded S01 checks"]]
              + [[entry["id"], entry["status"], str(len(entry["checks"])),
                  str(len(entry.get("superseded_checks", [])))]
                 for entry in s01_requirements + r1_requirements]),
        "",
    ]
    for entry in s01_requirements + r1_requirements:
        if not entry.get("superseded_checks"):
            continue
        lines.append(f"* **{entry['id']}** — " + "; ".join(
            f"`{item['s01_check']}` replaced by " + ", ".join(f"`{name}`" for name in
                                                             item["replaced_by"])
            for item in entry["superseded_checks"]))
    lines += [
        "",
        "## 3. A6 campaign",
        "",
        table([["Fact", "Value"],
               ["verdict", str(ledger["a6_campaign"]["verdict_ok"])],
               ["opens declared / observed",
                f"{ledger['a6_campaign']['opens_declared']} / "
                f"{ledger['a6_campaign']['opens_observed']}"],
               ["attestations", str(ledger["a6_campaign"]["attestations"])],
               ["failures", str(ledger["a6_campaign"]["failures"])],
               ["undeclared observed", str(ledger["a6_campaign"]["undeclared_observed"])],
               ["reconciled class", json.dumps(ledger["a6_campaign"]["reconciled_class_observed"],
                                               sort_keys=True)],
               ["delegated class", json.dumps(ledger["a6_campaign"]["delegated_class_observed"],
                                              sort_keys=True)]]),
        "",
        "The pin moved from S01's 48 to **53** because resolution now re-reads G02's durable audit "
        "and the indicator re-reads G03's receipt; the campaign asserts the count, so a control-flow "
        "drift fails the verdict instead of quietly changing what was reconciled.",
        "",
        "## 4. Requirement accounting (R1.5)",
        "",
        "Real integrated producer evidence, synthetic mapping controls, and claims this cycle does "
        "**not** make — kept apart on purpose.",
        "",
        table([["Claim", "Class", "Basis", "What it does not show"]]
              + [[row["claim"], row["class"],
                  " ".join(f"`{item}`" for item in row["basis"]) or "—",
                  row["not_shown"]] for row in ACCOUNTING]),
        "",
        "## 5. Dependencies",
        "",
        table([["ID", "Owner", "State", "Summary"]]
              + [[dependency["id"], dependency["owner"], dependency["state"],
                  dependency["summary"]] for dependency in dependencies]),
        "",
        f"Unresolved (anything not `MONITORED`/`BOUNDED`): "
        f"{', '.join(f'`{name}`' for name in unresolved)}.",
        "",
        "## 6. What this cycle does not establish",
        "",
        "- G04 is **not** accepted: `G04_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW`.",
        "- G03's canonical A06 is still `OPEN_ENVIRONMENT_BLOCKED`; the model runtime is absent "
        "(`torch`, `ultralytics`) and G03's 14 failures in this harness fail identically at the "
        "entry commit, so R1 owns none of them.",
        "- No FCM, no real push, no physical enablement, no actuation, no new lane, no merge.",
        "- No accepted producer file was edited to satisfy a G04 requirement; where a producer "
        "cannot prove something, G04 refuses and the dependency is recorded (DEP-12, DEP-13).",
        "",
    ]
    md_path = os.path.join(arguments.out, "G04_R1_REQUIREMENT_LEDGER.md")
    with open(md_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))

    summary = {"ledger": json_path, "markdown": md_path,
               "s01_requirements_passed": s01_passed, "s01_requirements_total":
               len(s01_requirements),
               "r1_requirements_passed": r1_passed, "r1_requirements_total": len(r1_requirements),
               "unresolved_dependencies": unresolved}
    print(json.dumps(summary, indent=2))
    failures = (len(s01_requirements) - s01_passed) + (len(r1_requirements) - r1_passed)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
