#!/usr/bin/env python3
"""Regenerate HANDOFF_MANIFEST.json for the P3-engineering-gui delivery root.

The manifest lists every artefact under docs/M3/parallel/P3-engineering-gui/
except itself, plus every source file under engineering_gui/. Hashes are
computed from the working tree; after the fast-forward push the same hashes are
re-verified against the published tree.

Run from the repository root:

    python3 docs/M3/parallel/P3-engineering-gui/evidence/P3-01-R1/manifest_helper.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

BACKEND_REL = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
               "STEP07_ACTIVE/AgriSense_Unified_Integration_V2")
DELIVERY_REL = os.path.join(BACKEND_REL, "docs/M3/parallel/P3-engineering-gui")
ENGINEERING_REL = os.path.join(BACKEND_REL, "engineering_gui")


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def walk(root: str, skip: set) -> list:
    found = []
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in skip)
        for name in sorted(files):
            full = os.path.join(current, name)
            found.append(os.path.relpath(full, root))
    return sorted(found)


def main() -> int:
    repo = os.getcwd()
    delivery = os.path.join(repo, DELIVERY_REL)
    engineering = os.path.join(repo, ENGINEERING_REL)
    files = []
    for relative in walk(delivery, {".git"}):
        if relative == "HANDOFF_MANIFEST.json":
            continue
        full = os.path.join(delivery, relative)
        files.append({"path": relative, "bytes": os.path.getsize(full),
                      "sha256": sha256_file(full)})
    files.sort(key=lambda entry: entry["path"])
    ui = []
    for relative in walk(engineering, {".git", "node_modules", "playwright-report", "test-results", "__pycache__", ".venv"}):
        full = os.path.join(engineering, relative)
        ui.append({"path": relative, "bytes": os.path.getsize(full),
                   "sha256": sha256_file(full)})
    ui.sort(key=lambda entry: entry["path"])

    manifest_path = os.path.join(delivery, "HANDOFF_MANIFEST.json")
    manifest = json.load(open(manifest_path, encoding="utf-8"))
    manifest["files"] = files
    manifest["ui_files"] = ui
    manifest["counts"] = {"files": len(files), "ui_files": len(ui)}
    with open(manifest_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    print(f"wrote {manifest_path}: {len(files)} delivery files, {len(ui)} UI files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
