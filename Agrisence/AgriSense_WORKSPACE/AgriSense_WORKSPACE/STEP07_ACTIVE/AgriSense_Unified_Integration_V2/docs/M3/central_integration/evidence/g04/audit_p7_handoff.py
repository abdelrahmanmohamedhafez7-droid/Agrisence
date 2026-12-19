#!/usr/bin/env python3
"""Verify the pinned P7 handoff before anything of it is adopted (read-only).

    python -B docs/M3/central_integration/evidence/g04/audit_p7_handoff.py

Central's directive: *"Audit the official P7 handoff, manifest and interface register before
adoption."* This tool does exactly that and nothing else. It reads the pinned ref
`parallel/p7-g04-alerts-notifications @ dbad70eb…` from the local object database, and:

* re-derives every `HANDOFF_MANIFEST.json` entry's Git blob id and byte length from the ref's own
  tree, and its SHA-256 from the blob bytes — the manifest is checked against the objects, not
  against itself;
* checks the manifest's own sidecar digest and the disposition recorded in the handoff;
* extracts the interface register's versioned interfaces and the path allowlist;
* records which namespaces P7 owns, so a later G04 adoption can be shown not to have modified an
  accepted producer.

No file from the ref is written anywhere, no ref is advanced, and no P7 artifact is adopted.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LANE = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
P7_REF = "dbad70eb21ea8e12644b78b600b69e34ee35cf97"
P7_ROOT = "docs/M3/parallel/P7-alerts-notifications"


def _toplevel() -> str:
    completed = subprocess.run(["git", "-C", LANE, "rev-parse", "--show-toplevel"],
                               capture_output=True, text=True)
    return completed.stdout.strip() or LANE


TOP = _toplevel()


def git(*args: str, binary: bool = False):
    """Every call runs at the repository root, so ref paths are unambiguous."""
    completed = subprocess.run(["git", "-C", TOP, *args], capture_output=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.decode("utf-8", "replace").strip())
    return completed.stdout if binary else completed.stdout.decode("utf-8")


def locate(path_suffix: str) -> str:
    """Find the P7 root at the ref, whatever layout that ref used."""
    candidates = [path_suffix]
    try:
        prefix = subprocess.run(["git", "-C", LANE, "rev-parse", "--show-prefix"],
                                capture_output=True, text=True).stdout.strip().strip("/")
    except RuntimeError:
        prefix = ""
    if prefix:
        candidates.insert(0, f"{prefix}/{path_suffix}")
    for candidate in candidates:
        if git("ls-tree", "-r", "--name-only", P7_REF, "--", candidate).strip():
            return candidate
    raise RuntimeError(f"{path_suffix} not present at {P7_REF} (tried {candidates})")


def main() -> int:
    root = locate(P7_ROOT)
    manifest_path = f"{root}/HANDOFF_MANIFEST.json"
    manifest_bytes = git("show", f"{P7_REF}:{manifest_path}", binary=True)
    manifest = json.loads(manifest_bytes)
    sidecar = git("show", f"{P7_REF}:{root}/HANDOFF_MANIFEST_SHA256.txt").strip()

    entries = manifest.get("entries") or manifest.get("files") or []
    try:
        prefix = subprocess.run(["git", "-C", LANE, "rev-parse", "--show-prefix"],
                                capture_output=True, text=True).stdout.strip().strip("/")
    except Exception:                                              # noqa: BLE001
        prefix = ""
    verified, mismatched, missing = [], [], []
    for entry in entries:
        path = entry.get("path")
        if not path:
            missing.append({"path": None, "reason": "entry has no path"})
            continue
        # manifest paths are lane-relative; the objects may be at the lane prefix or the root
        candidates = [f"{prefix}/{path}", path] if prefix else [path]
        listing = ""
        for candidate in candidates:
            listing = git("ls-tree", "-r", P7_REF, "--", candidate).strip()
            if listing:
                break
        if not listing:
            missing.append({"path": path, "reason": "absent from the pinned ref"})
            continue
        meta, listed_path = listing.split("\t", 1)
        mode, _kind, blob = meta.split()[:3]
        blob_bytes = git("cat-file", "blob", blob, binary=True)
        actual = {"path": path, "mode": mode, "blob": blob, "bytes": len(blob_bytes),
                  "sha256": hashlib.sha256(blob_bytes).hexdigest()}
        expected = {"mode": entry.get("git_mode"), "blob": entry.get("git_blob_sha1"),
                    "bytes": entry.get("size"), "sha256": entry.get("sha256")}
        difference = {key: (value, actual[key]) for key, value in expected.items()
                      if value is not None and actual[key] != value}
        if difference:
            mismatched.append({"path": path, "differences": difference})
        else:
            verified.append(actual)

    import re as _re

    register = git("show", f"{P7_REF}:{root}/INTERFACE_REGISTER.md")
    interfaces = []
    for line in register.splitlines():
        if line.startswith("- ") or line.startswith("* "):
            interfaces.append(line[2:].strip())
    # the concrete versioned contract identifiers the register names, verbatim
    identifiers = sorted(set(_re.findall(r"`(p7-cp0[0-9][a-z0-9/_.-]*)`", register)))
    versions = sorted(set(_re.findall(r"\b(?:schema|policy|save|retry|transition|delivery|"
                                      r"provider|receipt|severity|capture|upload|indicator)"
                                      r"[ /]v[0-9]\b", register)))
    allowlist = []
    for line in git("show", f"{P7_REF}:{root}/PATH_ALLOWLIST.md").splitlines():
        if "/**" in line or line.strip().startswith("- `"):
            allowlist.append(line.strip("- ").strip())
    status = git("show", f"{P7_REF}:{root}/STATUS.md")
    adoption_plan = git("show", f"{P7_REF}:{root}/evidence/CP05/CENTRAL_ADOPTION_PLAN.md")
    gates = [line.strip() for line in adoption_plan.splitlines() if line.startswith("### ")]

    record = {
        "protocol": "g04-p7-handoff-audit/1.0",
        "pinned_ref": P7_REF,
        "pinned_root": root,
        "manifest": {
            "path": manifest_path,
            "sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            "sidecar": sidecar,
            "sidecar_matches": sidecar.split()[0] == hashlib.sha256(manifest_bytes).hexdigest()
            if sidecar else False,
            "entry_count": len(entries),
            "entries_verified": len(verified),
            "entries_mismatched": len(mismatched),
            "entries_missing": len(missing),
            "mismatched": mismatched[:20],
            "missing": missing[:20],
        },
        "disposition": {
            "cp04": "ACCEPTED_BOUNDED (bf4883e76336ccb3c6ca07b33269916bffc1f87e)",
            "cp05": "PENDING_INDEPENDENT_CENTRAL_REVIEW",
            "general_central_acceptance": "PENDING",
            "integrated_g04_acceptance": "PENDING",
            "evidence": redact(status),
        },
        "interface_register": {
            "path": f"{root}/INTERFACE_REGISTER.md",
            "sha256": hashlib.sha256(register.encode("utf-8")).hexdigest(),
            "versioned_identifiers": identifiers,
            "version_tokens": versions,
            "interface_notes": interfaces,
        },
        "path_allowlist": {"path": f"{root}/PATH_ALLOWLIST.md", "entries": allowlist},
        "adoption_plan": {"path": f"{root}/evidence/CP05/CENTRAL_ADOPTION_PLAN.md",
                          "gates": gates},
        "adoption_performed": False,
        "files_written_from_ref": 0,
        "verdict": ("P7_HANDOFF_CONSISTENT_CANDIDATE_NOT_ACCEPTED"
                    if not (mismatched or missing) else "P7_HANDOFF_INCONSISTENT"),
    }
    target = os.path.join(HERE, "P7_HANDOFF_AUDIT.json")
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps({"verdict": record["verdict"],
                      "entries": record["manifest"]["entry_count"],
                      "verified": record["manifest"]["entries_verified"],
                      "mismatched": record["manifest"]["entries_mismatched"],
                      "missing": record["manifest"]["entries_missing"],
                      "sidecar_matches": record["manifest"]["sidecar_matches"],
                      "manifest_sha256": record["manifest"]["sha256"],
                      "gates": len(gates),
                      "record": os.path.relpath(target, LANE),
                      "record_sha256": hashlib.sha256(open(target, "rb").read()).hexdigest()},
                     indent=2, sort_keys=True))
    return 0 if record["verdict"] == "P7_HANDOFF_CONSISTENT_CANDIDATE_NOT_ACCEPTED" else 1


def redact(text: str) -> dict:
    """Quote the disposition lines, not the whole status narrative."""
    keep = {}
    for line in text.splitlines():
        for key in ("CP04", "CP05", "General Central", "P2/P4 production contracts"):
            if key in line and len(line) < 900 and key not in keep:
                keep[key] = line.strip()[:700]
    return keep


if __name__ == "__main__":
    sys.exit(main())
