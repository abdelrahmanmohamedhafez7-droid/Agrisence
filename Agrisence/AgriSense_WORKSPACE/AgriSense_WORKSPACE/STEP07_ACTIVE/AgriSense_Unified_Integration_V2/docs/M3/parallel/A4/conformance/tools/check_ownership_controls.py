#!/usr/bin/env python3
"""A4-R1 ownership enforcement controls (R02) — REAL git execution on fresh
disposable isolated repositories.

Every control invokes the actual validation path (git_ownership.validate)
against a throwaway repository created under the system temp directory. The
disposable repositories use explicitly isolated test configuration (fake lane
prefix, dummy origin) that CANNOT be mistaken for actual project acceptance.
No mutation is ever made in the real protected checkout.

Controls (each records its causal signature; a control that fails for an
unrelated reason is NOT a valid pass):

  C01 clean authorized repository state passes
  C02 valid lane-local committed additions pass (incl. unusual filenames)
  C03 unauthorized committed change fails            -> PATH_OUTSIDE_LANE
  C04 unauthorized staged-only change fails          -> PATH_OUTSIDE_LANE
  C05 unauthorized unstaged change fails             -> PATH_OUTSIDE_LANE
  C06 unauthorized untracked file fails              -> PATH_OUTSIDE_LANE
  C07 rename OUTSIDE lane -> INTO lane fails         -> PATH_OUTSIDE_LANE (delete side)
  C08 rename INTO lane -> OUTSIDE fails              -> PATH_OUTSIDE_LANE (add side)
  C09 unusual filename/path handling stays correct   -> (part of C02 pass; dash/space/UTF-8)
  C10 unauthorized symlink fails (untracked + committed) -> SYMLINK_UNAUTHORIZED
  C11 file-mode anomaly fails (100644 -> 100755)     -> MODE_ANOMALY
  C12 unauthorized gitlink/submodule change fails    -> GITLINK_UNAUTHORIZED
  C13 git command failure fails closed               -> GIT_COMMAND_FAILED
  C14 wrong repository identity fails                -> ORIGIN_MISMATCH
  C15 wrong execution branch fails                   -> BRANCH_MISMATCH
  C16 missing/invalid baseline ancestry fails        -> BASELINE_MISSING / BASELINE_NOT_ANCESTOR
  C17 non-repository invocation terminates with failure -> REPO_NOT_FOUND
  C18 expected-candidate-head mismatch fails         -> EXPECTED_HEAD_MISMATCH

F02 entry-path controls (single authoritative ownership mechanism):
  C19 deep non-repo tree + filesystem-root discovery terminate safely
                                                          -> REPO_NOT_FOUND (no fs-root loop)
  C20 missing origin remote with require_origin fails closed -> ORIGIN_MISMATCH
  C20b present origin remote with require_origin passes      -> (pass)
  C21a detached HEAD with an explicit branch pin fails   -> BRANCH_MISMATCH
  C21b detached HEAD with an expected-head pin ALONE fails -> BRANCH_MISMATCH
      (C01/A4-FINAL-BOUNDED-PATCH: an expected HEAD alone is NOT sufficient
       detached authorization — the earlier pass-expectation was reversed)
  C22a staged-only mode transition (HEAD 100644 -> index 100755) fails -> MODE_ANOMALY
  C22b unstaged worktree mode transition (index vs lstat) fails        -> MODE_ANOMALY
  C23a tracked lane file replaced IN PLACE by a symlink whose target is
      outside the repo (worktree typechange) fails        -> SYMLINK_UNAUTHORIZED
  C23b tracked directory replaced by an escaping symlink (directory
      swap: deletion side inside lane, untracked symlink side) fails
      closed                                        -> UNSAFE_PATH_RESOLUTION
      (first causal signature; the untracked symlink side additionally
       raises SYMLINK_UNAUTHORIZED — both appear in the rejection detail)
  C23c containment resolution logic unit probe (_resolves_outside)
                                                          -> (pass; escape vs contained)
  C24 newline-containing filename is enumerated exactly by the
      authoritative NUL-delimited enumeration            -> (pass; the old
      splitlines()-based runner enumeration split it in two)

C01 (A4-FINAL-BOUNDED-PATCH) identity controls:
  C21c explicitly authorized detached HEAD (allow-detached + exact pin +
      verified authorized-branch association) passes     -> (pass; the ONLY
      sanctioned detached path)
  C21d detached HEAD with explicit authorization but NO verifiable
      authorized-branch association fails               -> BRANCH_MISMATCH
  C21e explicitly authorized detached HEAD pinned AT the branch tip fails
      -> BRANCH_MISMATCH (a branch-tip checkout is not a distinct
      authorized detached state)
  C25 approved-origin enforcement: a different repository fails closed
                                                          -> ORIGIN_MISMATCH
  C26 equivalent URL representations of the SAME approved repository
      (ssh form vs https form) are recognized as equivalent -> (pass)
  C27 unrecognized origin representation fails closed (no presence-only
      acceptance)                                       -> ORIGIN_MISMATCH
  C28 resolved containment is judged against the AUTHORIZED LANE ROOT
      (unit probe): an in-repo-but-out-of-lane resolution is OUTSIDE the
      lane root although it IS inside the repo root (the old rule) —
      integration-level rejection is covered by C23a/C23b

A5-CP01 delta-boundary controls (disposable repositories; the inherited
common baseline and lane remain in force, and the A5 delta is anchored to an
explicit A5 start commit):
  C29 a newly authorized A5 location committed after the A5 start passes
  C29b the single permitted inherited-file reconciliation passes
  C30 an inherited A4-package file modified AFTER the A5 start fails
                                                          -> PATH_OUTSIDE_A5_DELTA
  C31 an unauthorized backend path after the A5 start fails
                                                          -> PATH_OUTSIDE_A5_DELTA
  C32 an unauthorized other-lane path after the A5 start fails
                                                          -> PATH_OUTSIDE_A5_DELTA
  C33 staged out-of-scope path after the A5 start fails   -> PATH_OUTSIDE_A5_DELTA
  C34 unstaged out-of-scope path after the A5 start fails -> PATH_OUTSIDE_A5_DELTA
  C35 untracked out-of-scope path after the A5 start fails-> PATH_OUTSIDE_A5_DELTA
  C36 missing A5 start commit fails closed                -> DELTA_BASE_MISSING
  C37 A5 start that is NOT an ancestor of HEAD fails closed
                                                          -> DELTA_BASE_NOT_ANCESTOR
  C38 historical attribution is retained: a pre-A5-start inheritance that is
      outside the A5 delta policy still passes (the A5 delta never rewrites
      history)
  C39 an out-of-policy path that exists ONLY before the A5 start is still
      caught by the historical surface     -> PATH_OUTSIDE_LANE

A5-CP01-R1 (R03) attached-branch enforcement controls:
  C40 an unauthorized ATTACHED branch with allow_detached=True and otherwise
      valid prerequisites fails         -> ATTACHED_BRANCH_UNAUTHORIZED
      (the accepted detached flag can NEVER exempt an attached checkout)
  C41 the same unauthorized attached branch without allow_detached fails
                                          -> ATTACHED_BRANCH_UNAUTHORIZED
  C42 an attached branch matching the authorized identity passes even with
      allow_detached=True (the flag cannot break a legitimate attached run)
  C43 a malformed symbolic HEAD state (non-refs/heads reference) fails closed
                                          -> GIT_COMMAND_FAILED
      (a Git/symbolic-state failure is never read as detached authorization)
  C13b/C15 now carry the attached-specific signature for attached branches.

Run: python3 check_ownership_controls.py
Exit: 0 = all controls behave as required; 1 = any control misbehaves.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_ownership import (OwnershipError, validate,  # noqa: E402
                           SIG_PATH_OUTSIDE_LANE, SIG_SYMLINK_UNAUTHORIZED,
                           SIG_MODE_ANOMALY, SIG_GITLINK_UNAUTHORIZED,
                           SIG_GIT_COMMAND_FAILED, SIG_ORIGIN_MISMATCH,
                           SIG_BRANCH_MISMATCH, SIG_BASELINE_MISSING,
                           SIG_BASELINE_NOT_ANCESTOR, SIG_REPO_NOT_FOUND,
                           SIG_EXPECTED_HEAD_MISMATCH, SIG_UNSAFE_PATH_RESOLUTION,
                           SIG_DELTA_BASE_MISSING, SIG_DELTA_BASE_NOT_ANCESTOR,
                           SIG_PATH_OUTSIDE_DELTA, SIG_ATTACHED_BRANCH_UNAUTHORIZED)

LANE = "lane/"          # fake lane prefix — disposable-repo test config only
OUTSIDE = "other/"      # unauthorized surface
# A5 delta configuration — disposable-repo test config only (the production
# values live in run_all_checks.py and are never caller-controlled there).
A5_PREFIX = "lane/a5/"          # newly authorized A5 location
A5_EVIDENCE = "lane/a5-evidence/"   # second authorized A5 location (prefix)
A5_EXACT = "lane/manifest.json"     # the single permitted inherited-file reconciliation
ENV = {**os.environ,
       "GIT_AUTHOR_NAME": "A4-Control", "GIT_AUTHOR_EMAIL": "ctl@a4.invalid",
       "GIT_COMMITTER_NAME": "A4-Control", "GIT_COMMITTER_EMAIL": "ctl@a4.invalid",
       "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}

RESULTS: list[tuple[str, str, str]] = []


def git(root: Path, *args: str, allowed: tuple[int, ...] = (0,)) -> str:
    p = subprocess.run(["git", "-C", str(root)] + list(args), capture_output=True, env=ENV)
    assert p.returncode in allowed, f"git {args} exit {p.returncode}: {p.stderr.decode()[:200]}"
    return p.stdout.decode()


def fresh_repo() -> tuple[Path, str]:
    root = Path(tempfile.mkdtemp(prefix="a4-own-ctl-"))
    git(root, "init", "-q", "-b", "main")
    (root / "seed.txt").write_text("seed\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD").strip()
    return root, base


def expect(name: str, expected_sig: str, fn) -> None:
    try:
        fn()
    except OwnershipError as exc:
        if exc.signature == expected_sig:
            RESULTS.append(("PASS", name, f"rejected with {exc.signature}"))
        else:
            RESULTS.append(("FAIL", name, f"wrong causal signature: got {exc.signature}, expected {expected_sig} ({exc.detail[:120]})"))
        return
    except AssertionError as exc:
        RESULTS.append(("FAIL", name, f"harness error: {exc}"))
        return
    RESULTS.append(("FAIL", name, "validator WRONGLY PASSED the tampered state"))


def expect_detail(name: str, primary_sig: str, required_detail_sig: str, fn) -> None:
    """Rejection control where the FIRST causal signature may legitimately be
    an earlier (inherited) surface, but the required A5-delta signature MUST
    also be carried by the fail-closed detail. Both surfaces are real
    defense-in-depth: an out-of-lane path after the A5 start is rejected by
    the inherited surface AND by the A5 delta surface."""
    try:
        fn()
    except OwnershipError as exc:
        ok_primary = exc.signature in (primary_sig, required_detail_sig)
        ok_detail = required_detail_sig in (exc.detail or "")
        if ok_primary and ok_detail:
            RESULTS.append(("PASS", name,
                            f"rejected (first signature {exc.signature}); "
                            f"detail carries {required_detail_sig}"))
        else:
            RESULTS.append(("FAIL", name,
                            f"unexpected rejection surface: got {exc.signature}, "
                            f"expected {primary_sig}/{required_detail_sig}; "
                            f"detail={exc.detail[:160]}"))
        return
    except AssertionError as exc:
        RESULTS.append(("FAIL", name, f"harness error: {exc}"))
        return
    RESULTS.append(("FAIL", name, "validator WRONGLY PASSED the tampered state"))


def expect_pass(name: str, fn) -> None:
    try:
        fn()
        RESULTS.append(("PASS", name, "accepted"))
    except OwnershipError as exc:
        RESULTS.append(("FAIL", name, f"validator WRONGLY REJECTED: {exc.signature}: {exc.detail[:140]}"))
    except AssertionError as exc:
        RESULTS.append(("FAIL", name, f"harness error: {exc}"))


def write_lane(root: Path, rel: str, content: str = "x\n") -> Path:
    p = root / LANE / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
    return p


# ---------------- controls ----------------

def c01():
    root, base = fresh_repo()
    try:
        validate(root, base, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c02():
    root, base = fresh_repo()
    try:
        write_lane(root, "doc.md", "# lane doc\n")
        write_lane(root, "uni code-é.txt", "utf8 name\n")
        write_lane(root, "-leading-dash.txt", "dash name\n")
        write_lane(root, "deep/nested/dir/file.json", "{}\n")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "lane additions")
        validate(root, base, LANE, branch="main",
                 expected_head=git(root, "rev-parse", "HEAD").strip())
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c03():
    root, base = fresh_repo()
    try:
        (root / OUTSIDE).mkdir(parents=True)
        (root / OUTSIDE / "evil.py").write_text("print('x')\n")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "unauthorized commit")
        validate(root, base, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c04():
    root, base = fresh_repo()
    try:
        (root / OUTSIDE).mkdir(parents=True)
        (root / OUTSIDE / "staged-only.py").write_text("s\n")
        git(root, "add", "-A")
        # staged ONLY — never committed
        validate(root, base, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c05():
    root, base = fresh_repo()
    try:
        (root / "tracked-outside.txt").write_text("v1\n")
        git(root, "add", "-A"); git(root, "commit", "-qm", "tracked outside at base+")
        base2 = git(root, "rev-parse", "HEAD").strip()
        (root / "tracked-outside.txt").write_text("v2 MODIFIED\n")  # unstaged modification
        validate(root, base2, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c06():
    root, base = fresh_repo()
    try:
        (root / OUTSIDE).mkdir(parents=True)
        (root / OUTSIDE / "untracked-drop.txt").write_text("u\n")  # untracked, never added
        validate(root, base, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c07():
    root, base = fresh_repo()
    try:
        (root / "outside-src.txt").write_text("src\n")
        git(root, "add", "-A"); git(root, "commit", "-qm", "outside file")
        base2 = git(root, "rev-parse", "HEAD").strip()
        (root / LANE.rstrip("/")).mkdir(parents=True, exist_ok=True)
        git(root, "mv", "outside-src.txt", f"{LANE}moved-in.txt")
        git(root, "commit", "-qm", "rename outside->lane")
        validate(root, base2, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c08():
    root, base = fresh_repo()
    try:
        write_lane(root, "inside-src.txt")
        git(root, "add", "-A"); git(root, "commit", "-qm", "lane file")
        base2 = git(root, "rev-parse", "HEAD").strip()
        git(root, "mv", f"{LANE}inside-src.txt", "moved-out.txt")
        git(root, "commit", "-qm", "rename lane->outside")
        validate(root, base2, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c10():
    # (a) untracked symlink inside lane
    root, base = fresh_repo()
    try:
        (root / LANE).mkdir(parents=True, exist_ok=True)
        os.symlink("../seed.txt", root / LANE / "link.txt")
        validate(root, base, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c10b():
    # (b) committed symlink inside lane (mode 120000)
    root, base = fresh_repo()
    try:
        write_lane(root, "target.txt")
        os.symlink("target.txt", root / LANE / "link.txt")
        git(root, "add", "-A"); git(root, "commit", "-qm", "symlink commit")
        validate(root, base, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c11():
    root, base = fresh_repo()
    try:
        p = write_lane(root, "script.sh", "#!/bin/sh\necho hi\n")
        git(root, "add", "-A"); git(root, "commit", "-qm", "lane script 644")
        base2 = git(root, "rev-parse", "HEAD").strip()
        os.chmod(p, 0o755)
        git(root, "add", "-A"); git(root, "commit", "-qm", "mode change")
        validate(root, base2, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c12():
    root, base = fresh_repo()
    try:
        nested = Path(tempfile.mkdtemp(prefix="a4-nested-", dir=str(root.parent)))
        git(nested, "init", "-q", "-b", "main")
        (nested / "n.txt").write_text("n\n")
        git(nested, "add", "-A"); git(nested, "commit", "-qm", "nested")
        nsha = git(nested, "rev-parse", "HEAD").strip()
        (root / "lane").mkdir(exist_ok=True)
        git(root, "update-index", "--add", "--cacheinfo", f"160000,{nsha},lane/submodule-gitlink")
        git(root, "commit", "-qm", "gitlink commit")
        validate(root, base, LANE, branch="main")
        shutil.rmtree(nested, ignore_errors=True)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c13a():
    # corrupt the git index: `git diff --cached` (a required enumeration command)
    # must fail CLOSED with GIT_COMMAND_FAILED, never as an empty clean result
    root, base = fresh_repo()
    try:
        write_lane(root, "doc.md")
        git(root, "add", "-A"); git(root, "commit", "-qm", "lane doc")
        (root / ".git" / "index").write_bytes(b"\x00corrupt-index\xff" * 4)
        validate(root, base, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c13b():
    # corrupted HEAD symref: branch-identity enforcement must reject fail-closed
    root, base = fresh_repo()
    try:
        write_lane(root, "doc.md")
        git(root, "add", "-A"); git(root, "commit", "-qm", "lane doc")
        (root / ".git" / "HEAD").write_text("ref: refs/heads/definitely-missing\n")
        validate(root, base, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c13c():
    # unit-level: run_git() with a failing git invocation (invalid ref range)
    from git_ownership import run_git
    root, _ = fresh_repo()
    try:
        run_git(root, ["diff", "--no-renames", "--name-only", "-z", "deadbeefdeadbeef...HEAD"])
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c14():
    root, base = fresh_repo()
    try:
        git(root, "remote", "add", "origin", "/tmp/some-local-dummy.git")
        validate(root, base, LANE, branch="main",
                 origin_url="https://github.com/example/NOT-this-repo.git")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c15():
    root, base = fresh_repo()
    try:
        git(root, "checkout", "-qb", "unauthorized-branch")
        validate(root, base, LANE, branch="authorized-branch")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c16():
    # (a) baseline missing entirely
    root, _ = fresh_repo()
    try:
        validate(root, "0123456789abcdef0123456789abcdef01234567", LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c16b():
    # (b) baseline exists but is NOT an ancestor of HEAD (orphan commit)
    root, base = fresh_repo()
    try:
        p = subprocess.run(["git", "-C", str(root), "commit-tree",
                            git(root, "rev-parse", "HEAD^{tree}").strip(),
                            "-m", "orphan"], capture_output=True, env=ENV)
        assert p.returncode == 0, p.stderr.decode()[:200]
        orphan = p.stdout.decode().strip()
        validate(root, orphan, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c17():
    empty = Path(tempfile.mkdtemp(prefix="a4-notrepo-"))
    try:
        validate(empty, "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d", LANE)
    finally:
        shutil.rmtree(empty, ignore_errors=True)


def c18():
    root, base = fresh_repo()
    try:
        write_lane(root, "doc.md")
        git(root, "add", "-A"); git(root, "commit", "-qm", "lane doc")
        validate(root, base, LANE, branch="main",
                 expected_head="f" * 40)
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------- F02 entry-path controls ----------------

def c19():
    # (a) deep non-repo tree: discovery walks up and terminates with
    # REPO_NOT_FOUND; (b) filesystem-root invocation terminates immediately
    # (it cannot loop at /). Both asserted internally; registered as a
    # pass-style control (any misbehavior raises AssertionError).
    from git_ownership import discover_repo_root
    deep = Path(tempfile.mkdtemp(prefix="a4-deep-"))
    try:
        cur = deep
        for i in range(40):
            cur = cur / f"d{i}"
        cur.mkdir(parents=True)
        try:
            discover_repo_root(cur)
            raise AssertionError("discovery WRONGLY succeeded on a deep non-repo tree")
        except OwnershipError as exc:
            assert exc.signature == SIG_REPO_NOT_FOUND, f"wrong signature: {exc.signature}"
        try:
            discover_repo_root(Path("/"))
            raise AssertionError("discovery WRONGLY succeeded at the filesystem root")
        except OwnershipError as exc:
            assert exc.signature == SIG_REPO_NOT_FOUND, f"wrong signature: {exc.signature}"
    finally:
        shutil.rmtree(deep, ignore_errors=True)


def c20():
    # origin remote MISSING + require_origin=True -> fail closed
    root, base = fresh_repo()
    try:
        validate(root, base, LANE, branch="main", require_origin=True)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c20b():
    # origin remote PRESENT + require_origin=True -> accepted
    root, base = fresh_repo()
    try:
        git(root, "remote", "add", "origin", "https://example.invalid/a4-control.git")
        validate(root, base, LANE, branch="main", require_origin=True)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c21a():
    # detached HEAD + explicit branch pin -> BRANCH_MISMATCH
    root, base = fresh_repo()
    try:
        write_lane(root, "doc.md")
        git(root, "add", "-A"); git(root, "commit", "-qm", "lane doc")
        git(root, "checkout", "-q", "--detach")
        validate(root, base, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c21b():
    # C01/A4-FINAL-BOUNDED-PATCH (REVERSED EXPECTATION): a detached HEAD with
    # ONLY an expected-head pin is NOT sufficient detached authorization —
    # it must be rejected with BRANCH_MISMATCH. The earlier pass-expectation
    # documented the old pristine-clone pattern; detached mode now requires
    # explicit authorization + branch association (C21c/C21d cover those).
    root, base = fresh_repo()
    try:
        write_lane(root, "doc.md")
        git(root, "add", "-A"); git(root, "commit", "-qm", "lane doc")
        head = git(root, "rev-parse", "HEAD").strip()
        git(root, "checkout", "-q", "--detach")
        validate(root, base, LANE, expected_head=head)
        raise AssertionError("expected BRANCH_MISMATCH for expected-head-only detached mode")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c21c():
    # C01: the ONLY sanctioned detached path — explicit allow-detached
    # authorization + exact expected pin + verified association with the
    # authorized branch. Genuinely distinct detached state: HEAD is pinned
    # at a PREDECESSOR commit of the authorized branch (the branch tip has
    # moved on), so the branch history contains the pin.
    root, base = fresh_repo()
    try:
        write_lane(root, "x.txt")
        git(root, "add", "-A"); git(root, "commit", "-qm", "pinned predecessor")
        head = git(root, "rev-parse", "HEAD").strip()
        write_lane(root, "y.txt")
        git(root, "add", "-A"); git(root, "commit", "-qm", "branch tip ahead")
        git(root, "checkout", "--detach", "-q", head)
        validate(root, base, LANE, expected_head=head, allow_detached=True,
                 authorized_branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c21d():
    # C01: explicitly authorized detached HEAD with NO verifiable
    # authorized-branch association — the pinned commit is an ORPHAN (not
    # contained in any ref of the authorized branch). Association, not the
    # pin, is what remains to be proven.
    root, base = fresh_repo()
    try:
        write_lane(root, "x.txt")
        git(root, "add", "-A"); git(root, "commit", "-qm", "branch commit")
        # orphan commit: empty tree, no parents — unreachable from main
        empty_tree = subprocess.run(["git", "-C", str(root), "hash-object",
                                     "-t", "tree", "/dev/null"],
                                    capture_output=True, env=ENV).stdout.decode().strip()
        orphan = subprocess.run(["git", "-C", str(root), "commit-tree", "-m", "orphan",
                                 empty_tree],
                                capture_output=True, env=ENV).stdout.decode().strip()
        git(root, "checkout", "--detach", "-q", orphan)
        validate(root, base, LANE, expected_head=orphan, allow_detached=True,
                 authorized_branch="main")
        raise AssertionError("expected BRANCH_MISMATCH for unassociated detached HEAD")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c21e():
    # C01: explicitly authorized detached HEAD pinned AT the authorized
    # branch tip is NOT a distinct detached state — the branch ref sitting
    # at the same commit means HEAD could simply be on the branch. Rejected
    # as BRANCH_MISMATCH ("branch-tip checkout is not a distinct authorized
    # detached state").
    root, base = fresh_repo()
    try:
        write_lane(root, "x.txt")
        git(root, "add", "-A"); git(root, "commit", "-qm", "tip commit")
        head = git(root, "rev-parse", "HEAD").strip()
        git(root, "checkout", "--detach", "-q")  # detach AT the branch tip
        validate(root, base, LANE, expected_head=head, allow_detached=True,
                 authorized_branch="main")
        raise AssertionError("expected BRANCH_MISMATCH for branch-tip detached HEAD")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c25():
    # C01: approved-origin enforcement — a DIFFERENT repository identity
    # (the disposable repo re-pointed at another owner) fails closed even
    # though an origin remote IS present: presence-only is explicitly
    # insufficient.
    root, base = fresh_repo()
    try:
        write_lane(root, "x.txt")
        git(root, "add", "-A"); git(root, "commit", "-qm", "origin identity")
        git(root, "remote", "add", "origin",
            "https://github.com/someone-else/OtherRepo.git")
        validate(root, base, LANE, branch="main",
                 approved_origin="abdelrahmanmohamedhafez7-droid/Agrisence")
        raise AssertionError("expected ORIGIN_MISMATCH for a foreign repository")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c26():
    # C01: equivalent URL representations of the SAME approved repository
    # (ssh form actual vs https form approved) are recognized as equivalent
    # — normalized owner/repo identity, not raw string equality.
    root, base = fresh_repo()
    try:
        write_lane(root, "x.txt")
        git(root, "add", "-A"); git(root, "commit", "-qm", "equivalent forms")
        git(root, "remote", "add", "origin",
            "git@github.com:abdelrahmanmohamedhafez7-droid/Agrisence.git")
        validate(root, base, LANE, branch="main",
                 approved_origin="https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c27():
    # C01: an unrecognized origin representation fails closed (the validator
    # cannot prove repository identity, so it must not accept it).
    root, base = fresh_repo()
    try:
        write_lane(root, "x.txt")
        git(root, "add", "-A"); git(root, "commit", "-qm", "weird origin")
        git(root, "remote", "add", "origin", "/srv/local/mirror.git")
        validate(root, base, LANE, branch="main",
                 approved_origin="abdelrahmanmohamedhafez7-droid/Agrisence")
        raise AssertionError("expected ORIGIN_MISMATCH for an unrecognized origin form")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c28():
    # C01 unit probe: resolved containment is judged against the AUTHORIZED
    # LANE ROOT, not merely the repository root. A symlink inside the lane
    # resolving to an in-repo-but-OUTSIDE-lane location is OUTSIDE under the
    # lane-root rule (rejected) although the OLD repo-root rule would have
    # considered it contained — this is exactly the semantic the C01 fix
    # introduces. The integration-level rejection of such swaps is covered
    # by C23a/C23b against the real validator.
    from git_ownership import _resolves_outside
    with tempfile.TemporaryDirectory(prefix="a4-c28-") as td:
        root = Path(td)
        lane = root / "lane"; other = root / "other"
        lane.mkdir(); other.mkdir()
        target = other / "t.txt"; target.write_text("x")
        link = lane / "l.txt"; link.symlink_to("../other/t.txt")
        assert _resolves_outside(lane, link), \
            "in-repo-outside-lane resolution must be OUTSIDE the lane root"
        assert not _resolves_outside(root, link), \
            "same path IS inside the repo root (old rule would allow it)"
        inside = lane / "ok.txt"; inside.write_text("x")
        assert not _resolves_outside(lane, inside), "contained path must pass"
        outside = root / "z.txt"; outside.write_text("x")
        assert _resolves_outside(lane, outside), "repo-root file is outside lane root"


def c22a():
    # staged-only mode transition: committed 100644 -> index 100755 (never
    # committed) -> MODE_ANOMALY [staged] (HEAD-vs-index comparison)
    root, base = fresh_repo()
    try:
        p = write_lane(root, "tool.sh", "#!/bin/sh\n")
        git(root, "add", "-A"); git(root, "commit", "-qm", "tool 644")
        os.chmod(p, 0o755)
        git(root, "add", "-A")  # staged ONLY
        validate(root, base, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c22b():
    # unstaged worktree mode transition: index 100644 vs lstat 100755
    # (chmod without staging) -> MODE_ANOMALY
    root, base = fresh_repo()
    try:
        p = write_lane(root, "tool.sh", "#!/bin/sh\n")
        git(root, "add", "-A"); git(root, "commit", "-qm", "tool 644")
        base2 = git(root, "rev-parse", "HEAD").strip()
        os.chmod(p, 0o755)  # worktree-only change, index untouched
        validate(root, base2, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c23a():
    # containment: a tracked lane file REPLACED IN PLACE by a symlink whose
    # target is outside the repo (worktree typechange 'T'). The index mode
    # still looks regular (100644), so only the worktree lstat catches it.
    root, base = fresh_repo()
    outside_target = Path(tempfile.mkdtemp(prefix="a4-outside-target-")) / "secret.txt"
    try:
        p = write_lane(root, "f.txt", "payload\n")
        git(root, "add", "-A"); git(root, "commit", "-qm", "tracked file")
        outside_target.write_text("outside target\n")
        p.unlink()
        os.symlink(str(outside_target), p)
        validate(root, base, LANE, branch="main")
    finally:
        shutil.rmtree(outside_target.parent, ignore_errors=True)
        shutil.rmtree(root, ignore_errors=True)


def c23b():
    # containment: tracked directory replaced by an escaping symlink
    # (directory swap). The deletion side (lane/sub/file.txt) is inside the
    # lane, but its resolution now lands OUTSIDE the repo root through the
    # escaping intermediate symlink -> UNSAFE_PATH_RESOLUTION (first causal
    # signature); the untracked symlink side additionally raises
    # SYMLINK_UNAUTHORIZED. Never a silent pass either way.
    root, base = fresh_repo()
    outside_dir = Path(tempfile.mkdtemp(prefix="a4-outside-dir-"))
    try:
        (root / LANE / "sub").mkdir(parents=True)
        (root / LANE / "sub" / "file.txt").write_text("payload\n")
        git(root, "add", "-A"); git(root, "commit", "-qm", "nested tracked file")
        base2 = git(root, "rev-parse", "HEAD").strip()
        (outside_dir / "file.txt").write_text("outside\n")
        shutil.rmtree(root / LANE / "sub")
        os.symlink(str(outside_dir), root / LANE / "sub")
        validate(root, base2, LANE, branch="main")
    finally:
        shutil.rmtree(outside_dir, ignore_errors=True)
        shutil.rmtree(root, ignore_errors=True)


def c23c():
    # containment logic unit probe: _resolves_outside() distinguishes escape
    # from containment without a contrived filesystem
    from git_ownership import _resolves_outside
    repo = Path(tempfile.mkdtemp(prefix="a4-contain-"))
    try:
        assert not _resolves_outside(repo, repo / "lane" / "f.txt"), \
            "contained path WRONGLY reported as escaping"
        assert _resolves_outside(repo, Path(tempfile.gettempdir()) / "definitely-outside" / "f.txt"), \
            "escaping path WRONGLY reported as contained"
    finally:
        shutil.rmtree(repo, ignore_errors=True)


def c24():
    # NUL-safety: a filename containing a real NEWLINE is enumerated exactly
    # (once, intact) by the authoritative enumeration — the old splitlines()-
    # based runner enumeration would have split it in two.
    from git_ownership import enumerate_changes
    root, base = fresh_repo()
    try:
        weird = LANE + "we\nird.txt"
        (root / LANE).mkdir(parents=True, exist_ok=True)
        (root / LANE / "we\nird.txt").write_text("newline name\n")
        git(root, "add", "-A"); git(root, "commit", "-qm", "newline filename")
        ch = enumerate_changes(root, base)
        assert weird in ch["committed"], \
            f"newline filename missing from NUL enumeration: {ch['committed']!r}"
        assert ch["committed"].count(weird) == 1, "newline filename enumerated more than once"
        validate(root, base, LANE, branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)




# ---------------- A5-CP01 delta-boundary controls ----------------

A5_KW = dict(a5_start=None, a5_lane_prefix=None, a5_exact_paths=None,
             a5_delta_prefixes=None, a5_delta_exact=None)


def a5_repo() -> tuple[Path, str, str]:
    """Disposable repo: base -> inherited lane work + A5 start commit."""
    root, base = fresh_repo()
    write_lane(root, "inherited/legacy.md", "inherited A4 content\n")
    (root / LANE / "manifest.json").write_text("{\"v\": 1}\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "inherited lane work")
    a5_start = git(root, "rev-parse", "HEAD").strip()
    return root, base, a5_start


def a5kw(a5_start: str) -> dict:
    return dict(a5_start=a5_start, a5_lane_prefix=A5_EVIDENCE,
                a5_exact_paths=(A5_EXACT,),
                a5_delta_prefixes=(A5_PREFIX, A5_EVIDENCE), a5_delta_exact=(A5_EXACT,))


def c29():
    root, base, a5 = a5_repo()
    try:
        (root / A5_PREFIX).mkdir(parents=True, exist_ok=True)
        (root / A5_PREFIX / "record.md").write_text("new A5 record\n")
        (root / A5_EVIDENCE).mkdir(parents=True, exist_ok=True)
        (root / A5_EVIDENCE / "entry.txt").write_text("entry evidence\n")
        git(root, "add", "-A"); git(root, "commit", "-qm", "authorized A5 additions")
        validate(root, base, LANE, branch="main", **a5kw(a5))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c29b():
    root, base, a5 = a5_repo()
    try:
        (root / A5_EXACT).write_text("{\"v\": 2, \"reconciled\": true}\n")
        git(root, "add", "-A"); git(root, "commit", "-qm", "authorized manifest reconciliation")
        validate(root, base, LANE, branch="main", **a5kw(a5))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c30():
    root, base, a5 = a5_repo()
    try:
        write_lane(root, "inherited/legacy.md", "MUTATED after the A5 start\n")
        git(root, "add", "-A"); git(root, "commit", "-qm", "unauthorized inherited rewrite")
        validate(root, base, LANE, branch="main", **a5kw(a5))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c31():
    root, base, a5 = a5_repo()
    try:
        (root / "backend").mkdir(parents=True, exist_ok=True)
        (root / "backend" / "app.py").write_text("print('backend change')\n")
        git(root, "add", "-A"); git(root, "commit", "-qm", "unauthorized backend change")
        validate(root, base, LANE, branch="main", **a5kw(a5))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c32():
    root, base, a5 = a5_repo()
    try:
        (root / OUTSIDE_PREFIX).mkdir(parents=True, exist_ok=True)
        (root / OUTSIDE_PREFIX / "lane-file.json").write_text("{}\n")
        git(root, "add", "-A"); git(root, "commit", "-qm", "unauthorized other-lane change")
        validate(root, base, LANE, branch="main", **a5kw(a5))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c33():
    root, base, a5 = a5_repo()
    try:
        write_lane(root, "inherited/staged-out.txt", "staged only\n")
        git(root, "add", "-A")
        validate(root, base, LANE, branch="main", **a5kw(a5))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c34():
    root, base, a5 = a5_repo()
    try:
        write_lane(root, "inherited/legacy.md", "worktree-only mutation\n")
        validate(root, base, LANE, branch="main", **a5kw(a5))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c35():
    root, base, a5 = a5_repo()
    try:
        write_lane(root, "inherited/untracked-out.txt", "untracked\n")
        validate(root, base, LANE, branch="main", **a5kw(a5))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c36():
    root, base, a5 = a5_repo()
    try:
        validate(root, base, LANE, branch="main", **a5kw("f" * 40))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c37():
    root, base, a5 = a5_repo()
    try:
        # orphan commit: a real object that is NOT an ancestor of HEAD
        tree = git(root, "rev-parse", "HEAD^{tree}").strip()
        orphan = git(root, "commit-tree", tree, "-m", "orphan").strip()
        validate(root, base, LANE, branch="main", **a5kw(orphan))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c38():
    root, base, a5 = a5_repo()
    try:
        # pre-A5-start inherited content that the A5 delta policy does NOT list
        # is legitimately inherited history — the delta boundary never rewrites it
        validate(root, base, LANE, branch="main", **a5kw(a5))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c39():
    root, base, a5 = a5_repo()
    try:
        (root / OUTSIDE).mkdir(parents=True, exist_ok=True)
        (root / OUTSIDE / "old.py").write_text("pre-A5-start unauthorized\n")
        git(root, "-C", str(root), "add", "-A")
        git(root, "commit", "-qm", "historical unauthorized path")
        # the A5 start is now BEHIND a commit carrying an out-of-lane path, so
        # the historical surface must still reject it
        validate(root, base, LANE, branch="main", **a5kw(a5))
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------- A5-CP01-R1 (R03) attached-branch controls ----------------

def _r1_repo(branch: str = "main"):
    """Disposable repository with a valid baseline and a controllable branch."""
    root, base = fresh_repo()
    return root, base


def c40():
    root, base = fresh_repo()
    try:
        git(root, "checkout", "-q", "-b", "unauthorized-attached")
        validate(root, base, LANE, branch_choices=("main",), expected_head=None,
                 allow_detached=True, authorized_branch="main")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c41():
    root, base = fresh_repo()
    try:
        git(root, "checkout", "-q", "-b", "unauthorized-attached")
        validate(root, base, LANE, branch_choices=("main",), allow_detached=False)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c42():
    root, base = fresh_repo()
    try:
        validate(root, base, LANE, branch_choices=("main",), allow_detached=True,
                 authorized_branch="main", expected_head=None)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def c43():
    """A symbolic HEAD pointing at a non-branch reference is malformed state:
    it must fail closed and must NEVER be treated as detached authorization."""
    root, base = fresh_repo()
    try:
        h = git(root, "rev-parse", "HEAD").strip()
        # point HEAD at a tag ref instead of refs/heads/*
        git(root, "tag", "-f", "notabranch", h)
        (root / ".git" / "HEAD").write_text(f"ref: refs/tags/notabranch\n")
        validate(root, base, LANE, branch_choices=("main",), allow_detached=True,
                 authorized_branch="main", expected_head=h)
    finally:
        shutil.rmtree(root, ignore_errors=True)


OUTSIDE_PREFIX = "other-lane/"


def main() -> int:
    controls = [
        ("C01 clean authorized repository state passes", c01, None),
        ("C02 valid lane-local committed additions pass", c02, None),
        ("C03 unauthorized committed change fails", c03, SIG_PATH_OUTSIDE_LANE),
        ("C04 unauthorized staged-only change fails", c04, SIG_PATH_OUTSIDE_LANE),
        ("C05 unauthorized unstaged change fails", c05, SIG_PATH_OUTSIDE_LANE),
        ("C06 unauthorized untracked file fails", c06, SIG_PATH_OUTSIDE_LANE),
        ("C07 rename outside->lane fails", c07, SIG_PATH_OUTSIDE_LANE),
        ("C08 rename lane->outside fails", c08, SIG_PATH_OUTSIDE_LANE),
        ("C09 unusual filenames handled (in C02)", None, None),
        ("C10a untracked symlink fails", c10, SIG_SYMLINK_UNAUTHORIZED),
        ("C10b committed symlink fails", c10b, SIG_SYMLINK_UNAUTHORIZED),
        ("C11 file-mode anomaly fails", c11, SIG_MODE_ANOMALY),
        ("C12 gitlink/submodule change fails", c12, SIG_GITLINK_UNAUTHORIZED),
        ("C13a corrupt index fails closed (git command failure)", c13a, SIG_GIT_COMMAND_FAILED),
        ("C13b corrupted HEAD fails closed (branch enforcement)", c13b, SIG_ATTACHED_BRANCH_UNAUTHORIZED),
        ("C13c run_git invalid-ref fails closed", c13c, SIG_GIT_COMMAND_FAILED),
        ("C14 wrong repository identity fails", c14, SIG_ORIGIN_MISMATCH),
        # R1 (R03): an unauthorized ATTACHED branch carries the attached-specific
        # signature; BRANCH_MISMATCH remains the detached/comparison signature
        ("C15 wrong execution branch fails", c15, SIG_ATTACHED_BRANCH_UNAUTHORIZED),
        ("C16a missing baseline fails", c16, SIG_BASELINE_MISSING),
        ("C16b non-ancestor baseline fails", c16b, SIG_BASELINE_NOT_ANCESTOR),
        ("C17 non-repository invocation fails", c17, SIG_REPO_NOT_FOUND),
        ("C18 expected-head mismatch fails", c18, SIG_EXPECTED_HEAD_MISMATCH),
        ("C19 deep non-repo + fs-root discovery terminates safely", c19, None),
        ("C20 missing origin remote fails closed (require_origin)", c20, SIG_ORIGIN_MISMATCH),
        ("C20b present origin remote + require_origin passes", c20b, None),
        ("C21a detached HEAD + branch pin fails", c21a, SIG_BRANCH_MISMATCH),
        ("C21b detached HEAD + expected-head pin ALONE fails (C01 reversal)", c21b, SIG_BRANCH_MISMATCH),
        ("C21c explicitly authorized detached HEAD + branch association passes", c21c, None),
        ("C21d authorized detached HEAD without branch association fails", c21d, SIG_BRANCH_MISMATCH),
        ("C21e branch-tip detached HEAD rejected (not a distinct state)", c21e, SIG_BRANCH_MISMATCH),
        ("C25 approved-origin enforcement rejects a foreign repository", c25, SIG_ORIGIN_MISMATCH),
        ("C26 equivalent origin URL representations recognized", c26, None),
        ("C27 unrecognized origin representation fails closed", c27, SIG_ORIGIN_MISMATCH),
        ("C28 lane-root resolved containment (unit probe: lane vs repo rule)", c28, None),
        ("C22a staged mode transition fails", c22a, SIG_MODE_ANOMALY),
        ("C22b unstaged worktree mode transition fails", c22b, SIG_MODE_ANOMALY),
        ("C23a tracked-file-to-symlink typechange fails (containment)", c23a, SIG_SYMLINK_UNAUTHORIZED),
        ("C23b directory-to-symlink swap fails closed (containment)", c23b, SIG_UNSAFE_PATH_RESOLUTION),
        ("C23c containment resolution logic unit probe", c23c, None),
        ("C24 newline filename NUL-enumeration exact", c24, None),
        # A5-CP01 delta boundary (inherited baseline + lane stay in force)
        ("C29 newly authorized A5 location after the A5 start passes", c29, None),
        ("C29b the single permitted inherited-file reconciliation passes", c29b, None),
        ("C30 inherited lane file modified after the A5 start fails", c30, SIG_PATH_OUTSIDE_DELTA),
        ("C31 unauthorized backend path after the A5 start fails",
         c31, (SIG_PATH_OUTSIDE_DELTA, SIG_PATH_OUTSIDE_LANE)),
        ("C32 unauthorized other-lane path after the A5 start fails",
         c32, (SIG_PATH_OUTSIDE_DELTA, SIG_PATH_OUTSIDE_LANE)),
        ("C33 staged out-of-scope path after the A5 start fails", c33, SIG_PATH_OUTSIDE_DELTA),
        ("C34 unstaged out-of-scope path after the A5 start fails", c34, SIG_PATH_OUTSIDE_DELTA),
        ("C35 untracked out-of-scope path after the A5 start fails", c35, SIG_PATH_OUTSIDE_DELTA),
        ("C36 missing A5 start commit fails closed", c36, SIG_DELTA_BASE_MISSING),
        ("C37 non-ancestor A5 start fails closed", c37, SIG_DELTA_BASE_NOT_ANCESTOR),
        ("C38 inherited pre-A5-start content outside the delta policy passes", c38, None),
        ("C39 out-of-lane path outside the A5 delta still caught historically", c39, SIG_PATH_OUTSIDE_LANE),
        # A5-CP01-R1 (R03) attached-branch enforcement
        ("C40 unauthorized attached branch + allow_detached fails", c40, SIG_ATTACHED_BRANCH_UNAUTHORIZED),
        ("C41 unauthorized attached branch without the flag fails", c41, SIG_ATTACHED_BRANCH_UNAUTHORIZED),
        ("C42 authorized attached branch with allow_detached passes", c42, None),
        ("C43 malformed symbolic HEAD is never detached authorization", c43, SIG_GIT_COMMAND_FAILED),
    ]
    for name, fn, sig in controls:
        if fn is None:  # C09 is exercised inside C02 (dash/space/UTF-8 names)
            RESULTS.append(("PASS", name, "covered by C02 filenames"))
            continue
        if sig is None:
            expect_pass(name, fn)
        elif isinstance(sig, tuple):
            expect_detail(name, sig[1], sig[0], fn)
        else:
            expect(name, sig, fn)
    fails = [r for r in RESULTS if r[0] == "FAIL"]
    for status, name, detail in RESULTS:
        print(f"[{status}] {name} — {detail}")
    print(f"\nownership controls: passed={len(RESULTS)-len(fails)} failed={len(fails)} total={len(RESULTS)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
