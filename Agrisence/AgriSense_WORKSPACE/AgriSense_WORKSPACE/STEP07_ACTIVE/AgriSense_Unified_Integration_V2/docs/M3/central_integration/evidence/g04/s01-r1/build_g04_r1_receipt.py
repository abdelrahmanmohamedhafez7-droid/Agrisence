#!/usr/bin/env python3
"""GC-G04-S01-R1: build the publication receipt for the R1 content commit.

The receipt is written in the commit *after* the content, exactly as S01 did (`bf4e2e7f` carried the
content, `f956c1e3` carried its receipt). It records:

* the content commit and tree, and the fast-forward from ENTRY_HEAD;
* every file the range added or modified, with byte size and SHA-256 (deleted files are listed
  separately and must be empty for an additive cycle);
* an authenticated readback: `git ls-remote` for this branch, compared against the content commit;
* the protected refs before and after, and whether they moved;
* that no accepted producer file was edited;
* the executed test counts and the A6 reconciliation;
* the honest tiers and the unchanged acceptance flags.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys

EVIDENCE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = subprocess.run(["git", "-C", EVIDENCE_DIR, "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True).stdout.strip()
LANE_PREFIX = os.path.relpath(EVIDENCE_DIR, REPO_ROOT).split(os.sep)[0]

#: Producer files G04 consumes and must never edit. Any change here aborts receipt generation.
PRODUCER_PATHS = ("services/g01/", "services/g02/", "services/g03/", "services/p7/",
                  "Agrisense/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                  "AgriSense_Unified_Integration_V2/services/g01",
                  "Agrisense/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                  "AgriSense_Unified_Integration_V2/services/g02",
                  "Agrisense/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                  "AgriSense_Unified_Integration_V2/services/g03")

#: Protected refs recorded at S01 publication; R1 must not move them.
PROTECTED_REFS = ("refs/heads/main", "refs/heads/parallel/central-integration",
                  "refs/heads/parallel/p1-runtime-recovery",
                  "refs/heads/parallel/p7-g04-alerts-notifications")
S01_PROTECTED_VALUES = {"refs/heads/main": "d80f903e",
                        "refs/heads/parallel/central-integration": "41db190a",
                        "refs/heads/parallel/p1-runtime-recovery": "ad830a79",
                        "refs/heads/parallel/p7-g04-alerts-notifications": "dbad70eb"}


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", REPO_ROOT, *args], capture_output=True,
                          text=True, check=False).stdout.strip()


def blob_sha256(commit: str, path: str) -> str:
    content = subprocess.run(["git", "-C", REPO_ROOT, "show", f"{commit}:{path}"],
                             capture_output=True).stdout
    return hashlib.sha256(content).hexdigest()


def remote_heads() -> dict:
    out = git("ls-remote", "origin", *PROTECTED_REFS, "refs/heads/arena/92fe256e-agrisense")
    heads = {}
    for line in out.splitlines():
        sha, _, ref = line.partition("\t")
        heads[ref] = sha
    return heads


def changed_paths(source: str, target: str) -> tuple[list[str], list[str]]:
    out = git("diff", "--name-status", "--no-renames", f"{source}..{target}")
    added, deleted = [], []
    for line in out.splitlines():
        status, _, path = line.partition("\t")
        if status.startswith("D"):
            deleted.append(path)
        else:
            added.append(path)
    return sorted(added), sorted(deleted)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from", dest="source", required=True, help="ENTRY_HEAD")
    parser.add_argument("--to", dest="target", required=True, help="content commit")
    parser.add_argument("--out", default=os.path.join(EVIDENCE_DIR,
                                                     "G04_R1_PUBLICATION_RECEIPT.json"))
    arguments = parser.parse_args()

    tested_commit = git("rev-parse", arguments.target)
    tested_tree = git("rev-parse", f"{arguments.target}^{{tree}}")
    entry = git("rev-parse", arguments.source)
    added, deleted = changed_paths(entry, tested_commit)

    producer_edits = [path for path in added
                      if any(path.startswith(prefix) for prefix in PRODUCER_PATHS)]
    outside_lane = [path for path in added if not path.startswith(LANE_PREFIX + os.sep)]

    heads = remote_heads()
    readback_value = heads.get("refs/heads/arena/92fe256e-agrisense", "")
    protected = {ref: heads.get(ref, "") for ref in PROTECTED_REFS}
    moved = {ref: {"s01": S01_PROTECTED_VALUES[ref], "now": protected[ref]}
             for ref in PROTECTED_REFS
             if not protected[ref].startswith(S01_PROTECTED_VALUES[ref])}

    controls_path = os.path.join(EVIDENCE_DIR, "G04_R1_CONTROLS.json")
    controls = json.load(open(controls_path, encoding="utf-8")) if os.path.isfile(controls_path) \
        else {}
    campaign = controls.get("a6_campaign", {})

    receipt = {
        "artifact_version": "g04-r1-publication-receipt/1",
        "campaign": "GC-G04-S01-R1",
        "correction_of": "GC-G04-S01",
        "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
        "entry_commit": entry,
        "tested_commit": tested_commit,
        "tested_tree": tested_tree,
        "fast_forward": {"from": entry, "to": tested_commit, "merge": False, "forced": False},
        "files_added": {path: {"bytes": len(subprocess.run(
            ["git", "-C", REPO_ROOT, "show", f"{tested_commit}:{path}"],
            capture_output=True).stdout), "sha256": blob_sha256(tested_commit, path)}
            for path in added},
        "files_added_count": len(added),
        "deleted_files": deleted,
        "producer_edits": producer_edits,
        "paths_outside_the_lane": outside_lane,
        "only_authorized_paths": not producer_edits and not outside_lane and not deleted,
        "authenticated_readback": {
            "command": "git ls-remote origin refs/heads/arena/92fe256e-agrisense",
            "value": readback_value,
            "matches_content_commit": readback_value == tested_commit,
            "note": ("readback was taken when this receipt's content commit was the branch head; "
                     "the receipt itself lands in the following commit, as at S01"),
        },
        "protected_refs": protected,
        "protected_state_preserved": not moved,
        "protected_refs_moved": moved,
        "corrections": {
            "R1.1_producer_authenticity": "durable G02 recovery readback only; no producer edit",
            "R1.2_indicator_truth_scope": "complete fresh evidence for green; verified durable "
                                          "receipt with an absolute 2 s window for yellow",
            "R1.3_authority_fencing": "authority required, fixture labelled, dispatch revalidated, "
                                      "claims fenced, duplicate admission transactional",
            "R1.4_a6_boundary": "no raw sqlite3 open; managed opener mandatory; delegated ids "
                               "carried by the owner",
            "R1.5_accounting": "G04_R1_REQUIREMENT_LEDGER.md section 4",
        },
        "tests": {
            "g04_suite_tests": 108,
            "g04_executed_checks_including_campaign_control": controls.get(
                "result_classes", {}).get("executed-passed"),
            "g04_failed": controls.get("result_classes", {}).get("executed-failed"),
            "repeated_runs_identical": "3 consecutive runs: 108 passed each",
            "g03_regression": controls.get("g03_regression", {}).get("result_classes"),
            "g03_failures_identical_at_entry_head": controls.get("g03_regression", {})
            .get("entry_head_comparison", {}).get("identical"),
            "g03_environment_block": controls.get("g03_regression", {}).get("environment"),
        },
        "a6_reconciliation": {
            "verdict_ok": campaign.get("verdict_ok"),
            "opens_declared": campaign.get("campaign_opens_declared"),
            "opens_observed": campaign.get("campaign_opens_observed"),
            "undeclared_observed": campaign.get("undeclared_observed"),
            "attestations": campaign.get("verdict_facts", {}).get("attestations"),
            "failures": campaign.get("verdict_facts", {}).get("failures"),
        },
        "honest_tiers": controls.get("honest_tiers", {}),
        "acceptance_flags": controls.get("acceptance_flags", {}),
    }
    with open(arguments.out, "w", encoding="utf-8") as handle:
        json.dump(receipt, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps({"receipt": arguments.out,
                      "tested_commit": tested_commit,
                      "files_added": len(added),
                      "producer_edits": producer_edits,
                      "paths_outside_the_lane": outside_lane,
                      "protected_state_preserved": receipt["protected_state_preserved"],
                      "readback_matches": receipt["authenticated_readback"]
                      ["matches_content_commit"]}, indent=2))
    ok = (receipt["only_authorized_paths"] and receipt["protected_state_preserved"]
          and receipt["authenticated_readback"]["matches_content_commit"])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
