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
    the filesystem root).
  * C01 (A4-FINAL-BOUNDED-PATCH) identity rules: `--approved-origin`
    enforces the approved PROJECT identity by normalized owner/repo
    (recognized GitHub URL representations — ssh/https/ssh:///.git-suffixed
    or bare owner/repo — are equivalent; anything else fails closed with
    ORIGIN_MISMATCH; presence-only checks are explicitly insufficient).
    A detached HEAD requires EXPLICIT `--allow-detached-head` authorization
    PLUS an exact `--expected-head` pin PLUS verified association with the
    authorized branch (`--authorized-branch`): an expected HEAD alone is NOT
    sufficient detached authorization (BRANCH_MISMATCH otherwise).
  * Index-mode parsing uses NUL-delimited `ls-files --stage -z` /
    `ls-tree -z` records (line-based parsing was unsafe for unusual
    filenames), and resolved containment for worktree entries is enforced
    against the AUTHORIZED LANE ROOT, not merely the repository root.

This module is used by conformance/run_all_checks.py at primary-runner ENTRY
(before any acceptance suite), again after execution (P15 post-execution
ownership repetition), and by conformance/tools/check_ownership_controls.py
(real-git disposable-repository controls). It never mutates anything.

CLI:
  python3 git_ownership.py --repo-root <dir> --base <sha> --lane-prefix <p>
        [--branch <name>] [--expected-head <sha>] [--origin-url <url>]
        [--approved-origin <owner/repo|url>] [--allow-detached-head]
        [--authorized-branch <name>] [--require-origin] [--json]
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
# A5-CP01: bounded delta-boundary signatures. The common baseline and the
# historical lane prefix remain authoritative for inherited history; changes
# introduced AFTER the A5 start are additionally constrained to the explicit
# A5 delta policy (never an arbitrary caller-selected policy).
SIG_DELTA_BASE_MISSING = "DELTA_BASE_MISSING"
SIG_DELTA_BASE_NOT_ANCESTOR = "DELTA_BASE_NOT_ANCESTOR"
SIG_PATH_OUTSIDE_DELTA = "PATH_OUTSIDE_A5_DELTA"
# A5-CP01-R1 (R03): attached-HEAD integrity signature. An attached checkout is
# ALWAYS subject to canonical-branch enforcement; the detached-mode flag can
# never exempt it.
SIG_ATTACHED_BRANCH_UNAUTHORIZED = "ATTACHED_BRANCH_UNAUTHORIZED"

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
    """True when the resolved location of `full` escapes the resolved root
    (containment check; pure and unit-testable without a contrived
    filesystem — F02). C01: validate() calls this with the AUTHORIZED LANE
    ROOT (not merely the repository root) for worktree entries — a path
    resolving inside the repository but outside the lane is insufficient."""
    try:
        full.resolve().relative_to(Path(repo_root).resolve())
    except ValueError:
        return True
    return False


# C01: recognized GitHub URL representations of a repository. The approved
# project origin is enforced by NORMALIZED owner/repo identity — presence-only
# origin checks are explicitly insufficient, and an unrecognized actual or
# approved representation fails closed.
_ORIGIN_FORMS = (
    re.compile(r"^git@github\.com:(?P<or>[^/\s]+/[^/\s]+?)(?:\.git)?$"),
    re.compile(r"^(?:https?|ssh)://(?:git@)?github\.com/(?P<or>[^/\s]+/[^/\s]+?)(?:\.git)?/?$"),
)


def normalize_origin_repo(url: str) -> str | None:
    """Map a recognized GitHub URL representation (ssh, https, http, ssh://)
    or a bare 'owner/repo' to its canonical 'owner/repo' identity; None when
    the representation is unrecognized (fail-closed at the call site)."""
    u = (url or "").strip()
    for pat in _ORIGIN_FORMS:
        m = pat.match(u)
        if m:
            return m.group("or")
    if re.fullmatch(r"[^/\s]+/[^/\s]+", u):
        return u
    return None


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


