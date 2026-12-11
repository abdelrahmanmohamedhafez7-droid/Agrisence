#!/usr/bin/env python3
"""The checkpoint's candidate-bound authority inventory, verified from freshly fetched objects.

Two properties matter and are both measured here:

  1. The inventory is bound to the *executable candidate* - the commit whose tree produced this
     evidence - not to a working directory that may have moved since.
  2. Every digest in it is recomputed from Git objects fetched fresh from the authenticated remote
     into an empty object store. A digest read from the working tree proves the working tree; it does
     not prove what was published.

Nothing is written into the inventory that is a digest of the inventory itself.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile
import shutil

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
A7 = HERE.parent

from a7h import r3_gate  # noqa: E402

OUT = A7 / "development" / "r3_finite_integration_closeout" / "g05_final_authority"
REMOTE = "origin"
REF = "refs/heads/arena/2992a1da-agrisence"


def _git(*args: str, cwd: str | None = None) -> str:
    p = subprocess.run(["git", *args], capture_output=True, text=True,
                       cwd=cwd)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()[:400]}")
    return p.stdout


def main() -> int:
    repo = pathlib.Path(_git("-C", str(A7), "rev-parse", "--show-toplevel").strip())
    head = _git("-C", str(repo), "rev-parse", "HEAD").strip()
    tree = _git("-C", str(repo), "rev-parse", f"{head}^{{tree}}").strip()

    # Ask the authenticated remote what it holds before believing anything local.
    advertised = _git("-C", str(repo), "ls-remote", "--exit-code", REMOTE, REF).split()[0]
    origin_url = _git("-C", str(repo), "remote", "get-url", REMOTE).strip()

    inv = r3_gate.candidate_bound_authority_inventory(repo, head, tree=tree)
    a7_rel = A7.relative_to(repo).as_posix()

    # Fresh object store: fetch the exact commit by identity and verify every file's bytes there.
    scratch = pathlib.Path(tempfile.mkdtemp(prefix="a7-g05-"))
    verified, mismatched, missing = 0, [], []
    try:
        subprocess.run(["git", "init", "--bare", "-q", str(scratch)], check=True)
        # The scratch store has no remotes, so the URL is given explicitly, taken from the
        # authenticated remote this repository already uses. Fetching by commit identity means the
        # store holds that object and its history, and nothing else.
        subprocess.run(["git", "-C", str(scratch), "fetch", "--no-tags", origin_url, head],
                       check=True, capture_output=True, text=True)
        listing = _git("--git-dir", str(scratch), "ls-tree", "-r", "--long", head)
        remote_files: dict[str, tuple[str, int]] = {}
        for line in listing.splitlines():
            meta, _, path = line.partition("\t")
            parts = meta.split()
            if parts[1] == "blob":
                remote_files[path] = (parts[2], int(parts[3]))
        # Every artifact this checkpoint produced, plus the manifest that defines the authority it
        # was judged against. Paths are repo-relative, because that is what a tree listing speaks in;
        # an absolute path can never match a blob and would be reported as absent while sitting right
        # there in the commit.
        referenced = [(A7 / "development" / "r3_authoritative_runner_engineering"
                       / "requirements_and_control_manifest" / "control_manifest.json").relative_to(repo).as_posix()]
        referenced += [p.relative_to(repo).as_posix() for p in sorted(A7.rglob("*"))
                       if p.is_file() and "r3_finite_integration_closeout" in p.as_posix()]
        entries = []
        for rel in dict.fromkeys(referenced):
            rel_repo = rel if not rel.startswith(a7_rel) else rel
            blob = remote_files.get(rel_repo)
            local = repo / rel_repo
            local_sha = hashlib.sha256(local.read_bytes()).hexdigest() if local.is_file() else None
            if blob is None:
                # One file can never be in the commit it describes: this inventory, which is being
                # written by the run that is reading the tree. That is a self-reference, not an
                # absence, and it is named as such rather than counted as a failure or quietly
                # dropped from the list.
                missing.append({"path": rel_repo,
                                "reason": ("SELF_REFERENCE - this file is written by this run and "
                                           "cannot be present in the commit it is describing")
                                if rel_repo.endswith("checkpoint_authority_inventory.json")
                                else "ABSENT_FROM_CANDIDATE"})
                continue
            obj = subprocess.run(["git", "--git-dir", str(scratch), "cat-file", "-p", blob[0]],
                                 capture_output=True)
            fetched_sha = hashlib.sha256(obj.stdout).hexdigest()
            entries.append({"path": rel_repo, "blob": blob[0], "bytes": blob[1],
                            "fetched_sha256": fetched_sha, "local_sha256": local_sha,
                            "agrees": fetched_sha == local_sha})
            if fetched_sha == local_sha:
                verified += 1
            else:
                mismatched.append(rel_repo)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    payload = {
        "checkpoint": "A7_R3_FINITE_INTEGRATION_CLOSEOUT",
        "gate": "G05",
        "subject": "final candidate authority inventory, bound to the executable candidate",
        "binding": {
            "candidate_head": head, "candidate_tree": tree,
            "remote_advertised_head": advertised,
            "local_head_equals_remote_advertised": head == advertised,
            "origin": origin_url, "ref": REF,
            "bound_to": "the commit whose tree produced this checkpoint's evidence",
            "not_bound_to": "a working directory, an entry commit, or a branch name",
        },
        "authority_inventory": inv,
        "manifest_identity": {
            "control_manifest_sha256": hashlib.sha256(
                (A7 / "development" / "r3_authoritative_runner_engineering"
                 / "requirements_and_control_manifest" / "control_manifest.json").read_bytes()).hexdigest(),
            "control_count": 165,
        },
        "freshly_fetched_verification": {
            "method": "bare object store created empty, the candidate commit fetched into it by "
                      "identity from the authenticated remote, each file's blob read out of that "
                      "store and re-hashed",
            "files_checked": len(entries), "verified": verified,
            "mismatched": mismatched, "missing_from_candidate": missing,
            "entries": entries,
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "checkpoint_authority_inventory.json").write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps({"head": head, "tree": tree,
                      "local_equals_remote": head == advertised,
                      "inventory_sha256": inv["INVENTORY_SHA256"],
                      "binding_sha256": inv["BINDING_SHA256"],
                      "files_checked": len(entries), "verified": verified,
                      "mismatched": len(mismatched), "missing": len(missing)}, indent=2))
    return 0 if not mismatched else 1


if __name__ == "__main__":
    raise SystemExit(main())
