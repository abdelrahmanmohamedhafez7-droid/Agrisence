"""Current-closeout artifact inventory at the checkpoint's own immutable boundary.

The historical 39-artifact inventory at boundary 3c78ac70 stays exactly as it is; it is a valid
historical verification subject and re-running it to inflate a count would prove nothing new. This
module covers the *current* closeout instead, at the boundary this checkpoint itself published.

Required coverage is declared here, before any inventory is generated, and is deliberately not
derived from the inventory it validates. Deriving required coverage from the supplied inventory is
circular: an inventory that omits an artifact would define that artifact as unnecessary, so every
omission would pass.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

from a7h import r4_manifest

#: Mandatory coverage, specified independently of any inventory. Each entry names why it must be here.
REQUIRED_COVERAGE: tuple[tuple[str, str], ...] = (
    # -- final A01 evidence: the complete emitting calls, actually exercised -------------------
    ("development/r3_deliverable_gated_source_closure/g01_minimal_execution_closeout/"
     "A01_COMPLETE_EMITTER_EVIDENCE.json", "json"),
    # -- final B01 evidence: the full normal verifier, unmodified manifest --------------------
    ("development/r3_deliverable_gated_source_closure/g01_minimal_execution_closeout/"
     "B01_FULL_VERIFIER_EVIDENCE.json", "json"),
    # -- final C01 evidence: independent assignment, genuine record, mutation verdicts --------
    ("development/r3_deliverable_gated_source_closure/g01_minimal_execution_closeout/"
     "C01_INDEPENDENT_ASSIGNMENT.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_minimal_execution_closeout/"
     "C01_GENUINE_EMITTED_RECORD.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_minimal_execution_closeout/"
     "C01_MUTATION_VERDICTS.json", "json"),
    # -- retained Gate D accepted proof -------------------------------------------------------
    ("development/r3_deliverable_gated_source_closure/g01_minimal_execution_closeout/"
     "GATE_D_RETAINED_PROOF.json", "json"),
    # -- applicable conservation evidence -----------------------------------------------------
    ("development/r3_deliverable_gated_source_closure/g01_minimal_execution_closeout/"
     "CONSERVATION_EVIDENCE.json", "json"),
    # -- the actual final consumed control manifest -------------------------------------------
    ("development/r3_authoritative_runner_engineering/requirements_and_control_manifest/"
     "control_manifest.json", "json"),
    # -- the actual corrected verification utility --------------------------------------------
    ("harness/a7h/r4_manifest.py", "python"),
    # NOTE: closeout_inventory.py itself is deliberately not listed. It did not exist at the declared
    # boundary -- it was written to measure that boundary -- so a boundary inventory cannot cover it.
    # Listing it would require taking the inventory somewhere other than the boundary it names. The
    # verification utility that *is* covered (r4_manifest.py) existed at the boundary.
    # -- the corrected surfaces this closeout changed or proved -------------------------------
    ("harness/tests/test_04_tls.py", "python"),
    ("harness/a7h/a01_complete_emitter.py", "python"),
    ("harness/a7h/gate_b_expiry_acceptance.py", "python"),
    ("harness/a7h/gate_c_record_acceptance.py", "python"),
    # -- the original m06 committed-verification artifact -------------------------------------
    ("development/r3_authoritative_runner_engineering/bounded_readiness/"
     "a7cp01-run.m06.committed_verification.json", "json"),
)

#: The identities this inventory's boundary is defined against. Asserted, not inferred.
EXPECTED_CANDIDATE_HEAD = "4372202cd78d24f38e9035a04e440d2222c30b17"
EXPECTED_EVIDENCE_BOUNDARY_HEAD = "8828b2fea89e4e7f5d894b2bcccf5c1e1f222d63"


def _git(a7_root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=a7_root, capture_output=True, check=True,
                          text=True).stdout.strip()


def finalize(a7_root: Path, boundary_head: str, boundary_tree: str) -> dict:
    """Expected paths, sizes and digests, measured at the declared boundary."""
    confirmed = r4_manifest.boundary_commit(a7_root, {"head": boundary_head, "tree": boundary_tree})
    rows = {}
    for rel, fmt in REQUIRED_COVERAGE:
        blob = r4_manifest.committed_bytes(a7_root, rel, confirmed)
        rows[rel] = {"format": fmt, "bytes": len(blob),
                     "sha256": hashlib.sha256(blob).hexdigest(),
                     "repository_relative_path": r4_manifest._repo_path(a7_root, rel)}
    return {
        "schema": "a7-closeout-artifact-inventory/1",
        "boundary": {"head": boundary_head, "tree": boundary_tree,
                     "note": "the immutable evidence commit and measured tree this inventory was "
                             "taken at"},
        "candidate_head": EXPECTED_CANDIDATE_HEAD,
        "identities_distinct": boundary_head != EXPECTED_CANDIDATE_HEAD,
        "artifacts": rows,
        "count_domains": {
            "unique_artifacts": len(rows),
            "verification_operations": 3 * len(rows),
            "operations_per_artifact": ["presence", "expected_size", "expected_sha256"],
        },
        "required_coverage_source": "declared independently, before this inventory was generated",
        "self_reference": ("this inventory and the verdict that judges it are intentionally absent "
                           "from their own preimage; no self-reference is required"),
    }


def verify(a7_root: Path, inventory: dict) -> dict:
    """Compare freshly fetched boundary objects against the already finalized expectations."""
    root = Path(a7_root)
    boundary_head = r4_manifest.boundary_commit(root, inventory.get("boundary") or {})
    expected = inventory["artifacts"]
    results, failures = {}, []
    ops = 0
    for rel, want in expected.items():
        ops += 1
        entry = {"expected_bytes": want["bytes"], "expected_sha256": want["sha256"],
                 "repository_relative_path": want.get("repository_relative_path")}
        try:
            blob = r4_manifest.committed_bytes(root, rel, boundary_head)
        except subprocess.CalledProcessError:
            entry.update({"present": False, "size_matches": False, "digest_matches": False})
            failures.append(f"{rel}: MISSING_REQUIRED_COMMITTED_ARTIFACT at the boundary")
            results[rel] = entry
            continue
        entry["present"] = True
        entry["actual_bytes"] = len(blob)
        entry["size_matches"] = len(blob) == want["bytes"]
        if not entry["size_matches"]:
            failures.append(f"{rel}: ALTERED_COMMITTED_ARTIFACT size {len(blob)} != {want['bytes']}")
        actual = hashlib.sha256(blob).hexdigest()
        entry["actual_sha256"] = actual
        entry["digest_matches"] = actual == want["sha256"]
        if not entry["digest_matches"]:
            failures.append(f"{rel}: ALTERED_COMMITTED_ARTIFACT digest {actual} != {want['sha256']}")
        results[rel] = entry

    missing_required = [rel for rel, _ in REQUIRED_COVERAGE if rel not in expected]
    for rel in missing_required:
        failures.append(f"{rel}: MISSING_REQUIRED_INVENTORY_ENTRY (coverage is independent of the "
                        f"supplied inventory)")

    return {
        "schema": "a7-closeout-inventory-verification/1",
        "boundary": inventory["boundary"],
        "candidate_head": inventory.get("candidate_head"),
        "compared_against": "finalized expectations, not regenerated from these objects",
        "count_domains": {"unique_artifacts": len(expected), "verification_operations": ops},
        "artifacts": results,
        "missing_required_coverage": missing_required,
        "failures": failures,
        "ok": not failures,
    }