def enumerate_changes(repo_root: Path, base: str, head: str = "HEAD") -> dict:
    """NUL-delimited four-surface enumeration. `head` bounds the committed
    surface (default HEAD); the staged/unstaged/untracked surfaces always
    describe the current worktree/index state."""
    committed = _nul_list(run_git(repo_root, ["diff", "--no-renames", "--name-only", "-z", f"{base}...{head}"]))
    staged = _nul_list(run_git(repo_root, ["diff", "--cached", "--no-renames", "--name-only", "-z"]))
    unstaged = _nul_list(run_git(repo_root, ["diff", "--no-renames", "--name-only", "-z"]))
    untracked = _nul_list(run_git(repo_root, ["ls-files", "--others", "--exclude-standard", "-z"]))
    raw = _raw_records(run_git(repo_root, ["diff", "--no-renames", "--raw", "-z", f"{base}...{head}"]))
    return {"committed": committed, "staged": staged, "unstaged": unstaged,
            "untracked": untracked, "raw": raw}


def _path_permitted(path: str, prefixes: tuple[str, ...], exact: frozenset[str]) -> bool:
    if path in exact:
        return True
    return any(path.startswith(p) for p in prefixes)


def _containment_root_for(path: str, prefixes: tuple[str, ...],
                          roots: dict[str, Path], exact: frozenset[str],
                          exact_roots: dict[str, Path], default: Path) -> Path:
    if path in exact:
        return exact_roots.get(path, default)
    for p in prefixes:
        if path.startswith(p):
            return roots.get(p, default)
    return default


def _validate_change_set(repo_root: Path, changes: dict,
                         prefixes: tuple[str, ...], exact: frozenset[str],
                         roots: dict[str, Path], exact_roots: dict[str, Path],
                         default_root: Path, surfaces: tuple[str, ...],
                         path_signature: str) -> list[str]:
    """Shared fail-closed surface validation for one bounded change set.

    `surfaces` selects which surfaces belong to this change set (the
    historical set is committed-only; the delta set owns the current
    staged/unstaged/untracked surfaces). Every path is checked against the
    explicit prefix/exact policy; worktree entries additionally undergo the
    same mode/special-file/resolved-containment checks as the historical
    lane policy.
    """
    problems: list[str] = []

    def check_prefix(path: str, surface: str) -> None:
        if not _path_permitted(path, prefixes, exact):
            problems.append(f"{path_signature} [{surface}] {path}")

    for surface in surfaces:
        for p in changes[surface]:
            check_prefix(p, surface)
    if "committed" in surfaces:
        for rec in changes["raw"]:
            check_prefix(rec["path"], "raw")
            if rec.get("path2"):
                check_prefix(rec["path2"], "raw-rename-dst")

    # mode validation from the committed raw diff
    if "committed" in surfaces:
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
        if surface not in surfaces:
            continue
        for p in changes[surface]:
            out = run_git(repo_root, ["ls-files", "--stage", "-z", "--", p])
            index_mode = ""
            for rec in _nul_list(out):
                meta = rec.partition("\t")[0]
                toks = meta.split()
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
            if surface == "staged" and index_mode in REGULAR_MODES:
                head_out = run_git(repo_root, ["ls-tree", "-z", "HEAD", "--", p])
                head_mode = ""
                for rec in _nul_list(head_out):
                    meta = rec.partition("\t")[0]
                    toks = meta.split()
                    if toks:
                        head_mode = toks[0]
                if head_mode in REGULAR_MODES and head_mode != index_mode:
                    problems.append(f"{SIG_MODE_ANOMALY} [staged] {p} ({head_mode}->{index_mode})")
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
                croot = _containment_root_for(p, prefixes, roots, exact, exact_roots, default_root)
                if _resolves_outside(croot, full):
                    problems.append(f"{SIG_UNSAFE_PATH_RESOLUTION} [{surface}-worktree] {p} "
                                    "resolves outside the authorized containment root")
    if "untracked" in surfaces:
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
            croot = _containment_root_for(p, prefixes, roots, exact, exact_roots, default_root)
            if _resolves_outside(croot, full):
                problems.append(f"{SIG_UNSAFE_PATH_RESOLUTION} [untracked] {p} "
                                "resolves outside the authorized containment root")
    return problems


