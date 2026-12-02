#!/usr/bin/env python3
"""A4-FINAL-BOUNDED-PATCH C01 primary-entry causal controls.

These controls invoke the ACTUAL primary runner entry point
(conformance/run_all_checks.py — NOT helpers, NOT re-implementations)
against a disposable isolated checkout created from the lane's repository,
and prove:

  * the entry-point ownership gate fails CLOSED before any acceptance suite
    runs (no suite result line and no run tally ever appears in the output);
  * each mandated rejection carries its causal signature:
      E01 non-repository invocation        -> REPO_NOT_FOUND (bounded termination)
      E02 wrong origin repository          -> ORIGIN_MISMATCH
      E03 wrong execution branch           -> BRANCH_MISMATCH
      E04 unauthorized detached HEAD       -> BRANCH_MISMATCH (expected-head
          alone is NOT sufficient detached authorization)
      E05 authorized detached HEAD with no verifiable authorized-branch
          association (orphan pin)         -> BRANCH_MISMATCH
      E06 staged-only out-of-lane change   -> PATH_OUTSIDE_LANE [staged]
      E07 in-repo but out-of-lane untracked file (lane-relative containment,
          NOT repo-root containment)       -> PATH_OUTSIDE_LANE [untracked]
      E08 STRICT without an exact --expected-head candidate pin
                                            -> STRICT_EXPECTED_HEAD_PIN_REQUIRED
      E11 --expected-head mismatch         -> EXPECTED_HEAD_MISMATCH
  * the gate PASSES for a legitimate identity:
      E09 clean authorized checkout (--preflight-only)   -> gate PASS, exit 0
      E10 explicitly authorized detached HEAD pinned at a verified ancestor
          of the authorized branch (--preflight-only)    -> gate PASS, exit 0
  * full mode additionally proves the suites DO run for a legitimate identity:
      E12 clean authorized checkout, full runner (non-strict) -> suites execute

The disposable checkout is a local --shared clone (no object copying, no
network); its origin URL is set to the approved project identity as a plain
string (no fetch/push is ever performed). The real protected checkout is
never mutated: every control operates inside the system temp directory.

A control that fails for an unrelated reason is NOT a valid pass: each
control asserts the exact causal signature AND the absence of any suite
execution evidence.

Run: python3 check_primary_entry_controls.py [--quick] <a4_dir>
     --quick = precondition-failure + preflight-only controls (no full-suite
               E12); this is the mode the runner's P17 suite invokes, so no
               nested suite execution is possible.
Exit: 0 = all controls behave as required; 1 = any control misbehaves.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_ownership import discover_repo_root, OwnershipError  # noqa: E402

RESULTS: list[tuple[str, str, str]] = []

APPROVED_ORIGIN_URL = "https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git"
AUTHORIZED_BRANCH = "arena/ab4efc72-agrisence"
BASELINE = "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"
GIT_ENV = {**os.environ,
           "GIT_AUTHOR_NAME": "A4-Entry-Control", "GIT_AUTHOR_EMAIL": "ctl@a4.invalid",
           "GIT_COMMITTER_NAME": "A4-Entry-Control", "GIT_COMMITTER_EMAIL": "ctl@a4.invalid",
           "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}


def rec(status: str, name: str, detail: str) -> None:
    RESULTS.append((status, name, detail))
    print(f"[{status}] {name}" + (f" — {detail}" if detail else ""), flush=True)


def git(root: Path, *args: str, env: dict | None = None, allowed: tuple[int, ...] = (0,)) -> str:
    p = subprocess.run(["git", "-C", str(root)] + list(args), capture_output=True,
                       env=env or GIT_ENV, timeout=300)
    assert p.returncode in allowed, \
        f"git {args} exit {p.returncode}: {p.stderr.decode()[:200]}"
    return p.stdout.decode()


TMP_CWD: Path = Path.cwd()  # neutral, always-existing cwd for entry invocations


def run_entry(runner: Path, a4: Path, backend: Path, extra: list[str],
              timeout: int = 180, tmp_cwd: Path | None = None) -> tuple[int, str]:
    """Invoke the ACTUAL runner entry point and return (exit_code, output).
    The runner discovers the repository from the BACKEND path, never from
    the cwd — the cwd is kept neutral so a detached-empty worktree (orphan
    control) cannot break the invocation."""
    t0 = time.time()
    p = subprocess.run([sys.executable, str(runner), str(a4), str(backend)] + extra,
                       capture_output=True, text=True, timeout=timeout,
                       cwd=str(tmp_cwd or TMP_CWD))
    out = p.stdout + p.stderr
    elapsed = time.time() - t0
    print(f"    [entry] exit={p.returncode} {elapsed:.1f}s args={extra}", flush=True)
    return p.returncode, out


def expect_gate_failure(name: str, sig: str, code: int, out: str,
                        bounded_note: str = "") -> None:
    """A gate-failure control: the entry point must reject with the causal
    signature and NO acceptance suite may have executed (no suite result
    lines, no run tally)."""
    problems = []
    if code == 0:
        problems.append("entry WRONGLY SUCCEEDED (exit 0)")
    elif code != 2:
        problems.append(f"unexpected exit {code} (gate failures exit 2)")
    if sig not in out:
        problems.append(f"causal signature {sig!r} absent from output")
    if "run_all[" in out:
        problems.append("run tally present — acceptance suites EXECUTED after a failed prerequisite")
    if "[PASS] P1 " in out or "[FAIL] P1 " in out:
        problems.append("suite result lines present — acceptance suites EXECUTED")
    if bounded_note and not bounded_note_ok(out, bounded_note):
        problems.append(f"bounded-termination evidence {bounded_note!r} absent")
    if problems:
        rec("FAIL", name, "; ".join(problems) + f" | out tail: {out[-260:]!r}")
    else:
        rec("PASS", name, f"rejected with {sig}; no acceptance suite executed")


def bounded_note_ok(out: str, note: str) -> bool:
    return note in out


def main(argv: list[str]) -> int:
    quick = "--quick" in argv
    positional = [a for a in argv[1:] if not a.startswith("--")]
    if len(positional) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    a4 = Path(positional[0]).resolve()
    runner = a4 / "conformance" / "run_all_checks.py"
    if not runner.is_file():
        rec("FAIL", "harness", f"runner entry not found at {runner}")
        return 1
    repo_source = discover_repo_root(a4)  # the repository containing the lane
    lane_rel = a4.relative_to(repo_source)
    # backend = lane prefix minus the lane suffix (docs/M3/parallel/A4)
    backend_rel = Path(*lane_rel.parts[:-4])
    assert lane_rel.as_posix().endswith("docs/M3/parallel/A4"), lane_rel
    assert backend_rel.name == "AgriSense_Unified_Integration_V2", backend_rel

    tmp = Path(tempfile.mkdtemp(prefix="a4-entry-ctl-"))
    clone = tmp / "clone"
    try:
        # ---- disposable isolated checkout on the authorized branch ----
        git(repo_source, "clone", "--shared", "--quiet", "--branch", AUTHORIZED_BRANCH,
            str(repo_source), str(clone))
        git(clone, "remote", "set-url", "origin", APPROVED_ORIGIN_URL)
        head = git(clone, "rev-parse", "HEAD").strip()
        clone_a4 = clone / lane_rel
        clone_backend = clone / backend_rel
        status = git(clone, "status", "--porcelain").strip()
        if status:
            rec("FAIL", "harness clone cleanliness", f"clone not clean: {status[:200]}")
            return 1
        print(f"    [clone] {clone} @ {head[:12]} branch={AUTHORIZED_BRANCH}", flush=True)

        base_extra = ["--expected-branch", AUTHORIZED_BRANCH, "--expected-head", head]

        # E09 — positive gate pass (preflight-only; fast, no suite)
        code, out = run_entry(runner, clone_a4, clone_backend,
                              base_extra + ["--preflight-only"])
        if code == 0 and "PREFLIGHT OWNERSHIP PASS" in out and "run_all[" not in out:
            rec("PASS", "E09 clean authorized checkout passes the entry gate",
                "PREFLIGHT OWNERSHIP PASS; no suite executed (preflight-only)")
        else:
            rec("FAIL", "E09 clean authorized checkout passes the entry gate",
                f"exit={code}; out tail: {out[-260:]!r}")

        # E10 — explicitly authorized detached HEAD at a verified ancestor
        anc = git(clone, "rev-parse", "HEAD~1").strip()
        git(clone, "checkout", "--detach", "-q", anc)
        code, out = run_entry(runner, clone_a4, clone_backend,
                              ["--allow-detached-head", "--expected-head", anc,
                               "--preflight-only"])
        git(clone, "checkout", "-q", AUTHORIZED_BRANCH)
        if code == 0 and "PREFLIGHT OWNERSHIP PASS" in out:
            rec("PASS", "E10 authorized detached HEAD + branch association passes the gate",
                "explicit authorization + ancestor pin + association verified")
        else:
            rec("FAIL", "E10 authorized detached HEAD + branch association passes the gate",
                f"exit={code}; out tail: {out[-260:]!r}")

        # E11 — expected-head mismatch
        code, out = run_entry(runner, clone_a4, clone_backend,
                              ["--expected-branch", AUTHORIZED_BRANCH,
                               "--expected-head", BASELINE])
        expect_gate_failure("E11 expected-head mismatch rejected at entry",
                            "EXPECTED_HEAD_MISMATCH", code, out)

        # E08 — STRICT without an exact candidate pin
        code, out = run_entry(runner, clone_a4, clone_backend,
                              ["--expected-branch", AUTHORIZED_BRANCH, "--strict"])
        expect_gate_failure("E08 STRICT without exact candidate pin rejected",
                            "STRICT_EXPECTED_HEAD_PIN_REQUIRED", code, out)

        # E02 — wrong origin repository identity
        git(clone, "remote", "set-url", "origin",
            "https://github.com/someone-else/OtherRepo.git")
        code, out = run_entry(runner, clone_a4, clone_backend, base_extra)
        git(clone, "remote", "set-url", "origin", APPROVED_ORIGIN_URL)
        expect_gate_failure("E02 wrong origin repository rejected at entry",
                            "ORIGIN_MISMATCH", code, out)

        # E03 — wrong execution branch
        git(clone, "checkout", "-q", "-b", "not-authorized")
        code, out = run_entry(runner, clone_a4, clone_backend, ["--expected-head", head])
        git(clone, "checkout", "-q", AUTHORIZED_BRANCH)
        git(clone, "branch", "-D", "not-authorized")
        expect_gate_failure("E03 wrong execution branch rejected at entry",
                            "BRANCH_MISMATCH", code, out)

        # E04 — unauthorized detached HEAD (expected-head alone insufficient)
        git(clone, "checkout", "-q", "--detach")
        code, out = run_entry(runner, clone_a4, clone_backend, base_extra)
        git(clone, "checkout", "-q", AUTHORIZED_BRANCH)
        expect_gate_failure("E04 unauthorized detached HEAD rejected at entry",
                            "BRANCH_MISMATCH", code, out)

        # E05 — authorized detached HEAD, orphan pin, no branch association
        empty_tree = git(clone, "hash-object", "-t", "tree", "/dev/null").strip()
        orphan = git(clone, "commit-tree", "-m", "orphan", empty_tree).strip()
        git(clone, "checkout", "-q", "--detach", orphan)
        code, out = run_entry(runner, clone_a4, clone_backend,
                              ["--allow-detached-head", "--expected-head", orphan])
        git(clone, "checkout", "-q", "-f", AUTHORIZED_BRANCH)
        expect_gate_failure("E05 authorized detached HEAD without branch association rejected",
                            "BRANCH_MISMATCH", code, out)

        # E06 — staged-only out-of-lane violation
        (clone / "outside-staged.txt").write_text("tamper\n")
        git(clone, "add", "outside-staged.txt")
        code, out = run_entry(runner, clone_a4, clone_backend, base_extra)
        git(clone, "reset", "-q", "HEAD")
        (clone / "outside-staged.txt").unlink()
        expect_gate_failure("E06 staged-only out-of-lane violation rejected at entry",
                            "PATH_OUTSIDE_LANE", code, out)

        # E07 — in-repo but out-of-lane untracked file (lane-relative containment)
        (clone / "repo-outside-lane.txt").write_text("x\n")
        code, out = run_entry(runner, clone_a4, clone_backend, base_extra)
        (clone / "repo-outside-lane.txt").unlink()
        expect_gate_failure("E07 in-repo out-of-lane untracked file rejected (lane-relative containment)",
                            "PATH_OUTSIDE_LANE", code, out)

        # E01 — non-repository invocation: bounded termination, no suite
        nonrepo = tmp / "nonrepo" / "deep" / "dir"
        nonrepo.mkdir(parents=True)
        code, out = run_entry(runner, nonrepo / "a4", nonrepo, base_extra, timeout=120)
        expect_gate_failure("E01 non-repository invocation terminates bounded at entry",
                            "REPO_NOT_FOUND", code, out)

        # E12 — full mode only: legitimate identity actually runs the suites
        if not quick:
            status = git(clone, "status", "--porcelain").strip()
            if status:
                rec("FAIL", "E12 full-suite run for legitimate identity",
                    f"clone not clean before full run: {status[:200]}")
            else:
                code, out = run_entry(runner, clone_a4, clone_backend, base_extra, timeout=1800)
                if "PREFLIGHT OWNERSHIP PASS" in out and "run_all[" in out:
                    rec("PASS", "E12 full-suite run for legitimate identity",
                        "gate passed and acceptance suites executed (run tally present)")
                else:
                    rec("FAIL", "E12 full-suite run for legitimate identity",
                        f"exit={code}; gate/suite evidence missing; out tail: {out[-260:]!r}")
        else:
            print("    [quick] E12 full-suite positive control skipped (in-runner mode)",
                  flush=True)
    except OwnershipError as exc:
        rec("FAIL", "harness", f"git_ownership harness failure: {exc.signature}: {exc.detail}")
    except subprocess.TimeoutExpired:
        rec("FAIL", "harness", "an entry-point invocation timed out (bounded-termination violation?)")
    except AssertionError as exc:
        rec("FAIL", "harness", f"harness assertion: {exc}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    fails = [r for r in RESULTS if r[0] == "FAIL"]
    print(f"\nprimary-entry controls: passed={len(RESULTS) - len(fails)} "
          f"failed={len(fails)} total={len(RESULTS)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))