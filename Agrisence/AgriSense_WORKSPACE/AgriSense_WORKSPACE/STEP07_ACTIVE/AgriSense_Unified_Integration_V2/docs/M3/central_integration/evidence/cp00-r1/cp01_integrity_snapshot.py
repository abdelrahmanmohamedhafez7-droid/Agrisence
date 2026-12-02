#!/usr/bin/env python3
"""PROPOSED CP01 helper: protected-byte and DB-presence snapshot.

Hashes files and uses lstat only.  It never imports application/model code,
never imports sqlite3, and never opens/creates/migrates/deletes any database.
This file is a CP00 planning artifact and was not executed during CP00.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args], check=False,
        capture_output=True, text=True,
    )
    if result.returncode:
        raise RuntimeError(f"git {' '.join(args)} exit={result.returncode}")
    return result.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--protected", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument("--expected-tree", required=True)
    parser.add_argument("--expected-branch", default="arena/d047b5b9-agrisence")
    args = parser.parse_args()

    repo = args.repo.resolve(strict=True)
    backend = repo / "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
    protected_path = args.protected.resolve(strict=True)
    protected_bytes = protected_path.read_bytes()
    document = json.loads(protected_bytes)
    failures: list[str] = []
    actual: dict[str, dict] = {}

    if document.get("foundation_commit") != "41db190a46bd7427c0077035df8d13c0ceb34a22":
        failures.append("protected manifest is not bound to the approved A1 foundation")
    for item in document["records"]:
        relative = item["path"]
        path = backend / relative
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or path.is_symlink():
                failures.append(f"protected path is not a regular non-symlink file: {relative}")
                continue
            digest = sha256(path)
            size = info.st_size
            actual[relative] = {"sha256": digest, "bytes": size}
            if digest != item["sha256"]:
                failures.append(f"protected sha256 mismatch: {relative}")
            if size != item["bytes"]:
                failures.append(f"protected byte count mismatch: {relative}")
        except OSError as exc:
            failures.append(f"protected path unreadable: {relative}: {type(exc).__name__}")

    default_db = backend / "data/agrisense_state.sqlite3"
    db_paths = [default_db] + [Path(str(default_db) + suffix) for suffix in ("-wal", "-shm", "-journal")]
    db_state: dict[str, str] = {}
    for path in db_paths:
        try:
            path.lstat()
        except FileNotFoundError:
            db_state[str(path)] = "ABSENT"
        except OSError as exc:
            db_state[str(path)] = f"INSPECTION_FAILED:{type(exc).__name__}"
            failures.append(f"default DB inspection failed: {path}")
        else:
            db_state[str(path)] = "PRESENT"
            failures.append(f"default DB or sidecar present: {path}")

    environment = {
        "AGRISENSE_DB_PATH": "PRESENT" if "AGRISENSE_DB_PATH" in os.environ else "ABSENT",
        "AGRISENCE_DB_PATH": "PRESENT" if "AGRISENCE_DB_PATH" in os.environ else "ABSENT",
    }
    for name, state in environment.items():
        if state != "ABSENT":
            failures.append(f"parent {name} must be absent, including an empty value")

    branch = git(repo, "branch", "--show-current")
    head = git(repo, "rev-parse", "HEAD")
    tree = git(repo, "rev-parse", "HEAD^{tree}")
    worktree_status = git(repo, "status", "--porcelain=v1", "--untracked-files=all")
    if branch != args.expected_branch:
        failures.append("checkout branch differs from the authorized central branch")
    if head != args.expected_head:
        failures.append("checkout HEAD differs from the expected candidate")
    if tree != args.expected_tree:
        failures.append("checkout tree differs from the expected candidate tree")
    if worktree_status:
        failures.append("worktree is not completely clean, including untracked files")

    model_registry = json.loads((backend / "model_registry.json").read_text(encoding="utf-8"))
    component_registry = json.loads((backend / "component_registry.json").read_text(encoding="utf-8"))
    result = {
        "CP01_PROTECTED_INTEGRITY": "PASS" if not failures else "FAIL",
        "foundation_commit": document["foundation_commit"],
        "protected_manifest_sha256": hashlib.sha256(protected_bytes).hexdigest(),
        "protected_expected_path_count": document["unique_path_count"],
        "protected_observed_path_count": len(actual),
        "protected_category_counts": document["category_counts"],
        "branch": branch,
        "head": head,
        "tree": tree,
        "worktree_status_porcelain": worktree_status,
        "model_active": model_registry.get("active"),
        "component_active": component_registry.get("active"),
        "component_previous_active": component_registry.get("previous_active"),
        "environment": environment,
        "repository_default_db_and_sidecars": db_state,
        "failures": failures,
        "actual": actual,
    }
    output = args.output.resolve()
    if output.is_relative_to(repo):
        raise ValueError("evidence output must be outside the checkout")
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "actual"}, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
