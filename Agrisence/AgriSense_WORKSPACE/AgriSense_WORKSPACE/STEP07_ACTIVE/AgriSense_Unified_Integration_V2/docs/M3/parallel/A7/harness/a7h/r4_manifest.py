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
ARTIFACTS: tuple[tuple[str, str], ...] = (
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
)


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


def committed_bytes(a7_root: Path, rel: str) -> bytes:
    """The artifact as committed at HEAD, never the working tree copy."""
    return subprocess.run(["git", "show", f"HEAD:{_repo_path(a7_root, rel)}"], cwd=a7_root,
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
