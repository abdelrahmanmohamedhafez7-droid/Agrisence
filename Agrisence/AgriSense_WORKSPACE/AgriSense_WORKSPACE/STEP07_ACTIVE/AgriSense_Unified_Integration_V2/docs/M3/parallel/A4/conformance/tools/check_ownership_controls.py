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
                           SIG_EXPECTED_HEAD_MISMATCH)

LANE = "lane/"          # fake lane prefix — disposable-repo test config only
OUTSIDE = "other/"      # unauthorized surface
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
        ("C13b corrupted HEAD fails closed (branch enforcement)", c13b, SIG_BRANCH_MISMATCH),
        ("C13c run_git invalid-ref fails closed", c13c, SIG_GIT_COMMAND_FAILED),
        ("C14 wrong repository identity fails", c14, SIG_ORIGIN_MISMATCH),
        ("C15 wrong execution branch fails", c15, SIG_BRANCH_MISMATCH),
        ("C16a missing baseline fails", c16, SIG_BASELINE_MISSING),
        ("C16b non-ancestor baseline fails", c16b, SIG_BASELINE_NOT_ANCESTOR),
        ("C17 non-repository invocation fails", c17, SIG_REPO_NOT_FOUND),
        ("C18 expected-head mismatch fails", c18, SIG_EXPECTED_HEAD_MISMATCH),
    ]
    for name, fn, sig in controls:
        if fn is None:  # C09 is exercised inside C02 (dash/space/UTF-8 names)
            RESULTS.append(("PASS", name, "covered by C02 filenames"))
            continue
        if sig is None:
            expect_pass(name, fn)
        else:
            expect(name, sig, fn)
    fails = [r for r in RESULTS if r[0] == "FAIL"]
    for status, name, detail in RESULTS:
        print(f"[{status}] {name} — {detail}")
    print(f"\nownership controls: passed={len(RESULTS)-len(fails)} failed={len(fails)} total={len(RESULTS)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
