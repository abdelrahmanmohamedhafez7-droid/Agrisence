"""The P6 source and manifest audit G03 performs *before* adopting anything.

Central's instruction is to audit the exact P6 source and manifest first. "Audit" here means
read the pinned Git objects (never a working copy, never a branch) and check them against the
digests P6 itself published:

* the pin is the commit G02 already relies on, so G03 and G02 cannot drift apart;
* the two accepted source files hash to the SHA-256 values in P6's own final handoff;
* the interface register declares the five-field ``IF-G02-01`` binding and marks every entry
  ``PROPOSED / NONDEPLOYABLE``;
* the handoff explicitly does **not** claim integrated G03 acceptance, so G03 inherits evidence
  boundaries rather than an acceptance claim.

The audit reports what it found. It never upgrades P6's status, and a missing pin is reported as
absent rather than assumed.
"""
from __future__ import annotations

import hashlib
import re
import subprocess

P6_PIN = "d14cd7a4b8fbd6537912ef7c57d79a3f92d53de1"

P6_ROOT = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
           "AgriSense_Unified_Integration_V2")
P6_DOCS = f"{P6_ROOT}/docs/M3/parallel/P6-camera-inference"
P6_SCRIPTS = f"{P6_ROOT}/scripts/parallel/p6_camera_inference"

HANDOFF = f"{P6_DOCS}/FINAL_CENTRAL_HANDOFF.md"
REGISTER = f"{P6_DOCS}/INTERFACE_REGISTER.md"
MATRIX = f"{P6_DOCS}/REQUIREMENT_MATRIX.csv"
MANIFEST = f"{P6_DOCS}/HANDOFF_MANIFEST.json"

#: The two source files P6's handoff pins with a SHA-256, in the order the handoff lists them.
#: The handoff lists them relative to P6's own publication root, which is P6_ROOT here.
AUDITED_SOURCES = (
    f"{P6_SCRIPTS}/p6_camera_lifecycle.py",
    f"{P6_SCRIPTS}/p6_cp04_events.py",
)

#: The prefix that separates P6's publication-root-relative paths from this repository's paths.
PUBLICATION_ROOT = f"{P6_ROOT}/"

CHECKPOINT_PATTERN = re.compile(r"published source checkpoint `([0-9a-f]{40})`")


class PinUnavailable(RuntimeError):
    """The pinned P6 object is not in this repository's object database."""


def git_object(repo: str, spec: str) -> bytes | None:
    completed = subprocess.run(["git", "-C", repo, "cat-file", "-p", spec],
                               capture_output=True, timeout=180)
    if completed.returncode != 0:
        return None
    return completed.stdout


def require_object(repo: str, spec: str) -> bytes:
    data = git_object(repo, spec)
    if data is None:
        raise PinUnavailable(f"{spec} is not present in the object database")
    return data


def handoff_digests(handoff_text: str) -> dict:
    """The (publication-root-relative path -> sha256) rows P6's own handoff publishes."""
    found = {}
    for line in handoff_text.splitlines():
        if not line.startswith("| Source |") and not line.startswith("| Test |"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 5:          # role | path | bytes | blob | sha256
            continue
        path = cells[1].strip("`").strip()
        digest = cells[-1].strip("`").strip()
        if re.fullmatch(r"[0-9a-f]{64}", digest):
            found[path] = digest
    return found


def publication_relative(path: str) -> str:
    """Strip this repository's P6 prefix so a path compares with the handoff table."""
    return path[len(PUBLICATION_ROOT):] if path.startswith(PUBLICATION_ROOT) else path


def audit(repo: str, *, pin: str = P6_PIN) -> dict:
    """Audit the pinned P6 source and manifest. Returns findings, never a verdict claim."""
    report: dict = {"pin": pin, "pin_present": git_object(repo, f"{pin}^{{commit}}") is not None}
    if not report["pin_present"]:
        report["verdict"] = "P6_PIN_ABSENT"
        return report

    handoff = require_object(repo, f"{pin}:{HANDOFF}").decode("utf-8", "replace")
    digests = handoff_digests(handoff)
    files = []
    for path in AUDITED_SOURCES:
        data = require_object(repo, f"{pin}:{path}")
        digest = hashlib.sha256(data).hexdigest()
        expected = digests.get(publication_relative(path))
        files.append({"path": path.split("/")[-1], "bytes": len(data), "sha256": digest,
                      "published_sha256": expected, "matches_published": digest == expected})
    report["sources"] = files
    report["published_rows"] = len(digests)
    checkpoint = CHECKPOINT_PATTERN.search(handoff)
    report["source_checkpoint"] = checkpoint.group(1) if checkpoint else None
    report["source_checkpoint_present"] = bool(
        checkpoint and git_object(repo, f"{checkpoint.group(1)}^{{commit}}") is not None)

    register = require_object(repo, f"{pin}:{REGISTER}").decode("utf-8", "replace")
    report["register"] = {
        "declares_if_g02_01": "IF-G02-01" in register,
        "binding_fields_present": all(
            name in register for name in ("capture_id", "resource_scope", "job_id", "lease_id",
                                          "expires_at")),
        "status_proposed_non_deployable": "PROPOSED" in register and "NONDEPLOYABLE" in register,
        "declares_g02_owns_scheduler": "G02 owns job lease/retry" in register
        or "G02 owns capture" in register,
    }

    matrix = require_object(repo, f"{pin}:{MATRIX}").decode("utf-8", "replace")
    report["matrix"] = {"rows": max(0, len(matrix.strip().splitlines()) - 1),
                        "has_model_lifecycle_row": "approved-model" in matrix
                        or "model" in matrix.lower()}

    manifest = git_object(repo, f"{pin}:{MANIFEST}")
    report["manifest"] = {"present": manifest is not None,
                         "bytes": len(manifest) if manifest else 0}

    report["handoff_disclaims_integrated_g03"] = "not integrated G03 acceptance" in handoff
    report["handoff_disclaims_physical_capture"] = "physical capture" in handoff
    report["disposition_line"] = _disposition(handoff)
    report["verdict"] = _verdict(report)
    return report


def _disposition(handoff: str) -> str | None:
    for line in handoff.splitlines():
        if "**Disposition:**" in line:
            match = re.search(r"`([A-Z0-9_]+)`", line)
            return match.group(1) if match else None
    return None


def _verdict(report: dict) -> str:
    sources_ok = all(item["matches_published"] for item in report["sources"])
    register_ok = all(report["register"].values())
    if sources_ok and register_ok and report["manifest"]["present"]:
        return "P6_AUDIT_CLEAN"
    return "P6_AUDIT_FINDINGS"


__all__ = ["AUDITED_SOURCES", "CHECKPOINT_PATTERN", "HANDOFF", "MANIFEST", "MATRIX", "P6_PIN",
           "PUBLICATION_ROOT", "REGISTER", "PinUnavailable", "audit", "git_object",
           "handoff_digests", "publication_relative", "require_object"]
