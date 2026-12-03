#!/usr/bin/env python3
"""Control-only R4-R1 source/protected-state preflight; never imports app code."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

EXPECTED_BRANCH = "arena/b7904c38-agrisence"
REQUIRED_ANCESTOR = "022484cf39c0723ed9be0fdae4ca264a55fb58d7"
FROZEN_REMOTE_REFS = {
    "refs/heads/arena/39adb68d-agrisence": "41db190a46bd7427c0077035df8d13c0ceb34a22",
    "refs/heads/arena/33eb9825-agrisence": "73075c2952d1fc4d42a82735e09a883f5443d150",
    "refs/heads/arena/eb780cb6-agrisense": "2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4",
    "refs/heads/arena/ab4efc72-agrisence": "40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9",
    "refs/heads/parallel/a5-offline-tooling": "40e6eb71f4ffa1e720a82bcff31dd6ed13ae07dd",
    "refs/heads/arena/797cdd6a-agrisence": "0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c",
    "refs/heads/parallel/central-integration": "41db190a46bd7427c0077035df8d13c0ceb34a22",
    "refs/heads/parallel/a7-secure-transport": "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d",
    "refs/heads/arena/d047b5b9-agrisence": "bca1ad5a580492f15c9b2f5df672aeb0fb3bbe0d",
    "refs/heads/main": "d80f903eb4d980c8e21d64447c31fc904f860a86",
}
R4_MANIFEST_SHA256 = "fc305eb85444e5e89b02607987ab924bf54b218698dee6b0a17764edb4841041"
FAILED_MANIFEST_SHA256 = "14bfd5d2e188869e8d8a3d559f0dff280dbde0a9352cdff67ea70e3784189072"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          text=True, capture_output=True).stdout.strip()


def check(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> int:
    if len(sys.argv) != 4:
        raise SystemExit("usage: candidate_preflight.py <repo> <candidate-backend> <attempt-root>")
    repo, backend, attempt = map(Path, sys.argv[1:])
    repo, backend, attempt = repo.resolve(strict=True), backend.resolve(strict=True), attempt.resolve(strict=True)
    attempt_meta = attempt / "attempt-started.txt"
    lines = attempt_meta.read_text().splitlines()
    meta = dict(line.split("=", 1) for line in lines if "=" in line)
    head, tree = meta.get("SOURCE_HEAD"), meta.get("SOURCE_TREE")
    check(meta.get("ONE_RECONSTRUCTION_STARTED") == "ONE_RECONSTRUCTION_STARTED", "attempt marker missing")
    check(bool(head and tree), "candidate identity missing from attempt marker")
    check(git(backend, "rev-parse", "HEAD") == head, "candidate worktree HEAD differs from attempt identity")
    check(git(backend, "rev-parse", "HEAD^{tree}") == tree, "candidate worktree tree differs from attempt identity")
    check(git(backend, "status", "--porcelain") == "", "candidate worktree is not clean")
    check(git(backend, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD", "candidate worktree is not detached")
    check(git(repo, "branch", "--show-current") == EXPECTED_BRANCH, "publication branch changed")
    check(git(repo, "merge-base", "--is-ancestor", REQUIRED_ANCESTOR, head) == "", "source candidate does not descend from required entry")

    source_base = backend / "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
    cp01a = source_base / "docs/M3/central_integration/evidence/cp01-a"
    payload = json.loads((cp01a / "payload-committed.json").read_text())
    check(payload.get("CP01A_PAYLOAD_COMMITTED") == "PASS" and len(payload.get("records", [])) == 24,
          "reviewed 24-file integrated payload manifest invalid")
    payload_failures = []
    for record in payload["records"]:
        path = source_base / record["path"]
        if not path.is_file() or path.stat().st_size != record["bytes"] or sha(path) != record["sha256"]:
            payload_failures.append(record["path"])
    check(not payload_failures, f"integrated payload identity mismatch: {payload_failures}")

    protected = json.loads((cp01a / "protected-after-source.json").read_text())
    expected = protected.get("actual")
    check(protected.get("CP01_PROTECTED_INTEGRITY") == "PASS" and isinstance(expected, dict)
          and len(expected) == 126, "reviewed 126-path protected inventory invalid")
    protected_failures = []
    for relative, identity in expected.items():
        path = source_base / relative
        if not path.is_file() or path.stat().st_size != identity["bytes"] or sha(path) != identity["sha256"]:
            protected_failures.append(relative)
    check(not protected_failures, f"protected source/state identity mismatch: {protected_failures}")

    default_db = source_base / "data/agrisense_state.sqlite3"
    db_candidates = [default_db, *(Path(str(default_db) + suffix) for suffix in ("-wal", "-shm", "-journal"))]
    db_present = [str(path) for path in db_candidates if os.path.lexists(path)]
    check(not db_present, f"repository default database or sidecar present: {db_present}")

    r4_dir = source_base / "docs/M3/central_integration/evidence/cp01-b/r4-s3-causal-resolution"
    failed_dir = source_base / "docs/M3/central_integration/evidence/cp01-b/arena-fresh-continuation"
    r4_manifest = r4_dir / "SHA256SUMS"
    failed_manifest = failed_dir / "SHA256SUMS"
    check(sha(r4_manifest) == R4_MANIFEST_SHA256, "earlier R4 manifest digest changed")
    check(sha(failed_manifest) == FAILED_MANIFEST_SHA256, "historical failed-execution manifest digest changed")
    for directory, manifest in ((r4_dir, "SHA256SUMS"), (failed_dir, "SHA256SUMS")):
        subprocess.run(["sha256sum", "-c", manifest], cwd=directory, check=True,
                       stdout=subprocess.DEVNULL)

    remote = subprocess.run(["git", "ls-remote", "origin", *FROZEN_REMOTE_REFS.keys()],
                            cwd=repo, check=True, text=True, capture_output=True).stdout
    remote_map = {line.split()[1]: line.split()[0] for line in remote.splitlines() if line.split()}
    check(remote_map == FROZEN_REMOTE_REFS,
          f"frozen remote refs differ: expected {FROZEN_REMOTE_REFS}, actual {remote_map}")
    active_remote = subprocess.run(["git", "ls-remote", "origin", "refs/heads/arena/b7904c38-agrisence"],
                                   cwd=repo, check=True, text=True, capture_output=True).stdout.split()
    check(bool(active_remote) and active_remote[0] == git(repo, "rev-parse", "HEAD"),
          "active remote does not match clean publication branch HEAD")
    check(git(repo, "merge-base", "--is-ancestor", head, active_remote[0]) == "",
          "execution source is not an ancestor of the published branch")

    record = {
        "R4_R1_CANDIDATE_SOURCE_PREFLIGHT": "PASS",
        "application_modules_imported": False,
        "application_process_started": False,
        "execution_head": head,
        "execution_tree": tree,
        "required_ancestor": REQUIRED_ANCESTOR,
        "candidate_worktree_clean_detached": True,
        "integrated_payload_files_verified": len(payload["records"]),
        "protected_paths_verified": len(expected),
        "repository_default_db_and_sidecars": "ABSENT",
        "r4_manifest_sha256": sha(r4_manifest),
        "historical_failed_execution_manifest_sha256": sha(failed_manifest),
        "frozen_remote_refs": remote_map,
        "active_publication_head": active_remote[0],
        "authority_issued": False,
        "runtime_qualified": False,
    }
    out = attempt / "evidence/candidate-preflight.json"
    out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    os.chmod(out, 0o600)
    print(json.dumps(record, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"CANDIDATE_PREFLIGHT_FAIL={type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
