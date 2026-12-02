#!/usr/bin/env python3
"""A4-R1 lane-owned Git ownership validator (R02) — fail-closed, NUL-delimited.

Independently enumerates and validates ALL four change surfaces against the
immutable baseline and the exclusive lane prefix:

  1. aggregate committed changes   git diff --no-renames --name-only -z BASE...HEAD
  2. staged/index changes          git diff --cached  --no-renames --name-only -z
  3. unstaged working-tree changes git diff           --no-renames --name-only -z
  4. untracked files               git ls-files       --others --exclude-standard -z

Fail-closed contract:
  * Every git invocation goes through run_git(), which CHECKS THE EXIT STATUS.
    A failed git command raises OwnershipError("GIT_COMMAND_FAILED", ...) — it
    is never interpreted as an empty clean result.
  * Path enumeration is NUL-delimited only (no splitlines, no whitespace
    splitting); unusual filenames (spaces, UTF-8, leading dashes) are safe.
  * Rename detection is OFF (--no-renames), so renames surface as explicit
    delete+add pairs and BOTH sides are validated against the lane prefix.
  * Modes are validated from `git diff --raw` old/new modes and
    `git ls-files --stage`: symlinks (120000), gitlinks/submodules (160000)
    and special modes are rejected inside the controlled artifact scope;
    mode changes (e.g. 100644 -> 100755) are rejected as anomalies — on the
    committed surface (raw old/new modes), on the staged surface (HEAD vs
    index) and on the worktree surface (index vs lstat mode).
  * Untracked entries are lstat'ed: symlinks, fifos, sockets, devices and
    other special files are rejected; path resolution must not escape the
    repository root or the lane prefix.
  * Staged/unstaged entries are ALSO lstat'ed in the worktree: a tracked
    path replaced by a symlink (typechange) or by a special file is
    rejected — the worktree is never trusted just because the index mode
    looks regular (F02 containment fix).
  * Repository identity, execution branch, origin URL, baseline availability,
    baseline ancestry and an optional expected candidate HEAD are all
    verified; repository-root discovery terminates safely (it cannot loop at
    the filesystem root). Branch identity is fail-closed: with no
    --branch/--expected-head pin a detached HEAD is rejected; with
    require_origin a missing 'origin' remote is rejected (ORIGIN_MISMATCH).

This module is used by conformance/run_all_checks.py before candidate
publication and again before evidence publication, and by
conformance/tools/check_ownership_controls.py (real-git disposable-repository
controls). It never mutates anything.

CLI:
  python3 git_ownership.py --repo-root <dir> --base <sha> --lane-prefix <p>
        [--branch <name>] [--expected-head <sha>] [--origin-url <url>]
        [--require-origin] [--json]
Exit: 0 = PASS; 1 = FAIL (always with a causal signature on stderr).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

# Causal rejection signatures (stable strings for controls/reporting)
SIG_REPO_NOT_FOUND = "REPO_NOT_FOUND"
SIG_GIT_COMMAND_FAILED = "GIT_COMMAND_FAILED"
SIG_BRANCH_MISMATCH = "BRANCH_MISMATCH"
SIG_ORIGIN_MISMATCH = "ORIGIN_MISMATCH"
SIG_BASELINE_MISSING = "BASELINE_MISSING"
SIG_BASELINE_NOT_ANCESTOR = "BASELINE_NOT_ANCESTOR"
SIG_EXPECTED_HEAD_MISMATCH = "EXPECTED_HEAD_MISMATCH"
SIG_PATH_OUTSIDE_LANE = "PATH_OUTSIDE_LANE"
SIG_SYMLINK_UNAUTHORIZED = "SYMLINK_UNAUTHORIZED"
SIG_GITLINK_UNAUTHORIZED = "GITLINK_UNAUTHORIZED"
SIG_SPECIAL_FILE_UNAUTHORIZED = "SPECIAL_FILE_UNAUTHORIZED"
SIG_MODE_ANOMALY = "MODE_ANOMALY"
SIG_UNSAFE_PATH_RESOLUTION = "UNSAFE_PATH_RESOLUTION"

REGULAR_MODES = {"100644", "100755"}
SYMLINK_MODE = "120000"
GITLINK_MODE = "160000"


class OwnershipError(Exception):
    def __init__(self, signature: str, detail: str = ""):
        self.signature = signature
        self.detail = detail
        super().__init__(f"{signature}: {detail}" if detail else signature)


def run_git(repo_root: Path, args: list[str], allowed_rc: tuple[int, ...] = (0,)) -> bytes:
    """Run git with exit-status checking. Any unexpected exit status is an
    explicit failure — never an empty clean result."""
    proc = subprocess.run(["git", "-C", str(repo_root)] + args,
                          capture_output=True, timeout=120)
    if proc.returncode not in allowed_rc:
        err = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise OwnershipError(
            SIG_GIT_COMMAND_FAILED,
            f"`git {' '.join(args[:4])}...` exit={proc.returncode}: {err[0] if err else 'no stderr'}")
    return proc.stdout


def discover_repo_root(start: Path) -> Path:
    """Walk up to find .git; terminate safely at the filesystem root."""
    cur = Path(start).resolve()
    for _ in range(256):  # hard bound; parent==cur also terminates
        if (cur / ".git").exists():
            return cur
        parent = cur.parent
        if parent == cur:
            break
        cur = parent
    raise OwnershipError(SIG_REPO_NOT_FOUND, f"no .git found walking up from {start}")


def _nul_list(out: bytes) -> list[str]:
    return [p.decode("utf-8", "surrogateescape") for p in out.split(b"\0") if p]


def _resolves_outside(repo_root: Path, full: Path) -> bool:
    """True when the resolved location of `full` escapes the resolved repo
    root (containment check; pure and unit-testable without a contrived
    filesystem — F02)."""
    try:
        full.resolve().relative_to(repo_root.resolve())
    except ValueError:
        return True
    return False


def _raw_records(out: bytes) -> list[dict]:
    """Parse `git diff --raw -z` (with --no-renames): records are
    ':oldmode newmode sha sha STATUS\\0path\\0'. Rename records (should not
    occur with --no-renames) carry two paths; handled defensively."""
    toks = out.split(b"\0")
    recs = []
    i = 0
    while i < len(toks):
        tok = toks[i]
        if not tok.startswith(b":"):
            i += 1
            continue
        meta = tok.decode("utf-8", "replace").split()
        # meta: [":oldmode", "newmode", "oldsha", "newsha", "STATUS"]
        status = meta[4] if len(meta) >= 5 else "?"
        i += 1
        if i >= len(toks):
            break
        path = toks[i].decode("utf-8", "surrogateescape")
        i += 1
        if status in ("R", "C") and i < len(toks):
            # defensive: consume the second (destination) side as well
            recs.append({"old_mode": meta[0][1:], "new_mode": meta[1], "status": status,
                         "path": path, "path2": toks[i].decode("utf-8", "surrogateescape")})
            i += 1
            continue
        recs.append({"old_mode": meta[0][1:], "new_mode": meta[1], "status": status, "path": path})
    return recs


def enumerate_changes(repo_root: Path, base: str) -> dict:
    committed = _nul_list(run_git(repo_root, ["diff", "--no-renames", "--name-only", "-z", f"{base}...HEAD"]))
    staged = _nul_list(run_git(repo_root, ["diff", "--cached", "--no-renames", "--name-only", "-z"]))
    unstaged = _nul_list(run_git(repo_root, ["diff", "--no-renames", "--name-only", "-z"]))
    untracked = _nul_list(run_git(repo_root, ["ls-files", "--others", "--exclude-standard", "-z"]))
    raw = _raw_records(run_git(repo_root, ["diff", "--no-renames", "--raw", "-z", f"{base}...HEAD"]))
    return {"committed": committed, "staged": staged, "unstaged": unstaged,
            "untracked": untracked, "raw": raw}


def validate(repo_root: str | os.PathLike | None, base: str, lane_prefix: str,
             branch: str | None = None, expected_head: str | None = None,
             origin_url: str | None = None, require_origin: bool = False) -> dict:
    """Full fail-closed validation. Returns a report dict on PASS; raises
    OwnershipError with a causal signature on any failure."""
    if repo_root is None:
        repo_root = discover_repo_root(Path.cwd())
    repo_root = Path(repo_root)
    if not repo_root.exists():
        raise OwnershipError(SIG_REPO_NOT_FOUND, f"repo root does not exist: {repo_root}")
    if not (repo_root / ".git").exists():
        raise OwnershipError(SIG_REPO_NOT_FOUND, f"no .git at {repo_root} (non-repository invocation)")
    toplevel = run_git(repo_root, ["rev-parse", "--show-toplevel"]).decode().strip()
    if Path(toplevel).resolve() != repo_root.resolve():
        raise OwnershipError(SIG_REPO_NOT_FOUND, f"--repo-root {repo_root} != git toplevel {toplevel}")
    cur = run_git(repo_root, ["branch", "--show-current"]).decode().strip()
    if branch is not None:
        if cur != branch:
            raise OwnershipError(SIG_BRANCH_MISMATCH, f"current={cur!r} expected={branch!r}")
    elif expected_head is None and cur == "":
        # F02 entry fix: with NO pin at all, a detached HEAD must not pass
        # silently — branch identity is unverifiable, so fail closed.
        raise OwnershipError(
            SIG_BRANCH_MISMATCH,
            "HEAD is detached and no --branch/--expected-head pin was supplied; "
            "branch identity cannot be confirmed")
    if origin_url is not None or require_origin:
        proc = subprocess.run(["git", "-C", str(repo_root), "remote", "get-url", "origin"],
                              capture_output=True, timeout=120)
        if proc.returncode != 0:
            # F02 entry fix: a missing 'origin' remote is an ownership failure,
            # never a silent skip (the lane publishes exclusively to origin).
            raise OwnershipError(
                SIG_ORIGIN_MISMATCH,
                "no 'origin' remote configured — fail-closed: a publishable origin "
                "is mandatory for the ownership gate")
        url = proc.stdout.decode().strip()
        if origin_url is not None and url != origin_url:
            raise OwnershipError(SIG_ORIGIN_MISMATCH, f"origin={url!r} expected={origin_url!r}")
    # baseline availability + ancestry
    try:
        run_git(repo_root, ["cat-file", "-e", f"{base}^{{commit}}"])
    except OwnershipError:
        raise OwnershipError(SIG_BASELINE_MISSING, f"commit {base[:12]} not present in this repository")
    rc = subprocess.run(["git", "-C", str(repo_root), "merge-base", "--is-ancestor", base, "HEAD"],
                        capture_output=True).returncode
    if rc not in (0, 1):
        raise OwnershipError(SIG_GIT_COMMAND_FAILED, f"merge-base --is-ancestor exit={rc}")
    if rc == 1:
        raise OwnershipError(SIG_BASELINE_NOT_ANCESTOR, f"{base[:12]} is not an ancestor of HEAD")
    if expected_head is not None:
        head = run_git(repo_root, ["rev-parse", "HEAD"]).decode().strip()
        if head != expected_head:
            raise OwnershipError(SIG_EXPECTED_HEAD_MISMATCH, f"HEAD={head} expected={expected_head}")

    changes = enumerate_changes(repo_root, base)
    lane_prefix = lane_prefix if lane_prefix.endswith("/") else lane_prefix + "/"
    problems: list[str] = []

    def check_prefix(path: str, surface: str) -> None:
        if not path.startswith(lane_prefix):
            problems.append(f"{SIG_PATH_OUTSIDE_LANE} [{surface}] {path}")

    for surface in ("committed", "staged", "unstaged", "untracked"):
        for p in changes[surface]:
            check_prefix(p, surface)
    for rec in changes["raw"]:
        check_prefix(rec["path"], "raw")
        if rec.get("path2"):
            check_prefix(rec["path2"], "raw-rename-dst")

    # mode validation from raw committed diff
    for rec in changes["raw"]:
        new_mode, old_mode = rec["new_mode"], rec["old_mode"]
        if new_mode == SYMLINK_MODE or old_mode == SYMLINK_MODE:
            problems.append(f"{SIG_SYMLINK_UNAUTHORIZED} [committed] {rec['path']} (mode {old_mode}->{new_mode})")
        elif new_mode == GITLINK_MODE or old_mode == GITLINK_MODE:
            problems.append(f"{SIG_GITLINK_UNAUTHORIZED} [committed] {rec['path']} (mode {old_mode}->{new_mode})")
        elif new_mode not in REGULAR_MODES or old_mode not in REGULAR_MODES | {"000000"}:
            problems.append(f"{SIG_SPECIAL_FILE_UNAUTHORIZED} [committed] {rec['path']} (mode {old_mode}->{new_mode})")
        elif old_mode not in ("000000",) and old_mode != new_mode:
            problems.append(f"{SIG_MODE_ANOMALY} [committed] {rec['path']} ({old_mode}->{new_mode})")

    # index/worktree mode + special-file + typechange checks for staged/unstaged
    for surface in ("staged", "unstaged"):
        for p in changes[surface]:
            out = run_git(repo_root, ["ls-files", "--stage", "--", p])
            index_mode = ""
            for line in out.decode("utf-8", "surrogateescape").splitlines():
                toks = line.split()
                mode = toks[0] if toks else ""
                if not mode:
                    continue
                index_mode = mode
                if mode == SYMLINK_MODE:
                    problems.append(f"{SIG_SYMLINK_UNAUTHORIZED} [{surface}] {p}")
                elif mode == GITLINK_MODE:
                    problems.append(f"{SIG_GITLINK_UNAUTHORIZED} [{surface}] {p}")
                elif mode not in REGULAR_MODES:
                    problems.append(f"{SIG_SPECIAL_FILE_UNAUTHORIZED} [{surface}] {p} (index mode {mode})")
            # F02 entry fix: staged mode transition = committed HEAD mode vs index mode
            if surface == "staged" and index_mode in REGULAR_MODES:
                head_out = run_git(repo_root, ["ls-tree", "HEAD", "--", p])
                head_toks = head_out.decode("utf-8", "surrogateescape").split()
                head_mode = head_toks[0] if head_toks else ""
                if head_mode in REGULAR_MODES and head_mode != index_mode:
                    problems.append(f"{SIG_MODE_ANOMALY} [staged] {p} ({head_mode}->{index_mode})")
            # F02 entry fix: the WORKTREE is lstat'ed for every staged/unstaged
            # entry — a tracked path replaced by a symlink (typechange) or a
            # special file is rejected even when the index mode looks regular.
            full = repo_root / p
            try:
                st = os.lstat(full)
            except OSError:
                st = None  # deleted in the worktree: a legitimate unstaged deletion
            if st is not None:
                if stat.S_ISLNK(st.st_mode):
                    problems.append(f"{SIG_SYMLINK_UNAUTHORIZED} [{surface}-worktree] {p} "
                                    "(tracked path replaced by a symlink in the worktree)")
                elif not stat.S_ISREG(st.st_mode):
                    problems.append(f"{SIG_SPECIAL_FILE_UNAUTHORIZED} [{surface}-worktree] {p} "
                                    f"(mode {oct(stat.S_IMODE(st.st_mode))})")
                elif index_mode in REGULAR_MODES:
                    wt_mode = "100755" if st.st_mode & stat.S_IXUSR else "100644"
                    if wt_mode != index_mode:
                        problems.append(f"{SIG_MODE_ANOMALY} [{surface}-worktree] {p} "
                                        f"({index_mode}->{wt_mode})")
                if _resolves_outside(repo_root, full):
                    problems.append(f"{SIG_UNSAFE_PATH_RESOLUTION} [{surface}-worktree] {p} "
                                    "resolves outside repo root")
    for p in changes["untracked"]:
        full = repo_root / p
        try:
            st = os.lstat(full)
        except OSError as exc:
            problems.append(f"{SIG_UNSAFE_PATH_RESOLUTION} [untracked] {p}: {exc}")
            continue
        if stat.S_ISLNK(st.st_mode):
            problems.append(f"{SIG_SYMLINK_UNAUTHORIZED} [untracked] {p}")
        elif not stat.S_ISREG(st.st_mode):
            problems.append(f"{SIG_SPECIAL_FILE_UNAUTHORIZED} [untracked] {p} (mode {oct(stat.S_IMODE(st.st_mode))})")
        # resolved-location escape check (symlinks already rejected above)
        if _resolves_outside(repo_root, full):
            problems.append(f"{SIG_UNSAFE_PATH_RESOLUTION} [untracked] {p} resolves outside repo root")

    if problems:
        raise OwnershipError(problems[0].split(" ")[0], "; ".join(problems[:12]))

    return {
        "verdict": "PASS",
        "repo_root": str(repo_root),
        "base": base,
        "lane_prefix": lane_prefix,
        "counts": {k: len(changes[k]) for k in ("committed", "staged", "unstaged", "untracked")},
        "head": run_git(repo_root, ["rev-parse", "HEAD"]).decode().strip(),
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo-root", default=None)
    ap.add_argument("--base", required=True)
    ap.add_argument("--lane-prefix", required=True)
    ap.add_argument("--branch", default=None)
    ap.add_argument("--expected-head", default=None)
    ap.add_argument("--origin-url", default=None)
    ap.add_argument("--require-origin", action="store_true",
                    help="fail closed (ORIGIN_MISMATCH) when no 'origin' remote is configured")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv[1:])
    try:
        report = validate(args.repo_root, args.base, args.lane_prefix,
                          branch=args.branch, expected_head=args.expected_head,
                          origin_url=args.origin_url, require_origin=args.require_origin)
    except OwnershipError as exc:
        print(f"OWNERSHIP FAIL [{exc.signature}] {exc.detail}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        c = report["counts"]
        print(f"OWNERSHIP PASS head={report['head'][:12]} committed={c['committed']} "
              f"staged={c['staged']} unstaged={c['unstaged']} untracked={c['untracked']} "
              f"all under {report['lane_prefix'][:48]}...")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
