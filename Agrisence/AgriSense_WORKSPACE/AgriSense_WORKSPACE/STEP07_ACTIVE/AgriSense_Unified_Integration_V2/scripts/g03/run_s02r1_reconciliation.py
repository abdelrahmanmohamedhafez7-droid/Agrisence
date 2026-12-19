#!/usr/bin/env python3
"""Execute the GC-G03 S02-R1 closeout evidence and write it beside CP01's and CP02's.

    python -B scripts/g03/run_s02r1_reconciliation.py

Three independent things happen here, and each is recorded as what it actually is:

1. **The canonical A06 selection is attempted.** Exactly the two canonical selectors are run.
   They are not replaced by local G03 tests and they are not weakened: the attempt is recorded
   verbatim, including the exit code and the reason the qualified runtime is not present. If the
   selection runs, its counts are the evidence. If it cannot run, the record says so and the
   canonical claim stays unclaimed -- no local green suite is promoted into native evidence.
2. **The changed controls are run** -- the two S02-R1 suites plus the CP02 suites they touch,
   and the two directly affected G02 controls. Everything else stays as CP02 published it.
3. **The G03 A6 campaign is executed** through one shared accepted ledger, and reconciled with
   ``qualify_campaign`` over the ledger's real observations, attestations and failures.

Every preserved CP01/CP02 evidence file is digested here and again at publication, so "additive"
is checkable rather than asserted.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from services.g03.a6_campaign import run_g03_campaign  # noqa: E402
from services.g03.qualification import host_fingerprint, run_suite  # noqa: E402
from services.g03.census import runtime_identity  # noqa: E402

DEFAULT_EVIDENCE = os.path.join(ROOT, "docs", "M3", "central_integration", "evidence", "g03")

#: The canonical selection Central named. Never substituted, never relaxed.
CANONICAL_SELECTION = {
    "f04_d40_a06_binding": "tests/test_f04_d40_a06_binding.py",
    "f03_cp03_entry_A06_runtime_identity":
        "tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one",
}

#: The changed controls -- and only what they directly affect.
CHANGED_SUITES = {
    "g03_s02r1_lifecycle": "tests/g03/test_g03_s02r1_lifecycle.py",
    "g03_s02r1_a6": "tests/g03/test_g03_s02r1_a6.py",
    "g03_s02r1_projection": "tests/g03/test_g03_s02_projection.py",
    "g03_s02r1_durability": "tests/g03/test_g03_s02_durability.py",
    "g02_s02r1_camera_handoff": "tests/g02/test_g02_s03_camera_handoff.py",
    "g02_s02r1_scheduler_store": "tests/g02/test_g02_store.py",
}

#: Published evidence this closeout must not touch. Digested before and after.
PRESERVED = (
    "A06_NATIVE_QUALIFICATION.json",
    "A06_NATIVE_QUALIFICATION_CP02.json",
    "P6_AUDIT_CP02.json",
    "SUBJECT_MANIFEST_CP02.json",
    "PUBLICATION_RECEIPT_CP02.json",
    "G03_S02_LEDGER.md",
    "G03_S02_CHECKPOINT.md",
    "G03_S01_A6_QUALIFICATION.json",
)


def _sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def preserved_digests(evidence_dir: str) -> dict:
    digests = {}
    for name in PRESERVED:
        path = os.path.join(evidence_dir, name)
        digests[name] = _sha256_file(path) if os.path.isfile(path) else None
    junit = os.path.join(evidence_dir, "junit_s02")
    if os.path.isdir(junit):
        digests["junit_s02"] = {name: _sha256_file(os.path.join(junit, name))
                                for name in sorted(os.listdir(junit))}
    return digests


def _junit_failures(path: str) -> list:
    """The failure text the canonical selection produced, verbatim and unattributed to us."""
    import xml.etree.ElementTree as ET

    reasons = []
    if not os.path.isfile(path):
        return reasons
    for case in ET.parse(path).getroot().iter("testcase"):
        for child in case:
            if child.tag in ("failure", "error"):
                text = (child.get("message") or "").strip().replace("\n", " ")
                reasons.append({"case": f"{case.get('classname')}::{case.get('name')}",
                                "message": text[:400]})
    return reasons


def canonical_attempt(evidence_dir: str) -> dict:
    """Attempt the canonical selection and record exactly what happened."""
    target = os.path.join(evidence_dir, "junit_s02r1")
    os.makedirs(target, exist_ok=True)
    attempt: dict = {
        "selection": dict(CANONICAL_SELECTION),
        "substituted": False,
        "weakened": False,
        "native_evidence_produced": False,
        "attempted_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    suites = {}
    for name, selector in CANONICAL_SELECTION.items():
        suites[name] = run_suite(ROOT, selector,
                                 os.path.join(target, f"canonical_{name}.xml"))
    attempt["suites"] = suites
    attempt["failure_reasons"] = {
        name: _junit_failures(os.path.join(target, f"canonical_{name}.xml"))
        for name in CANONICAL_SELECTION}
    attempt["totals"] = {
        "tests": sum(item.get("tests", 0) for item in suites.values()),
        "failures": sum(item.get("failures", 0) for item in suites.values()),
        "errors": sum(item.get("errors", 0) for item in suites.values()),
        "skipped": sum(item.get("skipped", 0) for item in suites.values()),
    }
    attempt["satisfies_required_10_passed"] = (
        attempt["totals"]["tests"] == 10 and attempt["totals"]["failures"] == 0
        and attempt["totals"]["errors"] == 0 and attempt["totals"]["skipped"] == 0)
    # the blocker, re-measured at closeout rather than carried forward as a claim
    attempt["blocker"] = {
        "qualified_runtime_present": os.path.isdir("/home/user/p1s17-runtime"),
        "qualified_broker_present": os.path.isdir("/home/user/p1s17-broker"),
        "expected_executable":
            "/home/user/p1s17-runtime/python312/bin/python3.12",
        "recovery_procedure_authorized": False,
    }
    return attempt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", default=DEFAULT_EVIDENCE)
    arguments = parser.parse_args()
    evidence_dir = os.path.abspath(arguments.evidence)
    os.makedirs(evidence_dir, exist_ok=True)
    junit_dir = os.path.join(evidence_dir, "junit_s02r1")
    os.makedirs(junit_dir, exist_ok=True)

    before = preserved_digests(evidence_dir)
    record: dict = {
        "protocol": "GC-G03-S02-R1",
        "subject": "G03 CAMERA LIFECYCLE -- FINAL LIFECYCLE CLOSURE + A6 RECONCILIATION",
        "host": host_fingerprint(ROOT),
        "runtime_identity": runtime_identity(repo_root=ROOT),
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "model_qualification_claimed": False,
        "physical_capture_claimed": False,
        "physical_enablement": False,
        "status": {"G01_ACCEPTED": True, "G02_ACCEPTED": "TRUE_BOUNDED",
                   "G03_ACCEPTED": "FALSE_PENDING_CENTRAL_REVIEW", "G04_STARTED": False},
    }

    record["canonical_a06"] = canonical_attempt(evidence_dir)
    record["canonical_a06"]["claim"] = (
        "CANONICAL_A06_UNCLAIMED_QUALIFIED_RUNTIME_ABSENT"
        if not record["canonical_a06"]["satisfies_required_10_passed"]
        else "CANONICAL_A06_RECORDED")

    record["changed_suites"] = {
        name: run_suite(ROOT, selector, os.path.join(junit_dir, f"{name}.xml"))
        for name, selector in CHANGED_SUITES.items()}

    from tests.g03 import _support as support
    with tempfile.TemporaryDirectory(prefix="g03-s02r1-a6-") as scratch:
        world = support.provision(__import__("pathlib").Path(scratch))
        campaign = run_g03_campaign(allocation=world["root"],
                                    g03_root=os.path.join(scratch, "g03"),
                                    binding=world["binding"],
                                    raw_bytes=support.jpeg_bytes())
    record["a6_campaign"] = campaign
    record["a6_reconciled"] = bool(campaign["verdict_ok"]
                                   and not campaign["undeclared_observed"]
                                   and not campaign["byte_store_counted_as_sqlite_open"])

    findings = []
    for name, item in record["changed_suites"].items():
        if not item.get("passed"):
            findings.append(f"CHANGED_SUITE_NOT_GREEN:{name}")
    if not record["a6_reconciled"]:
        findings.append("A6_RECONCILIATION_NOT_CONSISTENT")
    record["preserved_before"] = before
    record["preserved_after"] = preserved_digests(evidence_dir)
    record["preserved_unchanged"] = record["preserved_before"] == record["preserved_after"]
    if not record["preserved_unchanged"]:
        findings.append("PRESERVED_EVIDENCE_CHANGED_DURING_THIS_RUN")

    record["totals"] = {
        "changed_tests": sum(item.get("tests", 0) for item in record["changed_suites"].values()),
        "changed_failures": sum(item.get("failures", 0)
                                for item in record["changed_suites"].values()),
        "changed_errors": sum(item.get("errors", 0)
                              for item in record["changed_suites"].values()),
        "canonical_tests": record["canonical_a06"]["totals"]["tests"],
        "canonical_failures": record["canonical_a06"]["totals"]["failures"],
    }
    record["findings"] = findings
    record["verdict"] = ("G03_S02R1_RECONCILED_CANONICAL_A06_BLOCKED" if not findings
                         else "G03_S02R1_FINDINGS")
    record["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    target = os.path.join(evidence_dir, "A6_G03_RECONCILIATION_S02R1.json")
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps({"verdict": record["verdict"], "findings": findings,
                      "changed_tests": record["totals"]["changed_tests"],
                      "a6_reconciled": record["a6_reconciled"],
                      "campaign_opens": campaign["campaign_opens_observed"],
                      "canonical": record["canonical_a06"]["claim"],
                      "record": os.path.relpath(target, ROOT),
                      "record_sha256": _sha256_file(target)}, indent=2, sort_keys=True))
    return 0 if record["verdict"] == "G03_S02R1_RECONCILED_CANONICAL_A06_BLOCKED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
