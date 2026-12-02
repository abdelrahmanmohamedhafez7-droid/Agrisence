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
      E03 wrong execution branch           -> ATTACHED_BRANCH_UNAUTHORIZED (R1: an
          attached branch is always canonically enforced; BRANCH_MISMATCH remains
          for detached and comparison mismatches)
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
  * A5-CP01-R1 (R03): attached branches are ALWAYS canonically enforced —
      R03-NC01 attached + --allow-detached-head   -> ATTACHED_BRANCH_UNAUTHORIZED
      R03-NC02 attached, no flag                   -> ATTACHED_BRANCH_UNAUTHORIZED
      R03-POS01 canonical attached                 -> gate PASS
      R03-POS02 canonical attached + flag          -> gate PASS (flag never exempts)
      R03-NC03 invalid --expected-branch value     -> BRANCH_MISMATCH
      R03-NC04 historical session branch name      -> ATTACHED_BRANCH_UNAUTHORIZED
  * A5-CP01-R1 (R02): the control repository is built from LOCAL objects at the
    exact candidate commit with the canonical branch established inside it; no
    historical arena/* session ref is ever required or consulted.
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
# A5-CP01-R1 (R02): the sole AUTHORIZED execution branch. The disposable
# control repository is built from LOCAL Git objects and the exact executable
# candidate commit, and the canonical branch is established INSIDE it. No
# ephemeral arena/* session ref is ever consulted, so these controls reproduce
# from an ordinary canonical checkout.
AUTHORIZED_BRANCH = "parallel/a5-offline-tooling"
# the historical Arena session identity may appear ONLY as a rejection probe —
# never as an execution prerequisite or an approved alias (R02)
HISTORICAL_SESSION_BRANCH = "arena/922acee5-agrisence"
BASELINE = "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"
A5_START = "40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9"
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


def expect_gate_failure(name: str, sig, code: int, out: str,
                        bounded_note: str = "") -> None:
    """A gate-failure control: the entry point must reject with the causal
    signature and NO acceptance suite may have executed (no suite result
    lines, no run tally)."""
    problems = []
    if code == 0:
        problems.append("entry WRONGLY SUCCEEDED (exit 0)")
    elif code != 2:
        problems.append(f"unexpected exit {code} (gate failures exit 2)")
    sigs = sig if isinstance(sig, tuple) else (sig,)
    if not any(x in out for x in sigs):
        problems.append(f"causal signature {sigs!r} absent from output")
    if "run_all[" in out:
        problems.append("run tally present — acceptance suites EXECUTED after a failed prerequisite")
    if "[PASS] P1 " in out or "[FAIL] P1 " in out:
        problems.append("suite result lines present — acceptance suites EXECUTED")
    if bounded_note and not bounded_note_ok(out, bounded_note):
        problems.append(f"bounded-termination evidence {bounded_note!r} absent")
    if problems:
        rec("FAIL", name, "; ".join(problems) + f" | out tail: {out[-260:]!r}")
    else:
        got = next((x for x in sigs if x in out), sigs[0])
        rec("PASS", name, f"rejected with {got}; no acceptance suite executed")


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

    # A5-CP01: the verified local tooling root for the runner-level tooling
    # controls (never provisioned here; absent => those controls FAIL closed).
    tooling_root = os.environ.get("A5_TOOLING_ROOT")
    tmp = Path(tempfile.mkdtemp(prefix="a5-entry-ctl-"))
    clone = tmp / "clone"
    try:
        # ---- disposable isolated control repository (R02, local objects only) ----
        # 1. the exact executable candidate is resolved from the verified source
        #    checkout, never from a moving branch tip;
        # 2. the control repo is cloned from that checkout (local objects, no
        #    remote fetch) and moved to the candidate commit;
        # 3. the canonical branch is established INSIDE the control repo at the
        #    candidate commit;
        # 4. the historical session ref is neither required nor created — its
        #    absence is asserted before any control runs.
        candidate = git(repo_source, "rev-parse", "HEAD").strip()
        source_branch = git(repo_source, "symbolic-ref", "--short", "HEAD").strip()
        if source_branch != AUTHORIZED_BRANCH:
            raise AssertionError(
                f"R02: the control harness must run from the canonical checkout "
                f"{AUTHORIZED_BRANCH!r}, found {source_branch!r}")
        git(repo_source, "clone", "--shared", "--quiet", str(repo_source), str(clone))
        git(clone, "checkout", "-q", "--detach", candidate)
        git(clone, "checkout", "-q", "-B", AUTHORIZED_BRANCH, candidate)
        git(clone, "remote", "set-url", "origin", APPROVED_ORIGIN_URL)
        head = git(clone, "rev-parse", "HEAD").strip()
        if head != candidate:
            raise AssertionError(f"R02: control repo HEAD {head} != candidate {candidate}")
        refs = git(clone, "for-each-ref", "--format=%(refname)",
                   "refs/heads", "refs/remotes").split()
        if any(r.split("/")[-1] == HISTORICAL_SESSION_BRANCH or HISTORICAL_SESSION_BRANCH in r
               for r in refs):
            raise AssertionError("R02: the historical session ref leaked into the control repo")
        print(f"    [R02] control repo @ candidate {candidate[:12]} on {AUTHORIZED_BRANCH} "
              f"(local objects, no session ref)", flush=True)
        clone_a4 = clone / lane_rel
        clone_backend = clone / backend_rel
        status = git(clone, "status", "--porcelain").strip()
        if status:
            rec("FAIL", "harness clone cleanliness", f"clone not clean: {status[:200]}")
            return 1
        print(f"    [clone] {clone} @ {head[:12]} branch={AUTHORIZED_BRANCH}", flush=True)
        rec("PASS", "R02 canonical-checkout preparation (no historical session ref)",
            f"control repo built from local objects at candidate {head[:12]}; "
            f"{AUTHORIZED_BRANCH} established inside it; session ref absent")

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

        # E10 — explicitly authorized detached HEAD at a verified ancestor.
        # A5-CP01: the detached commit must still satisfy the A5 delta boundary
        # (the A5 start must remain an ancestor), so one AUTHORIZED A5 delta
        # commit is created first and the detached pin is the A5 start itself.
        probe_rel = lane_rel.parent / "A5" / "a5-detached-probe.txt"
        (clone / probe_rel).parent.mkdir(parents=True, exist_ok=True)
        (clone / probe_rel).write_text("authorized A5 delta commit\n")
        git(clone, "add", "-A"); git(clone, "commit", "-qm", "authorized A5 delta")
        anc = git(clone, "rev-parse", "HEAD~1").strip()
        git(clone, "checkout", "--detach", "-q", anc)
        code, out = run_entry(runner, clone_a4, clone_backend,
                              ["--allow-detached-head", "--expected-head", anc,
                               "--preflight-only"])
        git(clone, "checkout", "-q", "-f", AUTHORIZED_BRANCH)
        git(clone, "reset", "-q", "--hard", head)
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
        # R1: an unauthorized ATTACHED branch now carries the attached-specific
        # signature (R03); BRANCH_MISMATCH is retained for detached/comparison
        # mismatches, so both are accepted as the causal signature for this case
        expect_gate_failure("E03 wrong execution branch rejected at entry",
                            ("ATTACHED_BRANCH_UNAUTHORIZED", "BRANCH_MISMATCH"), code, out)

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
                            ("PATH_OUTSIDE_A5_DELTA [staged]", "PATH_OUTSIDE_LANE [staged]"), code, out)

        # E07 — in-repo but out-of-lane untracked file (lane-relative containment)
        (clone / "repo-outside-lane.txt").write_text("x\n")
        code, out = run_entry(runner, clone_a4, clone_backend, base_extra)
        (clone / "repo-outside-lane.txt").unlink()
        expect_gate_failure("E07 in-repo out-of-lane untracked file rejected (lane-relative containment)",
                            ("PATH_OUTSIDE_A5_DELTA [untracked]", "PATH_OUTSIDE_LANE [untracked]"), code, out)

        # E01 — non-repository invocation: bounded termination, no suite
        nonrepo = tmp / "nonrepo" / "deep" / "dir"
        nonrepo.mkdir(parents=True)
        code, out = run_entry(runner, nonrepo / "a4", nonrepo, base_extra, timeout=120)
        expect_gate_failure("E01 non-repository invocation terminates bounded at entry",
                            "REPO_NOT_FOUND", code, out)

        # ---- A5-CP01-R1 (R03) attached/detached identity controls ----
        # All unrelated prerequisites are genuinely valid in every case below
        # (approved origin, exact candidate HEAD, baseline + A5-start ancestry,
        # clean permitted path state, verified tooling). Only the branch
        # identity varies, so a rejection is causally attributable to it.
        def branch_case(name: str, want_sig: str | None, extra: list[str],
                        expect_exit_zero: bool, prep=None,
                        forbid_suite: bool = True) -> None:
            if prep is not None:
                prep()
            code, out = run_entry(runner, clone_a4, clone_backend, extra)
            problems = []
            if expect_exit_zero:
                if code != 0:
                    problems.append(f"expected a successful entry, got exit {code}")
                if "PREFLIGHT OWNERSHIP PASS" not in out:
                    problems.append("no PREFLIGHT OWNERSHIP PASS in output")
            else:
                if code == 0:
                    problems.append("entry WRONGLY SUCCEEDED (exit 0)")
                elif code != 2:
                    problems.append(f"unexpected exit {code} (gate failures exit 2)")
                if want_sig and want_sig not in out:
                    problems.append(f"causal signature {want_sig!r} absent")
            if forbid_suite and ("run_all[" in out or "[PASS] P1 " in out):
                problems.append("acceptance suites executed")
            if problems:
                rec("FAIL", name, "; ".join(problems) + f" | out tail: {out[-240:]!r}")
            else:
                rec("PASS", name,
                    ("entry PASS" if expect_exit_zero else f"rejected with {want_sig}")
                    + ("" if forbid_suite else " (suite dispatch permitted)"))

        def make_unauthorized_attached() -> None:
            git(clone, "checkout", "-q", "-B", "unauthorized-attached", head)

        def restore_canonical() -> None:
            git(clone, "checkout", "-q", "-f", AUTHORIZED_BRANCH)
            git(clone, "reset", "-q", "--hard", head)
            git(clone, "branch", "-q", "-D", "unauthorized-attached")

        tooling_extra = (["--tooling-root", str(Path(tooling_root))]
                         if tooling_root and Path(tooling_root).is_dir() else [])

        # R03-NC01: unauthorized ATTACHED branch + --allow-detached-head
        branch_case("R03-NC01 unauthorized attached branch WITH --allow-detached-head rejected",
                    "ATTACHED_BRANCH_UNAUTHORIZED",
                    ["--allow-detached-head", "--expected-head", head] + tooling_extra,
                    False, prep=make_unauthorized_attached)
        restore_canonical()
        # R03-NC02: same unauthorized attached branch WITHOUT the flag
        branch_case("R03-NC02 unauthorized attached branch WITHOUT the flag rejected",
                    "ATTACHED_BRANCH_UNAUTHORIZED",
                    ["--expected-head", head] + tooling_extra,
                    False, prep=make_unauthorized_attached)
        restore_canonical()
        # R03-POS01: canonical ATTACHED branch, valid conditions
        branch_case("R03-POS01 canonical attached branch passes the entry gate",
                    None, base_extra + ["--preflight-only"], True)
        # R03-POS02: canonical ATTACHED branch WITH the detached-mode flag — the
        # flag must not exempt the attached identity checks
        branch_case("R03-POS02 canonical attached branch with --allow-detached-head stays canonical",
                    None, base_extra + ["--allow-detached-head", "--preflight-only"], True)
        # R03-NC03: an explicitly supplied invalid --expected-branch is rejected
        branch_case("R03-NC03 invalid explicit --expected-branch value rejected",
                    "BRANCH_MISMATCH",
                    ["--expected-branch", "refs/heads/not-authorized",
                     "--expected-head", head, "--preflight-only"], False)
        # R03-NC04: the historical Arena session branch is not an approved alias
        # (proves the obsolete allowlist entry is really gone)
        def make_session_named() -> None:
            git(clone, "checkout", "-q", "-B", HISTORICAL_SESSION_BRANCH, head)

        branch_case("R03-NC04 historical Arena session branch is not an approved alias",
                    "ATTACHED_BRANCH_UNAUTHORIZED",
                    ["--allow-detached-head", "--expected-head", head] + tooling_extra,
                    False, prep=make_session_named)
        git(clone, "checkout", "-q", "-f", AUTHORIZED_BRANCH)
        git(clone, "reset", "-q", "--hard", head)
        git(clone, "branch", "-q", "-D", HISTORICAL_SESSION_BRANCH)

        # ---- A5-CP01 runner-level tooling controls (actual entry point) ----
        # Each case invokes the ACTUAL run_all_checks.py CLI as a subprocess and
        # proves the entry gate rejects BEFORE any acceptance suite runs.
        import shutil as _shutil

        def tooling_case(name: str, prepare, want_sig: str) -> None:
            if not tooling_root or not Path(tooling_root).is_dir():
                rec("FAIL", name, "A5_TOOLING_ROOT is not a verified local root (fail-closed)")
                return
            root = tmp / ("root-" + name.split()[0].lower())
            _shutil.copytree(tooling_root, root, symlinks=False)
            try:
                defect = prepare(root)
            except Exception as exc:
                rec("FAIL", name, f"control preparation failed: {exc}")
                return
            code, out = run_entry(runner, clone_a4, clone_backend,
                                  base_extra + ["--strict", "--tooling-root", str(root)])
            problems = []
            if code == 0:
                problems.append("entry WRONGLY SUCCEEDED (exit 0)")
            elif code != 2:
                problems.append(f"unexpected exit {code} (entry gate failures exit 2)")
            if want_sig not in out:
                problems.append(f"causal signature {want_sig!r} absent")
            if "run_all[" in out or "[PASS] P4a" in out or "[FAIL] P4a" in out:
                problems.append("P4/F01-boundary execution occurred against invalid tooling")
            if "run_f01_reference_checks" in out:
                problems.append("F01 dispatch occurred against invalid tooling")
            if problems:
                rec("FAIL", name, "; ".join(problems) + f" | out tail: {out[-260:]!r}")
            else:
                rec("PASS", name,
                    f"{defect} · entry exit={code} with {want_sig}; "
                    "no acceptance suite and no F01 dispatch")

        def prep_nc01(root: Path) -> str:
            man = root / "tooling-manifest.json"
            man.unlink()
            if man.exists():
                raise RuntimeError("injected defect absent: manifest still present")
            return "tooling manifest removed"

        def prep_nc02(root: Path) -> str:
            site = sorted((root / "venv" / "lib").glob("python*/site-packages"))
            if not site:
                raise RuntimeError("no site-packages in the disposable root")
            sp = site[0]
            for stale in list(sp.glob("rfc8785-*.dist-info")) + list(sp.glob("rfc8785-*.egg-info")):
                _shutil.rmtree(stale)
            for stale in sp.glob("__pycache__/rfc8785*"):
                stale.unlink()
            init = sp / "rfc8785" / "__init__.py"
            if not init.is_file():
                raise RuntimeError("installed rfc8785 package absent")
            init.write_text('__version__ = "9.9.9"\n', encoding="utf-8")
            return "installed rfc8785 identity replaced (manifest + canonicalizer intact)"

        def prep_positive(root: Path) -> str:
            return "unmodified verified copy"

        tooling_case("A5-E13 NC01 missing manifest rejected at the real entry gate",
                     prep_nc01, "TOOLING_MANIFEST_MISSING")
        tooling_case("A5-E14 NC02 installed RFC8785 mismatch rejected at the real entry gate",
                     prep_nc02, "TOOLING_IDENTITY_MISMATCH_RFC8785")
        # positive control: the SAME entry point accepts verified tooling and
        # reaches the suite boundary (preflight-only keeps it finite)
        if not tooling_root or not Path(tooling_root).is_dir():
            rec("FAIL", "A5-E15 verified tooling root passes the real entry gate",
                "A5_TOOLING_ROOT is not a verified local root (fail-closed)")
        else:
            root = tmp / "root-positive"
            _shutil.copytree(tooling_root, root, symlinks=False)
            code, out = run_entry(runner, clone_a4, clone_backend,
                                  base_extra + ["--strict", "--tooling-root", str(root),
                                                "--preflight-only"])
            if code == 0 and "PREFLIGHT OWNERSHIP PASS" in out and "run_all[" not in out:
                rec("PASS", "A5-E15 verified tooling root passes the real entry gate",
                    "entry gate PASS with explicit verified root (preflight-only)")
            else:
                rec("FAIL", "A5-E15 verified tooling root passes the real entry gate",
                    f"exit={code}; out tail: {out[-260:]!r}")

        # ---- A5-CP01 delta-boundary entry controls (actual entry point) ----
        # The inherited A4 lane remains authoritative; a change AFTER the A5
        # start inside the broader A4 prefix but outside the A5 delta must be
        # rejected, and the single permitted manifest reconciliation accepted.
        delta_victim = lane_rel / "interface-inventory.json"
        delta_ok_path = lane_rel.parent / "A5" / "a5-entry-control-probe.txt"
        # the A5 delta is anchored at the A4 frozen evidence HEAD; the clone is
        # created from the current branch tip, so use the CURRENT clone head as
        # the A5 start for this synthetic probe by passing the real A5 start.
        (clone / delta_victim).write_text((clone / delta_victim).read_text() + "\n")
        git(clone, "add", "-A"); git(clone, "commit", "-qm", "unauthorized inherited A4 change")
        h_delta = git(clone, "rev-parse", "HEAD").strip()
        code, out = run_entry(runner, clone_a4, clone_backend,
                              ["--expected-branch", AUTHORIZED_BRANCH, "--expected-head", h_delta])
        if code != 0 and "PATH_OUTSIDE_A5_DELTA" in out and "run_all[" not in out:
            rec("PASS", "A5-E16 inherited A4 path changed after the A5 start is rejected at entry",
                "rejected with PATH_OUTSIDE_A5_DELTA before any suite")
        else:
            rec("FAIL", "A5-E16 inherited A4 path changed after the A5 start is rejected at entry",
                f"exit={code}; PATH_OUTSIDE_A5_DELTA present={'PATH_OUTSIDE_A5_DELTA' in out}; "
                f"out tail: {out[-260:]!r}")
        git(clone, "reset", "-q", "--hard", head)

        (clone / delta_ok_path).parent.mkdir(parents=True, exist_ok=True)
        (clone / delta_ok_path).write_text("authorized A5 evidence probe\n")
        git(clone, "add", "-A"); git(clone, "commit", "-qm", "authorized A5 evidence")
        h_ok = git(clone, "rev-parse", "HEAD").strip()
        code, out = run_entry(runner, clone_a4, clone_backend,
                              ["--expected-branch", AUTHORIZED_BRANCH, "--expected-head", h_ok,
                               "--preflight-only"])
        if code == 0 and "PREFLIGHT OWNERSHIP PASS" in out:
            rec("PASS", "A5-E17 authorized A5 delta addition passes the entry gate",
                "new A5 evidence path accepted; inherited history retained")
        else:
            rec("FAIL", "A5-E17 authorized A5 delta addition passes the entry gate",
                f"exit={code}; out tail: {out[-260:]!r}")
        git(clone, "reset", "-q", "--hard", head)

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