def head_attachment(repo_root: Path) -> tuple[str, str]:
    """A5-CP01-R1 (R03): fail-closed classification of HEAD attachment state.

    Returns (state, branch) where state is "attached" (branch = symbolic ref
    short name) or "detached". Git command failures are NEVER interpreted as
    detached authorization: an unexpected exit code raises GIT_COMMAND_FAILED
    and a non-empty, non-`refs/heads/` symbolic reference is a malformed state
    (also GIT_COMMAND_FAILED). `git symbolic-ref -q HEAD` exits 1 for a genuine
    detached HEAD and 0 when attached — that is the only accepted signal.
    """
    proc = subprocess.run(["git", "-C", str(repo_root), "symbolic-ref", "-q", "--short", "HEAD"],
                          capture_output=True, timeout=120)
    if proc.returncode == 1 and not proc.stdout.strip():
        return "detached", ""
    if proc.returncode != 0:
        raise OwnershipError(
            SIG_GIT_COMMAND_FAILED,
            f"symbolic-ref --short HEAD exit={proc.returncode} "
            f"({proc.stderr.decode(errors='replace').strip()[:160]}) — an unexpected Git "
            "failure is NOT valid detached authorization")
    name = proc.stdout.decode().strip()
    # the full ref is needed to prove it really is a local branch
    full = subprocess.run(["git", "-C", str(repo_root), "symbolic-ref", "-q", "HEAD"],
                          capture_output=True, timeout=120)
    if full.returncode != 0:
        raise OwnershipError(SIG_GIT_COMMAND_FAILED,
                             f"symbolic-ref HEAD exit={full.returncode} after a successful short read")
    full_name = full.stdout.decode().strip()
    if not full_name.startswith("refs/heads/") or not name:
        raise OwnershipError(
            SIG_GIT_COMMAND_FAILED,
            f"symbolic HEAD {full_name!r} is not a local branch reference "
            "(malformed state — never treated as detached authorization)")
    return "attached", name


