#!/usr/bin/env python3
"""PROPOSED CP01 helper: verify exact payload bytes and staged ownership.

Read-only with respect to the checkout.  No application import, SQLite import,
model inference, test collection, network access, or database open is performed.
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
import sys


def git(repo: Path, *args: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(repo), *args], check=False, capture_output=True
    )
    if result.returncode:
        raise RuntimeError(
            f"git {' '.join(args)} exit={result.returncode}: "
            f"{result.stderr.decode('utf-8', 'replace')}"
        )
    return result.stdout


def nul_paths(payload: bytes) -> set[str]:
    return {os.fsdecode(item) for item in payload.split(b"\0") if item}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--require-staged", action="store_true")
    group.add_argument("--require-committed", action="store_true")
    args = parser.parse_args()

    repo = args.repo.resolve(strict=True)
    backend = repo / "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
    document = json.loads(args.manifest.read_text(encoding="utf-8"))
    records = document["records"]
    expected_repo_paths = {item["repository_path"] for item in records}
    expected_backend_paths = {item["path"] for item in records}
    failures: list[str] = []
    observed: list[dict] = []

    if len(records) != 24 or len(expected_backend_paths) != 24:
        failures.append("manifest must contain exactly 24 unique payload paths")
    if document.get("status") != "PROPOSED_ONLY_NOT_APPLIED_NOT_AUTHORIZED":
        failures.append("unexpected manifest status")

    for item in records:
        path = backend / item["path"]
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or path.is_symlink():
                failures.append(f"not a regular non-symlink file: {item['path']}")
                continue
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            mode = "100755" if info.st_mode & 0o111 else "100644"
            row = {
                "path": item["path"],
                "sha256": digest,
                "bytes": len(data),
                "mode": mode,
            }
            observed.append(row)
            if digest != item["sha256"]:
                failures.append(f"payload sha256 mismatch: {item['path']}")
            if len(data) != item["bytes"]:
                failures.append(f"payload byte count mismatch: {item['path']}")
            if mode != item["source_mode"]:
                failures.append(f"payload mode mismatch: {item['path']}")
        except OSError as exc:
            failures.append(f"payload unreadable: {item['path']}: {type(exc).__name__}")

    staged = nul_paths(git(repo, "diff", "--cached", "--name-only", "-z"))
    unstaged = nul_paths(git(repo, "diff", "--name-only", "-z"))
    untracked = nul_paths(git(repo, "ls-files", "--others", "--exclude-standard", "-z"))
    deleted = nul_paths(git(repo, "diff", "--cached", "--diff-filter=D", "--name-only", "-z"))
    if args.require_staged:
        if staged != expected_repo_paths:
            failures.append(
                "staged path set mismatch: "
                + json.dumps(
                    {
                        "missing": sorted(expected_repo_paths - staged),
                        "unexpected": sorted(staged - expected_repo_paths),
                    },
                    sort_keys=True,
                )
            )
        if deleted:
            failures.append(f"staged deletions forbidden: {sorted(deleted)}")
    if args.require_committed:
        committed = nul_paths(git(
            repo, "diff", "--name-only", "-z", document["foundation"]["commit"], "HEAD"
        ))
        committed_deleted = nul_paths(git(
            repo, "diff", "--diff-filter=D", "--name-only", "-z",
            document["foundation"]["commit"], "HEAD"
        ))
        if committed != expected_repo_paths:
            failures.append(
                "committed delta path set mismatch: "
                + json.dumps(
                    {
                        "missing": sorted(expected_repo_paths - committed),
                        "unexpected": sorted(committed - expected_repo_paths),
                    }, sort_keys=True,
                )
            )
        if committed_deleted:
            failures.append(f"committed deletions forbidden: {sorted(committed_deleted)}")
        if staged:
            failures.append(f"unexpected staged changes after candidate commit: {sorted(staged)}")
    else:
        committed = set()
        committed_deleted = set()
    if args.require_staged or args.require_committed:
        if unstaged:
            failures.append(f"unstaged tracked changes present: {sorted(unstaged)}")
        if untracked:
            failures.append(f"untracked files present: {sorted(untracked)}")

    result = {
        "CP01_PAYLOAD": "PASS" if not failures else "FAIL",
        "foundation_commit": document["foundation"]["commit"],
        "selected_path_count": len(records),
        "observed_path_count": len(observed),
        "require_staged": args.require_staged,
        "require_committed": args.require_committed,
        "committed_delta_count": len(committed),
        "committed_deleted_count": len(committed_deleted),
        "staged_count": len(staged),
        "unstaged_count": len(unstaged),
        "untracked_count": len(untracked),
        "deleted_count": len(deleted),
        "failures": failures,
        "observed": observed,
    }
    output = args.output.resolve()
    if output.is_relative_to(repo):
        raise ValueError("evidence output must be outside the checkout")
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "observed"}, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
