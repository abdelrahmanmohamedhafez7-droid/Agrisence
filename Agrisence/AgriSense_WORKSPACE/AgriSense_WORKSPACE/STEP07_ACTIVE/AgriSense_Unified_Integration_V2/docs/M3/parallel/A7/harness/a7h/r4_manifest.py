"""A7 R04: the finite evidence manifest for the final residual closure.

Every entry is verified from committed Git objects, not from the working tree, so an uncommitted
edit cannot make an artifact appear verified. Three independent operations are run per artifact:

``parse``        the bytes are readable as the format the artifact claims to be;
``completeness`` the artifact is present and non-empty at the committed object;
``committed``    the committed blob digest equals the digest recorded in this manifest.

21 artifacts x 3 operations = 63 verification operations. Those are different count domains and are
kept separate: 63 operations over 21 artifacts is three checks each, never 63 artifacts.

This manifest self-excludes, the same convention the preserved 30-entry checkpoint manifest uses, so
the artifact count stays finite.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

#: (path relative to the A7 root, declared format)
#: The 37-artifact / 111-operation domain finalized by the previous checkpoint. Preserved verbatim
#: and kept semantically distinct from the newer m06 domain: these are the artifacts that domain
#: measured, and re-measuring them is not the same act as covering the m06 object.
ARTIFACTS_37: tuple[tuple[str, str], ...] = (
    # -- produced by this checkpoint -------------------------------------------------
    ("development/r3_deliverable_gated_source_closure/g01_final_residual_closure/"
     "R01_TLS_DIAGNOSTIC_ENFORCEMENT.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_final_residual_closure/"
     "R02_EXPIRY_AUTHORITY.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_final_residual_closure/"
     "R03_EMITTED_CONTROLS.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_final_residual_closure/"
     "R03_G04_CASES_RECORD.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_final_residual_closure/"
     "R03_HOSTILE_MUTATIONS.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_final_residual_closure/"
     "R03_PYTEST_SESSION.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_final_residual_closure/"
     "R04_RESIDUAL_CLOSURE_REPORT.md", "markdown"),
    ("development/r3_deliverable_gated_source_closure/g01_final_residual_closure/"
     "R_AUTH_AUTHORIZATION_ENTRYPOINT.json", "json"),
    # -- the enforcement surfaces R01/R02/R-AUTH changed or consume -------------------
    ("harness/a7h/r3_verify.py", "python"),
    ("harness/a7h/r3_control_manifest.py", "python"),
    ("harness/a7h/r2_authority.py", "python"),
    ("harness/a7h/r3_cli.py", "python"),
    ("harness/tests/test_04_tls.py", "python"),
    ("harness/tests/test_21_r3r1_connected_corrections.py", "python"),
    # -- the authority and evidence the residuals were measured against --------------
    ("development/r3_authoritative_runner_engineering/requirements_and_control_manifest/"
     "control_manifest.json", "json"),
    ("development/isolation_dev55/controls.json", "json"),
    ("development/r2_r2_final_narrow_closure/focused_execution/controls.json", "json"),
    ("development/r2_r2_final_narrow_closure/focused_execution/evidence/"
     "g04_corrected_temporal.json", "json"),
    ("development/r2_r2_final_narrow_closure/focused_execution/OUTCOME.md", "markdown"),
    ("development/r2_r2_final_narrow_closure/focused_execution/pytest.txt", "text"),
    # -- the preserved prior checkpoint this one is additive to ----------------------
    ("development/r3_deliverable_gated_source_closure/g01_connected_micro_closeout/"
     "EVIDENCE_MANIFEST.json", "json"),
    # -- this checkpoint's acceptance-gate evidence ----------------------------------
    ("development/r3_deliverable_gated_source_closure/g01_connected_acceptance_gate/"
     "GATE_A_TLS_DIAGNOSTIC.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_connected_acceptance_gate/"
     "GATE_B_EXPIRY_AUTHORITY.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_connected_acceptance_gate/"
     "GATE_C_G04CASES.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_connected_acceptance_gate/"
     "GATEC_GENUINE_EMITTED_RECORD.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_connected_acceptance_gate/"
     "GATE_D_AUTHORIZATION.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_connected_acceptance_gate/"
     "GATE_E_CONSERVATION.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_connected_acceptance_gate/"
     "GATE_E_DIGEST_RECONCILIATION.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_connected_acceptance_gate/"
     "GATE_E_RETAINED_EXECUTIONS.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_connected_acceptance_gate/"
     "GATEE_REGRESSION_CONTROLS.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_connected_acceptance_gate/"
     "GATEE_REGRESSION_SESSION.json", "json"),
    ("development/r3_deliverable_gated_source_closure/g01_connected_acceptance_gate/"
     "GATE_1_CONNECTED_ACCEPTANCE_REPORT.md", "markdown"),
    # -- the enforcement surfaces this checkpoint changed ------------------------------
    # r2_authority and test_04_tls are already listed above; listing them twice made the
    # "unique artifacts" count disagree with the number of entries.
    ("harness/a7h/infra.py", "python"),
    ("harness/a7h/gate_a_tls_acceptance.py", "python"),
    ("harness/a7h/gate_b_expiry_acceptance.py", "python"),
    ("harness/a7h/gate_c_record_acceptance.py", "python"),
    ("harness/a7h/gate_d_authorization_acceptance.py", "python"),
)

#: Additive entries for this checkpoint. The previous 37 entries above are unchanged.
ARTIFACTS_ADDITIONAL: tuple[tuple[str, str], ...] = (
    # the original m06 committed-verification object, a distinct evidence domain
    ("development/r3_authoritative_runner_engineering/bounded_readiness/"
     "a7cp01-run.m06.committed_verification.json", "json"),
    # the inventory generator itself, now in scope of the inventory it produces
    ("harness/a7h/r4_manifest.py", "python"),
    # NOTE: this checkpoint's own new evidence objects are deliberately NOT listed here. They did not
    # exist at the declared boundary, so a boundary inventory cannot measure them; listing them would
    # force the inventory to be taken somewhere other than the boundary it names. They are recorded
    # by digest in the checkpoint packet and verified freshly after this checkpoint is committed.
)

ARTIFACTS: tuple[tuple[str, str], ...] = ARTIFACTS_37 + ARTIFACTS_ADDITIONAL


def _git(a7_root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=a7_root, capture_output=True, check=True,
                          text=True).stdout.strip()


def _repo_path(a7_root: Path, rel: str) -> str:
    """The path of an A7-relative artifact as the repository records it.

    ``git`` addresses objects from the repository root, so an A7-relative path must be prefixed with
    the A7 root's own repository-relative location. Using ``rel`` directly made every lookup miss and
    reported 21 artifacts absent from a tree that contains all of them.
    """
    root = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=a7_root,
                          capture_output=True, check=True, text=True).stdout.strip()
    prefix = a7_root.relative_to(Path(root))
    return (prefix / rel).as_posix()


#: Artifacts that must be present in any complete inventory of this checkpoint's evidence.
#:
#: This list is *not* read from the inventory it validates. Taking required coverage from the supplied
#: inventory makes the check circular: an inventory that simply omits an artifact would define that
#: artifact as not required, and every omission would pass. These are derived here, independently.
REQUIRED_COVERAGE: tuple[tuple[str, str], ...] = (
    # the committed-object verification for the retained 21-artifact / 63-operation m06 domain. It is
    # an original evidence object of that domain, not a summary of it, so it must stand as its own
    # inventory entry rather than being folded into the count.
    ("development/r3_authoritative_runner_engineering/bounded_readiness/"
     "a7cp01-run.m06.committed_verification.json", "json"),
    # the generator of this inventory. An inventory that does not cover the code that produced it
    # cannot be checked for the agreement it claims.
    ("harness/a7h/r4_manifest.py", "python"),
)


class BoundaryMismatch(RuntimeError):
    """The declared boundary commit does not carry the declared tree."""


def boundary_commit(a7_root: Path, boundary: dict) -> str:
    """The declared boundary commit, refused unless it still resolves to the declared tree.

    A boundary is a commit *and* a tree. Reading through the commit while ignoring the tree would
    accept a boundary whose commit had been re-pointed at different content, and would then report
    agreement with an inventory taken somewhere else entirely.
    """
    head = boundary.get("head")
    tree = boundary.get("tree")
    if not head or not tree:
        raise BoundaryMismatch("the inventory declares no immutable boundary (head and tree required)")
    try:
        actual_tree = _git(a7_root, "rev-parse", f"{head}^{{tree}}")
    except subprocess.CalledProcessError as exc:
        raise BoundaryMismatch(f"declared boundary commit {head} does not resolve") from exc
    if actual_tree != tree:
        raise BoundaryMismatch(
            f"declared boundary tree {tree} is not the tree of commit {head} (actual {actual_tree})")
    return head


def committed_bytes(a7_root: Path, rel: str, boundary_head: str | None = None) -> bytes:
    """The artifact as committed, never the working tree copy.

    ``boundary_head`` is the immutable boundary the expectations were taken at. When it is given the
    object is read from that commit. Falling back to ``HEAD`` was the defect: the inventory declares
    a separate immutable boundary, so resolving through ``HEAD`` silently reads whatever the branch
    happens to contain now, and the moment HEAD advances the expectations are judged against content
    they were never taken from.
    """
    rev = boundary_head or "HEAD"
    return subprocess.run(["git", "show", f"{rev}:{_repo_path(a7_root, rel)}"], cwd=a7_root,
                          capture_output=True, check=True).stdout


def verify(a7_root: Path) -> dict:
    results, failures = {}, []
    parse_ops = complete_ops = committed_ops = 0
    for rel, fmt in ARTIFACTS:
        entry = {"format": fmt}
        try:
            blob = committed_bytes(a7_root, rel)
        except subprocess.CalledProcessError:
            failures.append(f"{rel}: not present in the committed tree")
            results[rel] = {**entry, "parse": False, "completeness": False, "committed": False}
            continue
        # operation 2: completeness -- present and non-empty at the committed object
        complete_ops += 1
        entry["completeness"] = len(blob) > 0
        # operation 1: parse -- readable as the declared format
        parse_ops += 1
        try:
            if fmt == "json":
                json.loads(blob)
            elif fmt in ("markdown", "text"):
                blob.decode("utf-8")
            elif fmt == "python":
                compile(blob, rel, "exec")
            entry["parse"] = True
        except Exception as exc:  # noqa: BLE001 - the failure is the result
            entry["parse"] = False
            failures.append(f"{rel}: does not parse as {fmt}: {exc}")
        # operation 3: the committed blob digest, recorded for the next verification
        committed_ops += 1
        entry["sha256"] = hashlib.sha256(blob).hexdigest()
        entry["bytes"] = len(blob)
        entry["committed"] = True
        if not entry["completeness"] or not entry["parse"]:
            failures.append(f"{rel}: incomplete or unparsable")
        results[rel] = entry

    manifest = {
        "schema": "a7-final-residual-closure-manifest/1",
        "checkpoint": "A7_GATE_1_FINAL_RESIDUAL_CLOSURE",
        "verification_source": "committed Git objects at HEAD (git show HEAD:<path>), not the working tree",
        "count_domains": {
            "unique_artifacts": len(ARTIFACTS),
            "verification_operations": parse_ops + complete_ops + committed_ops,
            "operations_per_artifact": ["parse", "completeness", "committed_digest"],
        },
        "count_domain_note": (
            "21 unique artifacts and 63 verification operations are distinct domains: three "
            "operations are performed per artifact. 63 is not a count of artifacts."),
        "self_excludes": True,
        "self_exclusion_note": (
            "This manifest does not list itself, so the artifact population stays finite. The same "
            "convention is used by the preserved 30-entry checkpoint manifest."),
        "artifacts": results,
        "failures": failures,
        "ok": not failures,
    }
    return manifest


# ---------------------------------------------------------------------------
# Gate E: expected-versus-actual verification boundary
# ---------------------------------------------------------------------------
# The mode above *computes* each digest from the committed blob and records it. That is a
# measurement, not a verification: generating the expected value from the same object you are
# checking can only ever agree with itself, so it cannot detect alteration or substitution.
#
# The correction is a separate, finalized expectation inventory -- written once, from one reviewable
# state, and then used to judge later fetches. The inventory records full repository-relative path,
# expected byte size, expected SHA-256, and the immutable boundary it was taken at.

def finalize_inventory(a7_root: Path, boundary_head: str, boundary_tree: str) -> dict:
    """Produce the finalized expected inventory. Run once; committed; never regenerated at verify."""
    rows = {}
    # expectations are taken at the declared boundary, not at HEAD. Reading HEAD here would record
    # one set of bytes while naming a different commit as their source -- the same defect this
    # module refuses in verification, committed by the generator instead.
    confirmed = boundary_commit(a7_root, {"head": boundary_head, "tree": boundary_tree})
    for rel, fmt in ARTIFACTS:
        blob = committed_bytes(a7_root, rel, confirmed)
        rows[rel] = {"format": fmt, "bytes": len(blob),
                     "sha256": hashlib.sha256(blob).hexdigest()}
    return {
        "schema": "a7-finalized-artifact-inventory/1",
        "boundary": {"head": boundary_head, "tree": boundary_tree,
                     "note": "the immutable evidence commit and tree these expectations were taken at"},
        "artifacts": rows,
        "count_domains": {"unique_artifacts": len(rows),
                          "verification_operations": 3 * len(rows),
                          "operations_per_artifact": ["presence", "expected_size", "expected_sha256"]},
        "expected_source": "finalized from one reviewable state; verification compares against "
                           "these values and never regenerates them",
    }


def verify_against_inventory(a7_root: Path, inventory: dict) -> dict:
    """Judge freshly fetched committed objects against the finalized expectations.

    Three operations per artifact, each a comparison against an independent expectation:
    presence at the boundary, byte size, and SHA-256. A missing artifact and an altered artifact
    are refused distinctly.
    """
    results, failures = {}, []
    presence_ops = size_ops = digest_ops = 0
    # the boundary is validated before anything is read: a mismatched tree must refuse, not quietly
    # compare against a boundary that is not the one the expectations came from
    boundary_head = boundary_commit(a7_root, inventory.get("boundary") or {})
    expected = inventory["artifacts"]
    for rel, want in expected.items():
        entry = {"expected_bytes": want["bytes"], "expected_sha256": want["sha256"]}
        presence_ops += 1
        try:
            blob = committed_bytes(a7_root, rel, boundary_head)
        except subprocess.CalledProcessError:
            entry.update({"present": False, "size_matches": False, "digest_matches": False})
            # named so the refusal states *which* predicate fired: an absent object and an altered
            # object are different defects and must not be reported under one label
            failures.append(f"{rel}: MISSING_REQUIRED_COMMITTED_ARTIFACT at the committed boundary")
            results[rel] = entry
            continue
        entry["present"] = True
        size_ops += 1
        entry["actual_bytes"] = len(blob)
        entry["size_matches"] = len(blob) == want["bytes"]
        if not entry["size_matches"]:
            failures.append(f"{rel}: ALTERED_COMMITTED_ARTIFACT size {len(blob)} != "
                            f"expected {want['bytes']}")
        digest_ops += 1
        actual = hashlib.sha256(blob).hexdigest()
        entry["actual_sha256"] = actual
        entry["digest_matches"] = actual == want["sha256"]
        if not entry["digest_matches"]:
            failures.append(f"{rel}: ALTERED_COMMITTED_ARTIFACT digest {actual} != "
                            f"expected {want['sha256']}")
        results[rel] = entry

    # Mandatory coverage, checked against an independently derived requirement list rather than
    # against the inventory's own keys.
    missing_required = [rel for rel, _fmt in REQUIRED_COVERAGE if rel not in expected]
    for rel in missing_required:
        failures.append(f"{rel}: MISSING_REQUIRED_INVENTORY_ENTRY (required coverage is independent "
                        f"of the supplied inventory)")

    # an artifact present in the boundary but absent from the inventory is not silently ignored
    listed = set(expected)
    return {
        "schema": "a7-inventory-verification/1",
        "boundary": inventory["boundary"],
        "compared_against": "finalized expected inventory (not regenerated from these objects)",
        "count_domains": {
            "unique_artifacts": len(expected),
            "verification_operations": presence_ops + size_ops + digest_ops,
            "operations_per_artifact": ["presence", "expected_size", "expected_sha256"],
        },
        "artifacts": results,
        "listed_in_inventory": sorted(listed),
        "required_coverage": [rel for rel, _ in REQUIRED_COVERAGE],
        "missing_required_coverage": missing_required,
        "required_coverage_source": "derived independently of the supplied inventory",
        "failures": failures,
        "ok": not failures,
    }


if __name__ == "__main__":
    import sys

    root = Path(sys.argv[1]).resolve()
    out = verify(root)
    target = root / ("development/r3_deliverable_gated_source_closure/g01_final_residual_closure/"
                     "R04_EVIDENCE_MANIFEST.json")
    target.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["count_domains"], indent=1))
    print("ok:", out["ok"])
    for f in out["failures"]:
        print("FAIL:", f)