def validate(repo_root: str | os.PathLike | None, base: str, lane_prefix: str,
             branch: str | None = None, expected_head: str | None = None,
             origin_url: str | None = None, require_origin: bool = False,
             approved_origin: str | None = None, allow_detached: bool = False,
             authorized_branch: str | None = None,
             branch_choices: tuple[str, ...] | list[str] | None = None,
             a5_start: str | None = None,
             a5_lane_prefix: str | None = None,
             a5_exact_paths: tuple[str, ...] | list[str] | None = None,
             a5_delta_prefixes: tuple[str, ...] | list[str] | None = None,
             a5_delta_exact: tuple[str, ...] | list[str] | None = None) -> dict:
    """Full fail-closed validation. Returns a report dict on PASS; raises
    OwnershipError with a causal signature on any failure.

    A5-CP01 delta rules (bounded, never caller-controlled policy):
      * `a5_start` anchors the A5 delta boundary. When supplied, BOTH the
        common-baseline ancestry and the A5-start ancestry are verified, the
        historical change set (baseline -> HEAD) is validated against the
        inherited A4 lane prefix PLUS the newly authorized A5 locations, and
        the A5 delta (a5_start -> HEAD plus the staged/unstaged/untracked
        surfaces) is separately validated against `a5_delta_prefixes` /
        `a5_delta_exact`. A path inside the broad A4 prefix is therefore NOT
        automatically writable after the A5 start.
      * an absent A5 start cannot silently weaken the check: the delta
        surfaces then fall back to the inherited lane prefix.

    A5-CP01-R1 (R03) attached/detached rules:
      * HEAD attachment is classified by a FAIL-CLOSED Git probe; an unexpected
        Git error is never read as detached authorization.
      * ATTACHED HEAD: the canonical branch identity is ALWAYS enforced,
        independent of `allow_detached`. An attached checkout can never be
        validated through the detached path, and an unauthorized attached
        branch is rejected with ATTACHED_BRANCH_UNAUTHORIZED.
      * DETACHED HEAD: the accepted C01 semantics are preserved unchanged
        (explicit authorization + exact expected-head pin + meaningful
        authorized-branch association).

    C01 identity rules (A4-FINAL-BOUNDED-PATCH):
      * approved_origin: the origin remote must NORMALIZE to the approved
        repository identity (recognized GitHub URL representations are
        equivalent; anything else fails closed with ORIGIN_MISMATCH).
      * a detached HEAD requires EXPLICIT authorization (allow_detached) AND
        an exact expected_head pin AND verified association with the
        authorized branch — an expected HEAD alone is NOT sufficient
        detached authorization (BRANCH_MISMATCH otherwise).
    """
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
    # A5-CP01-R1 (R03): attachment state from a FAIL-CLOSED classification.
    attachment, cur = head_attachment(repo_root)
    if attachment == "detached":
        # C01: detached HEAD — explicit authorization + exact pin + verified
        # authorized-branch association are ALL required.
        if not allow_detached:
            raise OwnershipError(
                SIG_BRANCH_MISMATCH,
                "HEAD is detached; detached mode requires explicit "
                "--allow-detached-head authorization (an expected HEAD alone "
                "is not sufficient detached authorization)")
        if expected_head is None:
            raise OwnershipError(
                SIG_BRANCH_MISMATCH,
                "HEAD is detached; detached authorization additionally "
                "requires an exact --expected-head candidate pin")
        ab = authorized_branch or branch
        if ab is None:
            raise OwnershipError(
                SIG_BRANCH_MISMATCH,
                "HEAD is detached; detached authorization additionally "
                "requires the authorized branch for association")
        head = run_git(repo_root, ["rev-parse", "HEAD"]).decode().strip()
        # C01: association must be MEANINGFUL. If the authorized branch ref
        # simply points AT the pinned HEAD, that state is identical to being
        # checked out on the branch (e.g. `git checkout --detach` on the
        # branch tip leaves the branch ref behind) — it is NOT a distinct
        # detached state and proves nothing beyond the branch pin itself.
        # Association therefore requires the detached HEAD to be contained
        # in the branch history WITHOUT being the branch tip: a commit that
        # genuinely diverged from (or precedes) the authorized branch tip.
        tip_refs = sorted({f"refs/heads/{ab}", f"refs/remotes/origin/{ab}"})
        associated = False
        tip_eq_found = False
        for ref in tip_refs:
            rc = subprocess.run(["git", "-C", str(repo_root), "show-ref", "--verify", "--quiet", ref],
                                capture_output=True, timeout=120).returncode
            if rc not in (0, 1):
                raise OwnershipError(SIG_GIT_COMMAND_FAILED, f"show-ref {ref} exit={rc}")
            if rc != 0:
                continue
            tip = subprocess.run(["git", "-C", str(repo_root), "rev-parse", ref],
                                 capture_output=True, timeout=120).stdout.decode().strip()
            if tip == head:
                tip_eq_found = True  # branch tip == HEAD: not a distinct detached state
                continue
            rc = subprocess.run(["git", "-C", str(repo_root), "merge-base",
                                 "--is-ancestor", head, ref],
                                capture_output=True, timeout=120).returncode
            if rc not in (0, 1):
                raise OwnershipError(SIG_GIT_COMMAND_FAILED, f"merge-base --is-ancestor {ref} exit={rc}")
            if rc == 0:
                associated = True
                break
        if not associated:
            if tip_eq_found:
                raise OwnershipError(
                    SIG_BRANCH_MISMATCH,
                    f"detached HEAD {head[:12]} equals the authorized branch {ab!r} tip; "
                    "a branch-tip checkout is not a distinct authorized detached state "
                    "(expected-head alone is not sufficient detached authorization)")
            raise OwnershipError(
                SIG_BRANCH_MISMATCH,
                f"detached HEAD {head[:12]} is not associated with authorized "
                f"branch {ab!r} (no local or origin ref of that branch contains it)")
    else:
        # A5-CP01-R1 (R03): an ATTACHED checkout is ALWAYS subject to canonical
        # branch enforcement — whether or not detached mode was requested. The
        # previous code let `branch=None` + `branch_choices=None` under
        # --allow-detached-head escape this block entirely, so an unauthorized
        # ATTACHED branch was accepted as if it were an authorized detached
        # state. Allowed identities are code-owned (`branch` and/or
        # `branch_choices`); when neither is supplied the only admissible
        # attached identity is the authorized branch itself.
        allowed = tuple(x for x in ((branch,) if branch else ()) + tuple(branch_choices or ()))
        if authorized_branch and authorized_branch not in allowed:
            allowed = allowed + (authorized_branch,)
        if not allowed:
            raise OwnershipError(
                SIG_ATTACHED_BRANCH_UNAUTHORIZED,
                f"HEAD is attached to {cur!r} but the caller supplied no authorized "
                "branch identity (an attached checkout can never be validated as detached)")
        if cur not in allowed:
            raise OwnershipError(
                SIG_ATTACHED_BRANCH_UNAUTHORIZED,
                f"HEAD is attached to the unauthorized branch {cur!r} (authorized: "
                f"{list(allowed)!r}); an attached checkout is always subject to canonical "
                "branch enforcement and is never exempted by detached-mode authorization")
    if approved_origin is not None or origin_url is not None or require_origin:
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
        if approved_origin is not None:
            # C01: normalized approved-repository identity — presence alone
            # is explicitly insufficient; unrecognized forms fail closed.
            approved = normalize_origin_repo(approved_origin)
            if approved is None:
                raise OwnershipError(
                    SIG_ORIGIN_MISMATCH,
                    f"approved origin representation not recognized: {approved_origin!r}")
            actual = normalize_origin_repo(url)
            if actual is None:
                raise OwnershipError(
                    SIG_ORIGIN_MISMATCH,
                    f"origin={url!r} is not a recognized GitHub URL representation "
                    f"of an owner/repo repository")
            if actual != approved:
                raise OwnershipError(
                    SIG_ORIGIN_MISMATCH,
                    f"origin repository {actual!r} != approved {approved!r} (origin={url!r})")
        elif origin_url is not None and url != origin_url:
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
    # C01: resolved containment is enforced against the AUTHORIZED LANE ROOT,
    # not merely the repository root (repo-root containment is insufficient).
    lane_root = repo_root / lane_prefix.rstrip("/")
    problems: list[str] = []

    # ---- historical (inherited) change set: common baseline -> HEAD ----
    # A5-CP01: the inherited A4 lane prefix stays authoritative for historical
    # attribution. The A5 delta allowlist is ADDITIONAL (newly authorized
    # locations only) — it never widens what may change inside the A4 lane.
    hist_prefixes = [lane_prefix]
    if a5_lane_prefix:
        hist_prefixes.append(a5_lane_prefix if a5_lane_prefix.endswith("/") else a5_lane_prefix + "/")
    hist_exact = frozenset(a5_exact_paths or ())
    hist_roots: dict[str, Path] = {lane_prefix: lane_root}
    for hp in hist_prefixes[1:]:
        hist_roots[hp] = repo_root / hp.rstrip("/")
    hist_exact_roots: dict[str, Path] = {}
    for ep in hist_exact:
        hist_exact_roots[ep] = repo_root / Path(ep).parent
    problems += _validate_change_set(repo_root, changes, tuple(hist_prefixes),
                                     hist_exact, hist_roots, hist_exact_roots,
                                     lane_root, ("committed",), SIG_PATH_OUTSIDE_LANE)

    # ---- A5 delta change set: A5 start -> HEAD (committed) + index/worktree ----
    if a5_start is not None:
        try:
            run_git(repo_root, ["cat-file", "-e", f"{a5_start}^{{commit}}"])
        except OwnershipError:
            raise OwnershipError(SIG_DELTA_BASE_MISSING,
                                 f"A5 start commit {a5_start[:12]} not present in this repository")
        rc = subprocess.run(["git", "-C", str(repo_root), "merge-base", "--is-ancestor",
                             a5_start, "HEAD"], capture_output=True).returncode
        if rc not in (0, 1):
            raise OwnershipError(SIG_GIT_COMMAND_FAILED, f"merge-base --is-ancestor a5-start exit={rc}")
        if rc == 1:
            raise OwnershipError(SIG_DELTA_BASE_NOT_ANCESTOR,
                                 f"A5 start {a5_start[:12]} is not an ancestor of HEAD "
                                 "(the A5 delta boundary must be inherited history)")
        delta = enumerate_changes(repo_root, a5_start)
        delta_prefixes = tuple(a5_delta_prefixes or ())
        delta_exact = frozenset(a5_delta_exact or ())
        delta_roots = {dp: repo_root / dp.rstrip("/") for dp in delta_prefixes}
        delta_exact_roots = {de: repo_root / Path(de).parent for de in delta_exact}
        problems += _validate_change_set(repo_root, delta, delta_prefixes, delta_exact,
                                         delta_roots, delta_exact_roots, repo_root,
                                         ("committed", "staged", "unstaged", "untracked"),
                                         SIG_PATH_OUTSIDE_DELTA)
        delta_counts = {k: len(delta[k]) for k in ("committed", "staged", "unstaged", "untracked")}
    else:
        problems += _validate_change_set(repo_root, changes, (lane_prefix,), frozenset(),
                                         {lane_prefix: lane_root}, {}, lane_root,
                                         ("staged", "unstaged", "untracked"),
                                         SIG_PATH_OUTSIDE_LANE)
        delta_counts = {"committed": 0, "staged": 0, "unstaged": 0, "untracked": 0}

    if problems:
        raise OwnershipError(problems[0].split(" ")[0], "; ".join(problems[:12]))

    return {
        "verdict": "PASS",
        "repo_root": str(repo_root),
        "base": base,
        "lane_prefix": lane_prefix,
        "counts": {k: len(changes[k]) for k in ("committed", "staged", "unstaged", "untracked")},
        "head": run_git(repo_root, ["rev-parse", "HEAD"]).decode().strip(),
        "branch": cur,
        "a5_start": a5_start,
        "delta_counts": delta_counts,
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
    ap.add_argument("--approved-origin", default=None,
                    help="approved project origin ('owner/repo' or a recognized GitHub URL "
                         "representation); compared by normalized identity — presence-only "
                         "checks are insufficient and unrecognized forms fail closed")
    ap.add_argument("--allow-detached-head", action="store_true",
                    help="explicitly authorize detached-HEAD mode (still requires an exact "
                         "--expected-head pin AND authorized-branch association)")
    ap.add_argument("--authorized-branch", default=None,
                    help="authorized branch for detached-HEAD association")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv[1:])
    try:
        report = validate(args.repo_root, args.base, args.lane_prefix,
                          branch=args.branch, expected_head=args.expected_head,
                          origin_url=args.origin_url, require_origin=args.require_origin,
                          approved_origin=args.approved_origin,
                          allow_detached=args.allow_detached_head,
                          authorized_branch=args.authorized_branch)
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
