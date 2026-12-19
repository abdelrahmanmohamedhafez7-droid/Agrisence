#!/usr/bin/env python3
"""Write the G03 source/manifest audit and the exact subject manifest of this lane.

    python -B scripts/g03/build_evidence_packet.py [--evidence DIR]

Two records, both derived rather than written by hand:

* ``P6_AUDIT.json`` — the pinned P6 audit G03 performs before adopting anything
  (see ``services/g03/p6_audit.py``);
* ``SUBJECT_MANIFEST.json`` — a SHA-256 (and Git blob id where tracked) for every file of the
  G03 subject: the service package, its control suites and this script. A subject manifest that
  is not derived from the tree is a wish.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.dirname(os.path.dirname(HERE))
DEFAULT_EVIDENCE = os.path.join(DEFAULT_ROOT, "docs", "M3", "central_integration", "evidence",
                                "g03")
SUBJECT_DIRS = ("services/g03", "tests/g03", "scripts/g03")


def _sha256(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _git_toplevel(repo: str) -> str | None:
    completed = subprocess.run(["git", "-C", repo, "rev-parse", "--show-toplevel"],
                               capture_output=True, text=True)
    return completed.stdout.strip() if completed.returncode == 0 else None


def _git_blob(toplevel: str | None, absolute: str) -> str | None:
    """The Git blob id of a tracked file, or None while it is still untracked."""
    if not toplevel:
        return None
    relative = os.path.relpath(absolute, toplevel).replace(os.sep, "/")
    completed = subprocess.run(["git", "-C", toplevel, "rev-parse", f"HEAD:{relative}"],
                               capture_output=True, text=True)
    return completed.stdout.strip() if completed.returncode == 0 else None


def subject_manifest(repo: str) -> dict:
    toplevel = _git_toplevel(repo)
    rows = []
    for directory in SUBJECT_DIRS:
        base = os.path.join(repo, directory)
        for root, _dirs, files in os.walk(base):
            if "__pycache__" in root:
                continue
            for name in sorted(files):
                if name.endswith((".pyc", ".log")):
                    continue
                absolute = os.path.join(root, name)
                relative = os.path.relpath(absolute, repo).replace(os.sep, "/")
                rows.append({"path": relative, "bytes": os.path.getsize(absolute),
                             "sha256": _sha256(absolute),
                             "git_blob": _git_blob(toplevel, absolute)})
    rows.sort(key=lambda row: row["path"])
    with open(os.path.join(repo, "requirements-contract-tests.txt"), "r",
              encoding="utf-8") as handle:
        pins = [line.strip() for line in handle if line.strip()]
    return {
        "protocol": "g03-subject-manifest/1.0",
        "file_count": len(rows),
        "total_bytes": sum(row["bytes"] for row in rows),
        "git_toplevel_relative": True,
        "manifest_digest": hashlib.sha256(
            json.dumps([[row["path"], row["sha256"]] for row in rows],
                       sort_keys=True).encode()).hexdigest(),
        "files": rows,
        "contract_test_pins": pins,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=DEFAULT_ROOT)
    parser.add_argument("--evidence", default=DEFAULT_EVIDENCE)
    # GC-G03-S02: CP01's packet files are history. A later section writes a suffixed packet
    # beside them rather than over them.
    parser.add_argument("--suffix", default="")
    args = parser.parse_args(argv)
    os.makedirs(args.evidence, exist_ok=True)

    import sys
    sys.path.insert(0, args.repo_root)
    from services.g03 import p6_audit

    audit = p6_audit.audit(args.repo_root)
    with open(os.path.join(args.evidence, f"P6_AUDIT{args.suffix}.json"), "w",
              encoding="utf-8") as handle:
        json.dump(audit, handle, indent=2, sort_keys=True)
        handle.write("\n")

    manifest = subject_manifest(args.repo_root)
    with open(os.path.join(args.evidence, f"SUBJECT_MANIFEST{args.suffix}.json"), "w",
              encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
        handle.write("\n")

    print(json.dumps({"p6_audit_verdict": audit["verdict"],
                      "p6_sources_match_published": [item["matches_published"]
                                                     for item in audit["sources"]],
                      "subject_files": manifest["file_count"],
                      "subject_bytes": manifest["total_bytes"],
                      "manifest_digest": manifest["manifest_digest"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
