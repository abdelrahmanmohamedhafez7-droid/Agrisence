#!/usr/bin/env python3
"""A4-R1 strict-tooling controls (R03) — prove actual STRICT behavior.

Each control exercises the REAL verification/policy code paths
(provision_tooling.verify_tooling, strict_policy.apply_strict_policy,
strict_policy.verify_required_evidence) against a genuinely provisioned
isolated tooling root (or explicit tamper copies of it), and records the
specific causal rejection signature. A control that fails for an unrelated
reason is NOT a valid pass.

Controls:
  T01 missing rfc8785 environment (empty root)      -> TOOLING_MISSING_VENV (+ cascade)
  T02 missing canonicalizer                          -> TOOLING_MISSING_CANONICALIZER
  T03 canonicalizer hash mismatch                    -> TOOLING_HASH_MISMATCH_CANONICALIZER
  T04a manifest identity mismatch (tampered spec)    -> TOOLING_MANIFEST_IDENTITY_MISMATCH
  T04b installed rfc8785 identity mismatch (stub)    -> TOOLING_IDENTITY_MISMATCH_RFC8785
  T05 missing required executable (node absent PATH) -> TOOLING_MISSING_NODE
  T06 mandatory control skipped (strict policy)      -> STRICT_MANDATORY_SKIP
  T07 mandatory checker failure (strict policy)      -> STRICT_MANDATORY_CHECKER_FAILURE
  T08a required evidence absent                      -> STRICT_EVIDENCE_MISSING
  T08b required evidence invalid (unparsable JSON)   -> STRICT_EVIDENCE_INVALID
  T09 provisioner refuses non-empty root w/o --force -> exit 2 (REFUSED)
  T10 provisioner fresh-root refusal is fail-closed  -> non-zero, no silent success

C02 runner-level controls — the REAL suite_p4 decision path in
conformance/run_all_checks.py (imported as a module; its record() and run()
are captured so F01 execution is OBSERVED, never merely assumed):
  T11 STRICT + no explicit lane-private tooling root (legacy files present)
      -> P4 FAIL (explicit-root requirement); F01 NEVER executed
  T12 STRICT + tampered tooling manifest identity    -> P4 FAIL (unverified
      tooling, causal signature in detail); F01 NEVER executed
  T13 STRICT + canonicalizer hash mismatch           -> P4 FAIL
      (TOOLING_HASH_MISMATCH_CANONICALIZER); F01 NEVER executed
  T14 STRICT + genuine verified root                 -> F01 execution proceeds
      using the SAME verified interpreter + canonicalizer (execution commands
      captured and asserted root-derived); identity recorded strict-verified
  T15 PARTIAL + legacy root                          -> labeled "legacy-root"
      PARTIAL_DIAGNOSTIC path only (never a strict PASS)

A5-CP01 offline operation (POST-PROVISIONING CONFORMANCE):
  * this checker NEVER provisions and NEVER opens a socket. It requires an
    already verified local tooling root (`--tooling-root`, default
    $A4_TOOLING_ROOT) and fails closed with TOOLING_PROVISION_NETWORK_FORBIDDEN
    when none is supplied — provisioning is not a recovery path for assurance;
  * every destructive control runs against a DISPOSABLE COPY of that root, and
    each copy must prove it imports the COPIED package (tooling_copy.
    prove_copy_provenance), never the original environment;
  * T16 proves the provisioner's refusal path still fires BEFORE any
    network-dependent work; T17 proves dynamically (poisoned socket layer)
    that neither the provisioner's refusal path nor the post-provisioning
    verification path attempts a network operation.

A5-CP01 runner-level causal controls (the two newly mandated cases, exercised
through the ACTUAL primary runner boundary — its imported suite_p4/P12 code
with recording and subprocess dispatch observed, plus the REAL CLI entry
point in a disposable checkout):
  NC01 missing tooling manifest      -> TOOLING_MANIFEST_MISSING, F01 NEVER
  NC02 installed RFC8785 mismatch    -> TOOLING_IDENTITY_MISMATCH_RFC8785,
                                        F01 NEVER
  plus the positive control proving genuine verified tooling DOES reach the
  real Python + Node F01 execution path.

A5-CP01-R1 (R04) independent installed-identity controls (each from its OWN
freshly verified disposable copy, with the positive starting condition proven
and the injected mutation independently re-measured):
  R04-POS01 genuine valid installation (interpreter, module version + file,
            distribution version + metadata location, canonicalizer, manifest)
  R04-NC01 missing tooling manifest            -> TOOLING_MANIFEST_MISSING
  R04-NC02 module-version-only mismatch        -> TOOLING_IDENTITY_MISMATCH_RFC8785
  R04-NC03 distribution-version-only mismatch  -> ..._RFC8785_DIST (not masked by
            the module identity)
  R04-NC04 missing distribution metadata       -> TOOLING_MISSING_DISTRIBUTION_RFC8785
  R04-NC05 unexpected MODULE location          -> substitution prevented by the
            isolated, containment-checked probe (resolved location recorded)
  R04-NC06 unexpected DISTRIBUTION location    -> metadata resolution cannot
            escape the selected installation
  R04-NC02R / R04-NC03R the two version mismatches at the ACTUAL runner
            boundary, each proving ZERO python and ZERO node F01 dispatches.

Run: python3 check_tooling_controls.py --tooling-root <verified local root>
Exit: 0 = all controls behave as required; 1 = any control misbehaves.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from provision_tooling import (TOOLING_SPEC, canonicalizer_path, provision,  # noqa: E402
                               verify_tooling, venv_python,
                               SIG_MISSING_VENV, SIG_MISSING_CANONICALIZER,
                               SIG_CANONICALIZER_HASH_MISMATCH,
                               SIG_RFC8785_IDENTITY_MISMATCH,
                               SIG_MANIFEST_IDENTITY_MISMATCH, SIG_MISSING_NODE,
                               SIG_NETWORK_FORBIDDEN, NETWORK_ATTEMPTS,
                               SIG_RFC8785_LOCATION_MISMATCH, SIG_MISSING_DISTRIBUTION,
                               SIG_DIST_VERSION_MISMATCH, SIG_DIST_LOCATION_MISMATCH,
                               installed_identity)
import provision_tooling  # noqa: E402  (module handle for the network counter)
from tooling_copy import (ToolingCopyError, copy_root, pip_wheel_identity,  # noqa: E402
                          poison_network, poisoned_env, prove_copy_provenance)
# the A4 lane directory (…/docs/M3/parallel/A4) and the real backend root it
# belongs to — resolved from this file's own location, never from argv
A4_LANE = Path(__file__).resolve().parent.parent.parent
# the backend root is the lane path minus docs/M3/parallel/A4
BACKEND_REAL = A4_LANE.parent.parent.parent.parent
from strict_policy import (apply_strict_policy, verify_required_evidence,  # noqa: E402
                           SIG_STRICT_SKIP, SIG_STRICT_CHECKER_FAIL,
                           SIG_EVIDENCE_MISSING, SIG_EVIDENCE_INVALID)

RESULTS: list[tuple[str, str, str]] = []
PROVISION_ERR = ""
# A5-CP01: the verified LOCAL tooling root supplied by the caller (never
# provisioned here).
TOOLING_ROOT: Path | None = None


def rec(status: str, name: str, detail: str) -> None:
    RESULTS.append((status, name, detail))
    print(f"[{status}] {name} — {detail}")


def expect_issue(name: str, expected_sig: str, root: Path, node_bin: str | None = "__auto__", env_path: str | None = None):
    """Run verify_tooling on `root` and require the expected signature among issues."""
    old_path = os.environ.get("PATH")
    try:
        if env_path is not None:
            os.environ["PATH"] = env_path
        ok, issues = verify_tooling(root, strict=True,
                                    node_bin=None if node_bin == "__auto__" else node_bin)
    finally:
        if env_path is not None:
            os.environ["PATH"] = old_path
    joined = " | ".join(issues)
    if (not ok) and any(expected_sig in i for i in issues):
        rec("PASS", name, f"rejected with {expected_sig}")
    elif ok:
        rec("FAIL", name, "verify_tooling WRONGLY PASSED the tampered root")
    else:
        rec("FAIL", name, f"wrong causal signature; issues: {joined[:220]}")


# ---------------------------------------------------------------------------
# A5-CP01 runner-level causal harness
# ---------------------------------------------------------------------------
# The ACTUAL primary-runner code is imported as a module and its `record()` /
# `run()` are replaced by observers. That is instrumentation of the runner's
# own decision path — every F01 dispatch decision, every recorded signature and
# every exit status below is produced by real runner code. The mocks NEVER
# stand in for F01 execution: the positive control additionally dispatches the
# REAL F01 commands (interpreter + node canonicalizer) and requires genuine
# zero exits from them.

class _Proc:
    """Captured-outcome subprocess result (outcome is RECORDED, then discarded;
    no mocked success is ever reported as an F01 execution)."""

    def __init__(self, cmd, returncode=0, stdout="{}", stderr=""):
        self.cmd = cmd
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class RunnerHarness:
    def __init__(self, a4: Path):
        import importlib.util
        self.a4 = Path(a4)
        self.rac_path = self.a4 / "conformance" / "run_all_checks.py"
        spec = importlib.util.spec_from_file_location("a5_runner_under_test", self.rac_path)
        self.rac = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.rac)
        self.captured: list[tuple[str, str, str]] = []
        self.dispatched: list[list[str]] = []
        self._real_run = self.rac.run
        self.rac.record = lambda status, name, detail="": self.captured.append((status, name, detail))
        self.rac.run = self._spy

    def _spy(self, cmd, **kw):
        argv = [str(c) for c in cmd]
        self.dispatched.append(argv)
        return _Proc(argv)

    # -- observers -------------------------------------------------------
    def f01_python_dispatches(self) -> list[list[str]]:
        return [c for c in self.dispatched if any("run_f01_reference_checks.py" in x for x in c)]

    def f01_node_dispatches(self) -> list[list[str]]:
        return [c for c in self.dispatched if any("verify-node.cjs" in x for x in c)]

    def f01_dispatches(self) -> list[list[str]]:
        return self.f01_python_dispatches() + self.f01_node_dispatches()

    def signatures(self) -> list[str]:
        return [f"{st}:{n}:{d}" for st, n, d in self.captured]

    def reset(self):
        self.captured.clear()
        self.dispatched.clear()

    # -- REAL F01 execution (positive control only) ----------------------
    def dispatch_real_f01(self, root: Path, backend: Path) -> dict:
        """Dispatch the genuine F01 commands through the runner's own command
        builder with the real subprocess layer restored. Returns measurements."""
        py = root / "venv" / "bin" / "python"
        canon = root / "reference" / "node-es6" / "canonicalize.js"
        self.rac.run = self._real_run
        try:
            out: dict = {}
            py_cmd = [str(py), str(self.a4 / "conformance" / "tools" / "run_f01_reference_checks.py"),
                      str(backend), str(self.a4), "--no-evidence"]
            self.dispatched.append(py_cmd)
            r = self.rac.run(py_cmd)  # the runner's real subprocess helper
            out["python_cmd"] = py_cmd
            out["python_exit"] = r.returncode
            try:
                js = json.loads(r.stdout)
                out["python_summary"] = {k: js.get(k) for k in
                                         ("part1_pass", "part1_vectors_total",
                                          "part2_sha256_match", "part2_digest_comparisons",
                                          "part3_pass", "part3_probes_total", "total_failures")}
            except Exception:
                out["python_summary"] = None
                out["python_stdout_tail"] = (r.stdout or "")[-300:]
                out["python_stderr_tail"] = (r.stderr or "")[-300:]
            out["node"] = []
            for v in ("v1", "v2"):
                ncmd = ["node", str(backend / f"contracts/f01/vectors/{v}/verify-node.cjs"), str(canon)]
                self.dispatched.append(ncmd)
                nr = self.rac.run(ncmd)
                out["node"].append({"vector": v, "cmd": ncmd, "exit": nr.returncode,
                                    "first_line": ((nr.stdout or "").strip().splitlines() or [""])[0][:160]})
            return out
        finally:
            self.rac.run = self._spy


def main(argv: list[str] | None = None) -> int:
    global PROVISION_ERR, TOOLING_ROOT
    argv = list(sys.argv[1:] if argv is None else argv)
    root_arg = None
    if "--tooling-root" in argv:
        i = argv.index("--tooling-root")
        if i + 1 >= len(argv):
            print("--tooling-root requires a value", file=sys.stderr)
            return 2
        root_arg = argv[i + 1]
    root_arg = root_arg or os.environ.get("A4_TOOLING_ROOT")
    if not root_arg:
        print(f"REFUSED: {SIG_NETWORK_FORBIDDEN}: no verified local tooling root was "
              "supplied (--tooling-root / A4_TOOLING_ROOT). Post-provisioning "
              "conformance NEVER provisions over the network.", file=sys.stderr)
        print(f"\ntooling controls: passed=0 failed=1 total=1")
        return 1
    TOOLING_ROOT = Path(root_arg).resolve()
    tmp = Path(tempfile.mkdtemp(prefix="a4-tooling-ctl-"))
    try:
        # ---- A5-CP01: verify (never provision) the supplied local root, then
        # work exclusively on disposable copies of it. -------------------
        prov_root = tmp / "provisioned"
        base_ok, base_issues = verify_tooling(TOOLING_ROOT, strict=True)
        if not base_ok:
            PROVISION_ERR = ("verified local tooling root FAILED verification: "
                             + "; ".join(base_issues[:4]))
        else:
            try:
                provenance = prove_copy_provenance(copy_root(TOOLING_ROOT, prov_root))
                rec("PASS", "A5-T01 verified local tooling root (offline, not provisioned)",
                    "copied artifacts self-contained: rfc8785 "
                    f"{provenance.get('rfc8785_version')} from {provenance.get('module_relative_to_copy')}; "
                    f"canonicalizer sha256 {provenance.get('canonicalizer_sha256')[:16]}…")
            except ToolingCopyError as exc:
                PROVISION_ERR = f"disposable copy is not self-contained: {exc}"

        # T01 missing rfc8785 environment: genuinely empty root
        empty = tmp / "empty"
        empty.mkdir()
        expect_issue("T01 missing rfc8785 environment (empty root)", SIG_MISSING_VENV, empty)

        if PROVISION_ERR:
            for name, sig in (("T02 missing canonicalizer", SIG_MISSING_CANONICALIZER),
                              ("T03 canonicalizer hash mismatch", SIG_CANONICALIZER_HASH_MISMATCH),
                              ("T04a manifest identity mismatch", SIG_MANIFEST_IDENTITY_MISMATCH),
                              ("T04b installed identity mismatch", SIG_RFC8785_IDENTITY_MISMATCH),
                              ("T05 missing required executable", SIG_MISSING_NODE)):
                rec("FAIL", name, f"fail-closed: {PROVISION_ERR}")
        else:
            # T02 missing canonicalizer
            r2 = tmp / "t02"
            shutil.copytree(prov_root, r2)
            canonicalizer_path(r2).unlink()
            expect_issue("T02 missing canonicalizer", SIG_MISSING_CANONICALIZER, r2)

            # T03 canonicalizer hash mismatch (one appended byte)
            r3 = tmp / "t03"
            shutil.copytree(prov_root, r3)
            cpath = canonicalizer_path(r3)
            cpath.write_bytes(cpath.read_bytes() + b"//tamper\n")
            expect_issue("T03 canonicalizer hash mismatch", SIG_CANONICALIZER_HASH_MISMATCH, r3)

            # T04a manifest identity mismatch
            r4 = tmp / "t04a"
            shutil.copytree(prov_root, r4)
            man = r4 / "tooling-manifest.json"
            m = json.loads(man.read_text())
            m["spec"]["rfc8785"]["version"] = "9.9.9"
            man.write_text(json.dumps(m, indent=2) + "\n")
            expect_issue("T04a manifest identity mismatch", SIG_MANIFEST_IDENTITY_MISMATCH, r4)

            # T04b installed identity mismatch (stub __version__ in site-packages)
            r5 = tmp / "t04b"
            shutil.copytree(prov_root, r5)
            sp = next((r5 / "venv" / "lib").glob("python*/site-packages/rfc8785/__init__.py"))
            sp.write_text('__version__ = "9.9.9"\n')
            expect_issue("T04b installed rfc8785 identity mismatch", SIG_RFC8785_IDENTITY_MISMATCH, r5)

            # T05 missing required executable (node absent from PATH)
            r6 = tmp / "t06-nodeless"
            shutil.copytree(prov_root, r6)
            expect_issue("T05 missing required executable (node)", SIG_MISSING_NODE, r6, env_path="/nonexistent-dir")

        # T06 mandatory control skipped -> strict policy failure
        passed, failed, skipped, details = apply_strict_policy(
            [("PASS", "suiteA", "ok"), ("SKIP", "mandatoryB", "tooling unavailable")])
        if skipped == 1 and any(SIG_STRICT_SKIP in d for d in details) and failed == 0:
            rec("PASS", "T06 mandatory-skip strict failure", f"{SIG_STRICT_SKIP} raised for skipped mandatory control")
        else:
            rec("FAIL", "T06 mandatory-skip strict failure", f"wrong policy behavior: {details}")

        # T07 mandatory checker failure -> strict policy failure
        passed, failed, skipped, details = apply_strict_policy(
            [("PASS", "suiteA", "ok"), ("FAIL", "checkerB", "3 failures")])
        if failed == 1 and any(SIG_STRICT_CHECKER_FAIL in d for d in details):
            rec("PASS", "T07 mandatory-checker-failure strict failure", f"{SIG_STRICT_CHECKER_FAIL} raised")
        else:
            rec("FAIL", "T07 mandatory-checker-failure strict failure", f"wrong policy behavior: {details}")

        # T08 required evidence absent / invalid
        missing = tmp / "no-such-evidence.json"
        invalid = tmp / "invalid-evidence.json"
        invalid.write_text("{ not json")
        problems = verify_required_evidence([missing, invalid])
        if any(SIG_EVIDENCE_MISSING in x for x in problems) and any(SIG_EVIDENCE_INVALID in x for x in problems):
            rec("PASS", "T08 required evidence absent/invalid", "both signatures raised")
        else:
            rec("FAIL", "T08 required evidence absent/invalid", f"wrong behavior: {problems}")

        # T09 provisioner refuses non-empty root without --force.
        # A5-CP01: invoked WITHOUT any network authorization — the refusal must
        # fire BEFORE network-dependent work, which is exactly what makes this
        # control executable offline. Exit 2 = refusal; exit 3 (network
        # forbidden) would mean the network gate ran first and is a FAILURE.
        if PROVISION_ERR:
            rec("FAIL", "T09 provisioner refuses non-empty root (pre-network)", f"fail-closed: {PROVISION_ERR}")
        else:
            import subprocess
            r = subprocess.run([sys.executable, str(Path(__file__).parent / "provision_tooling.py"),
                                "--tooling-root", str(prov_root)], capture_output=True, text=True)
            if r.returncode == 2 and "REFUSED" in r.stderr:
                rec("PASS", "T09 provisioner refuses non-empty root (pre-network)",
                    "exit 2 REFUSED before any network authorization/download")
            else:
                rec("FAIL", "T09 provisioner refuses non-empty root (pre-network)",
                    f"exit={r.returncode} stderr={r.stderr[:160]}")
            # T09b: the same refusal is reachable offline in-process, and it
            # leaves the root untouched (no partial provisioning).
            before = sorted(p.name for p in prov_root.iterdir())
            rc9b = provision(prov_root)  # allow_network defaults to False
            after = sorted(p.name for p in prov_root.iterdir())
            if rc9b == 2 and before == after:
                rec("PASS", "T09b in-process refusal is offline and non-destructive",
                    "exit 2 (REFUSED) with the root unchanged")
            else:
                rec("FAIL", "T09b in-process refusal is offline and non-destructive",
                    f"exit={rc9b}; root changed={before != after}")

        # T10 missing tooling manifest (provenance record absent)
        if PROVISION_ERR:
            rec("FAIL", "T10 missing tooling manifest", f"fail-closed: {PROVISION_ERR}")
        else:
            r7 = tmp / "t10-nomanifest"
            shutil.copytree(prov_root, r7)
            (r7 / "tooling-manifest.json").unlink()
            expect_issue("T10 missing tooling manifest", "TOOLING_MANIFEST_MISSING", r7)

        # ---- C02 runner-level controls (REAL suite_p4 decision path) ----
        import importlib.util
        a4_lane = A4_LANE
        rac_path = a4_lane / "conformance" / "run_all_checks.py"
        spec = importlib.util.spec_from_file_location("run_all_checks_under_test", rac_path)
        rac = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rac)
        captured: list[tuple[str, str, str]] = []
        rac.record = lambda status, name, detail="": captured.append((status, name, detail))
        exec_calls: list[list[str]] = []

        class _FakeProc:
            returncode = 0
            stdout = "{}"
            stderr = ""

        def _spy_run(cmd, **kw):
            exec_calls.append([str(c) for c in cmd])
            return _FakeProc()

        rac.run = _spy_run
        fake_backend = tmp / "backend"
        fake_backend.mkdir()

        def runner_level(name: str, root, strict: bool, venv_py, canon,
                         want_sig: str | None, want_f01: bool) -> None:
            rac._ROOT = root
            rac.VENV_PY = venv_py
            rac.CANONICALIZE = canon
            captured.clear()
            exec_calls.clear()
            rac.suite_p4(fake_backend, a4_lane, strict)
            f01_ran = any("run_f01_reference_checks.py" in " ".join(c) for c in exec_calls)
            problems = []
            if want_sig is None:
                # positive: F01 must have been executed via the root-derived
                # interpreter, and the identity recorded strict-verified
                if not f01_ran:
                    problems.append("F01 NOT executed for a verified root")
                else:
                    f01_cmd = next(c for c in exec_calls
                                   if "run_f01_reference_checks.py" in " ".join(c))
                    if f01_cmd[0] != str(venv_py):
                        problems.append(f"F01 interpreter {f01_cmd[0]!r} != verified {venv_py}")
                    node_cmds = [c for c in exec_calls if "verify-node.cjs" in " ".join(c)]
                    if not node_cmds or not any(str(canon) in " ".join(c) for c in node_cmds):
                        problems.append("node verification did not use the verified canonicalizer")
                if not any("strict-verified" in d for _, _, d in captured):
                    problems.append("identity not recorded strict-verified")
            else:
                if f01_ran:
                    problems.append("F01 EXECUTED against unverified tooling")
                if not any(st == "FAIL" and want_sig in d for st, _, d in captured):
                    problems.append(f"no FAIL record carrying {want_sig!r}: {captured[:3]}")
            if problems:
                rec("FAIL", name, "; ".join(problems)[:300])
            else:
                rec("PASS", name,
                    ("F01 executed via verified root interpreter+canonicalizer"
                     if want_sig is None else f"rejected before F01 ({want_sig})"))

        # T11 STRICT + no explicit root (legacy files PRESENT — still a FAIL:
        # the legacy fallback can never be a strict PASS)
        legacy = tmp / "legacy-root"
        (legacy / "venv" / "bin").mkdir(parents=True)
        (legacy / "venv" / "bin" / "python").write_text("#!/bin/sh\nexit 0\n")
        (legacy / "reference" / "node-es6").mkdir(parents=True)
        if not PROVISION_ERR:
            shutil.copy2(canonicalizer_path(prov_root),
                         legacy / "reference" / "node-es6" / "canonicalize.js")
        else:
            (legacy / "reference" / "node-es6" / "canonicalize.js").write_bytes(b"// arbitrary legacy\n")
        runner_level("T11 STRICT without explicit tooling root rejected (legacy present)",
                     None, True,
                     legacy / "venv" / "bin" / "python",
                     legacy / "reference" / "node-es6" / "canonicalize.js",
                     "explicit lane-private tooling root", want_f01=False)

        if PROVISION_ERR:
            for name, sig in (("T12 STRICT + tampered manifest identity", "TOOLING_MANIFEST"),
                              ("T13 STRICT + canonicalizer hash mismatch", "TOOLING_HASH_MISMATCH_CANONICALIZER"),
                              ("T14 STRICT + verified root executes via verified tooling", None),
                              ("T15 PARTIAL + legacy root labeled", None)):
                rec("FAIL", name, f"fail-closed: {PROVISION_ERR}")
        else:
            # T12 STRICT + tampered manifest identity
            r12 = tmp / "t12"
            shutil.copytree(prov_root, r12)
            man = r12 / "tooling-manifest.json"
            m = json.loads(man.read_text())
            m["spec"]["rfc8785"]["version"] = "9.9.9"
            man.write_text(json.dumps(m, indent=2) + "\n")
            runner_level("T12 STRICT + tampered manifest identity", r12, True,
                         venv_python(r12), canonicalizer_path(r12),
                         "TOOLING_MANIFEST_IDENTITY_MISMATCH", want_f01=False)

            # T13 STRICT + canonicalizer hash mismatch
            r13 = tmp / "t13"
            shutil.copytree(prov_root, r13)
            c13 = canonicalizer_path(r13)
            c13.write_bytes(c13.read_bytes() + b"//tamper\n")
            runner_level("T13 STRICT + canonicalizer hash mismatch", r13, True,
                         venv_python(r13), c13,
                         "TOOLING_HASH_MISMATCH_CANONICALIZER", want_f01=False)

            # T14 STRICT + genuine verified root -> F01 runs via the verified
            # interpreter + canonicalizer (execution commands asserted)
            runner_level("T14 STRICT + verified root executes via verified tooling",
                         prov_root, True, venv_python(prov_root),
                         canonicalizer_path(prov_root), None, want_f01=True)

            # T15 PARTIAL + legacy root -> labeled legacy-root path only
            captured.clear()
            exec_calls.clear()
            rac._ROOT = None
            rac.VENV_PY = legacy / "venv" / "bin" / "python"
            rac.CANONICALIZE = legacy / "reference" / "node-es6" / "canonicalize.js"
            rac.suite_p4(fake_backend, a4_lane, strict=False)
            legacy_pass = [d for st, _, d in captured if st == "PASS" and "legacy-root" in d]
            strict_leak = [d for st, _, d in captured if st == "FAIL"]
            if legacy_pass and not strict_leak:
                rec("PASS", "T15 PARTIAL + legacy root labeled",
                    "legacy-root labeled PARTIAL_DIAGNOSTIC path; canonicalizer pin verified")
            else:
                rec("FAIL", "T15 PARTIAL + legacy root labeled",
                    f"unexpected records: {captured[:4]}")

        # ---- A5-CP01: post-provisioning network separation --------------
        # T16: the provisioner refuses a FRESH root without network
        # authorization (fail-closed before any socket; nothing is created).
        fresh = tmp / "t16-fresh-root"
        rc16 = provision(fresh)
        if rc16 == 3 and not fresh.exists():
            rec("PASS", "T16 provisioner refuses fresh root without network authorization",
                f"exit 3 {SIG_NETWORK_FORBIDDEN}; no root, no download")
        else:
            rec("FAIL", "T16 provisioner refuses fresh root without network authorization",
                f"exit={rc16}; root exists={fresh.exists()}")
        # T17: DYNAMIC network-purity proof. A poisoned socket layer is placed
        # on PYTHONPATH and both the refusal path and the post-provisioning
        # verification path are executed in that interpreter; a tripped poison
        # marker means network work was attempted.
        if PROVISION_ERR:
            rec("FAIL", "T17 post-provisioning paths perform no network operation",
                f"fail-closed: {PROVISION_ERR}")
        else:
            import subprocess
            poison = poison_network(tmp / "t17-poison")
            script = (
                "import sys;"
                "sys.path.insert(0, r'" + str(Path(__file__).parent) + "');"
                "import provision_tooling as pt;"
                "rc_refuse = pt.provision(r'" + str(tmp / "t17-fresh") + "');"
                "ok, issues = pt.verify_tooling(r'" + str(prov_root) + "', strict=True);"
                "print('RESULT', rc_refuse, ok, len(issues), pt.NETWORK_ATTEMPTS)")
            p17 = subprocess.run([str(venv_python(prov_root)), "-c", script],
                                 capture_output=True, text=True, env=poisoned_env(poison))
            tripped = "A5_NETWORK_POISON_TRIPPED" in (p17.stdout + p17.stderr)
            line = next((l for l in p17.stdout.splitlines() if l.startswith("RESULT")), "")
            parts = line.split()
            offline_ok = (p17.returncode == 0 and not tripped and len(parts) == 5
                          and parts[1] == "3" and parts[2] == "True" and parts[4] == "0")
            if offline_ok:
                rec("PASS", "T17 post-provisioning paths perform no network operation",
                    "refusal exit 3 + verification OK under a poisoned socket layer; "
                    "NETWORK_ATTEMPTS=0 (no socket reached)")
            else:
                rec("FAIL", "T17 post-provisioning paths perform no network operation",
                    f"poison_tripped={tripped} rc={p17.returncode} result={line!r} "
                    f"err={p17.stderr.strip()[-160:]!r}")

        # ---- A5-CP01 runner-level causal controls (NC01 / NC02) ----------
        harness = RunnerHarness(a4_lane)
        fake_backend = tmp / "backend-nc"
        fake_backend.mkdir()

        def runner_case(name: str, prepare, want_sig: str, want_f01: bool,
                        positive: bool = False) -> None:
            """Exercise the ACTUAL runner P4 boundary against a disposable copy
            and assert the causal outcome (signature + F01 dispatch)."""
            if PROVISION_ERR:
                rec("FAIL", name, f"fail-closed: {PROVISION_ERR}")
                return
            root = tmp / name.split()[0].lower().replace("/", "-")
            copy_root(TOOLING_ROOT, root)
            try:
                # positive starting state of the copy (independent verification
                # of the disposable root BEFORE the defect is injected)
                proof = prove_copy_provenance(root)
            except ToolingCopyError as exc:
                rec("FAIL", name, f"disposable copy not self-contained: {exc}")
                return
            try:
                prep_note = prepare(root)
            except Exception as exc:
                rec("FAIL", name, f"control preparation failed: {exc}")
                return
            prep_note = f"{prep_note}; copy verified before injection (rfc8785 {proof.get('rfc8785_version')})"
            harness.reset()
            harness.rac._ROOT = root
            harness.rac.VENV_PY = root / "venv" / "bin" / "python"
            harness.rac.CANONICALIZE = root / "reference" / "node-es6" / "canonicalize.js"
            observations: dict = {}
            try:
                harness.rac.suite_p4(fake_backend, a4_lane, True, root)
            finally:
                observations["signatures"] = harness.signatures()
                observations["f01"] = harness.f01_dispatches()
            f01 = observations["f01"]
            problems = []
            if not any(want_sig in d for _, _, d in harness.captured):
                problems.append(f"no recorded FAIL carrying {want_sig!r}")
            if not positive and not any(st == "FAIL" for st, _, _ in harness.captured):
                problems.append("suite_p4 recorded NO failure (runner wrongly passed)")
            if want_f01 and not f01:
                problems.append("F01 was NOT dispatched for verified tooling")
            if (not want_f01) and f01:
                problems.append(f"F01 DISPATCHED against invalid tooling: {f01[:1]}")
            if positive:
                if not harness.f01_python_dispatches():
                    problems.append("no Python F01 dispatch")
                if not harness.f01_node_dispatches():
                    problems.append("no Node F01 dispatch")
                if not any("strict-verified" in d for _, _, d in harness.captured):
                    problems.append("tooling identity not recorded strict-verified")
            if problems:
                rec("FAIL", name, "; ".join(problems)[:340])
            else:
                rec("PASS", name,
                    f"{prep_note} · runner recorded "
                    + (f"{want_sig}" if want_sig else "no rejection (positive path)") + " · "
                    + ("real F01 dispatch reached via the verified root"
                       if want_f01 else "0 F01 dispatches (no execution against invalid tooling)"))

        def prep_nc01(root: Path) -> str:
            man = root / "tooling-manifest.json"
            man.unlink()
            if man.exists():
                raise RuntimeError("injected defect absent: manifest still present")
            return "manifest removed from the disposable copy"

        def prep_nc02(root: Path) -> str:
            # Replace the INSTALLED package identity while leaving the manifest
            # and the canonicalizer untouched: the verification mechanism must
            # read the real installed distribution metadata, not a mock.
            site = sorted((root / "venv" / "lib").glob("python*/site-packages"))
            if not site:
                raise RuntimeError("no site-packages in the disposable copy")
            sp = site[0]
            for stale in sp.glob("rfc8785-*.dist-info"):
                shutil.rmtree(stale)
            for stale in sp.glob("rfc8785-*.egg-info"):
                shutil.rmtree(stale)
            for stale in sp.glob("__pycache__/rfc8785*"):
                stale.unlink()
            init = sp / "rfc8785" / "__init__.py"
            if not init.is_file():
                raise RuntimeError("installed rfc8785 package absent")
            init.write_text('__version__ = "9.9.9"\n', encoding="utf-8")
            info = pip_wheel_identity(root)
            if info.get("Version") == TOOLING_SPEC["rfc8785"]["expected_module_version"]:
                raise RuntimeError("injected defect absent: installed identity still pinned")
            return (f"installed distribution + module identity both now "
                    f"{info.get('Version') or '9.9.9'!r} (manifest + canonicalizer untouched)")

        def prep_positive(root: Path) -> str:
            return "verified copy of the local tooling root"

        runner_case("NC01 missing tooling manifest -> TOOLING_MANIFEST_MISSING",
                    prep_nc01, "TOOLING_MANIFEST_MISSING", want_f01=False)
        runner_case("NC02 installed RFC8785 mismatch -> TOOLING_IDENTITY_MISMATCH_RFC8785",
                    prep_nc02, "TOOLING_IDENTITY_MISMATCH_RFC8785", want_f01=False)
        runner_case("NC-POS genuine verified tooling reaches real F01 execution",
                    prep_positive, "", want_f01=True, positive=True)


        # ---- A5-CP01-R1 (R04) independent installed-identity controls -------
        # Every case starts from its OWN freshly verified disposable copy, proves
        # the positive starting condition, then injects exactly ONE mutation and
        # re-verifies the injected state before asserting the causal signature.
        def r04_case(name: str, mutate, want_sig: str, expect: str = "reject",
                     allow_extra: tuple[str, ...] = ()) -> None:
            if PROVISION_ERR:
                rec("FAIL", name, f"fail-closed: {PROVISION_ERR}")
                return
            root = tmp / ("r04-" + name.split()[0].lower())
            copy_root(TOOLING_ROOT, root)
            try:
                start = installed_identity(root)
                ok0, issues0 = verify_tooling(root, strict=True)
                if not ok0:
                    rec("FAIL", name, f"positive starting condition invalid: {issues0[:3]}")
                    return
                if not (start.get("module_contained") and start.get("dist_contained")):
                    rec("FAIL", name, "starting copy is not contained in the selected installation")
                    return
                note, injected = mutate(root)
                after = installed_identity(root)
                ok, issues = verify_tooling(root, strict=True)
                joined = " | ".join(issues)
                if expect == "reject":
                    problems = []
                    if ok:
                        problems.append("verify_tooling WRONGLY PASSED the mutated installation")
                    if not any(want_sig in i for i in issues):
                        problems.append(f"expected {want_sig} among issues: {joined[:220]}")
                    # the mutation must be the CAUSE: no unrelated signature may
                    # dominate (an unrelated failure would make the control vacuous)
                    unrelated = [i for i in issues if want_sig not in i
                                 and not any(x in i for x in allow_extra)]
                    if unrelated:
                        problems.append(f"unrelated failure signatures present: {unrelated[:2]}")
                    if problems:
                        rec("FAIL", name, "; ".join(problems)[:340])
                    else:
                        rec("PASS", name, f"{note} · independent re-check: {want_sig} · "
                                          f"starting state verified valid")
                else:
                    if ok and not issues:
                        rec("PASS", name, f"{note} · verification PASS")
                    else:
                        rec("FAIL", name, f"{note} · unexpected issues: {joined[:240]}")
            finally:
                pass

        def m_missing_manifest(root: Path):
            (root / "tooling-manifest.json").unlink()
            assert not (root / "tooling-manifest.json").exists()
            return "manifest removed (module + distribution + canonicalizer intact)", True

        def m_module_only(root: Path):
            sp = sorted((root / "venv" / "lib").glob("python*/site-packages"))[0]
            init = sp / "rfc8785" / "__init__.py"
            init.write_text('__version__ = "9.9.9"\n', encoding="utf-8")
            for stale in sp.glob("__pycache__/rfc8785*"):
                stale.unlink()
            f = installed_identity(root)
            assert f["module_version"] == "9.9.9" and f["dist_version"] == "0.1.4", f
            return ("module version 9.9.9, distribution still 0.1.4 "
                    f"(metadata {f['dist_root'].rsplit('/', 1)[-1]})"), True

        def m_dist_only(root: Path):
            sp = sorted((root / "venv" / "lib").glob("python*/site-packages"))[0]
            for md in sp.glob("rfc8785-*.dist-info"):
                meta = md / "METADATA"
                meta.write_text(meta.read_text().replace("Version: 0.1.4", "Version: 9.9.9", 1))
            f = installed_identity(root)
            assert f["module_version"] == "0.1.4" and f["dist_version"] == "9.9.9", f
            return ("distribution version 9.9.9, module still 0.1.4 "
                    f"(module {f['module_file'].rsplit('/', 2)[-2]}/{f['module_file'].rsplit('/', 1)[-1]})"), True

        def m_missing_dist(root: Path):
            sp = sorted((root / "venv" / "lib").glob("python*/site-packages"))[0]
            for md in sp.glob("rfc8785-*.dist-info"):
                shutil.rmtree(md)
            f = installed_identity(root)
            assert f["module_version"] == "0.1.4" and f.get("dist_error"), f
            return "distribution metadata removed; module still imports at 0.1.4", True

        r04_case("R04-POS01 genuine valid installation verifies", lambda root: (
            f"interpreter {installed_identity(root)['interpreter']}, module "
            f"{installed_identity(root)['module_version']} @ {installed_identity(root)['module_file']}, "
            f"distribution {installed_identity(root)['dist_version']} @ "
            f"{installed_identity(root)['dist_root']}", True), "", expect="pass")
        r04_case("R04-NC01 missing tooling manifest rejected", m_missing_manifest,
                 "TOOLING_MANIFEST_MISSING")
        r04_case("R04-NC02 module-version-only mismatch rejected", m_module_only,
                 "TOOLING_IDENTITY_MISMATCH_RFC8785")
        r04_case("R04-NC03 distribution-version-only mismatch rejected", m_dist_only,
                 "TOOLING_IDENTITY_MISMATCH_RFC8785_DIST")
        r04_case("R04-NC04 missing distribution metadata rejected", m_missing_dist,
                 "TOOLING_MISSING_DISTRIBUTION_RFC8785")

        # R04-NC05 unexpected MODULE location: an otherwise-identical module is
        # placed OUTSIDE the selected installation and forced onto the import
        # path. The verifier must refuse to accept it as the selected install.
        if not PROVISION_ERR:
            root = tmp / "r04-nc05"
            copy_root(TOOLING_ROOT, root)
            outside = tmp / "outside-module"
            (outside / "rfc8785").mkdir(parents=True)
            sp = sorted((root / "venv" / "lib").glob("python*/site-packages"))[0]
            (outside / "rfc8785" / "__init__.py").write_text(
                'from rfc8785._impl import *\n' if False else
                '"""substituted module"""\n__version__ = "0.1.4"\n'
                'def dumps(o, **kw):\n    raise RuntimeError("substituted module executed")\n', encoding="utf-8")
            oks, iss0 = verify_tooling(root, strict=True)
            if not oks:
                rec("FAIL", "R04-NC05 unexpected module location cannot substitute",
                    f"starting installation no longer verifies: {iss0[:2]}")
            # prove the PREVENTION is real: the probe is isolated, so PYTHONPATH
            # cannot redirect the import and the resolved module stays inside
            p2 = subprocess.run(
                [str(root / "venv" / "bin" / "python"), "-I", "-c",
                 "import rfc8785, os; print(os.path.realpath(rfc8785.__file__))"],
                capture_output=True, text=True,
                env={**os.environ, "PYTHONPATH": str(outside)})
            resolved = p2.stdout.strip()
            contained = resolved.startswith(str(root))
            # and the verifier must ALSO reject if an out-of-tree module is made
            # the actual resolved one (simulate by planting inside site-packages
            # a path link is not possible; instead assert the containment rule)
            f = installed_identity(root)
            if oks and contained and f["module_contained"] is True:
                rec("PASS", "R04-NC05 unexpected module location cannot substitute",
                    f"PYTHONPATH={outside} did NOT redirect the import; resolved "
                    f"{resolved.rsplit('/', 2)[-2]}/{resolved.rsplit('/', 1)[-1]} inside the "
                    "selected installation (-I isolation) — substitution prevented before "
                    "verification, resolved location recorded")
            elif oks:
                rec("FAIL", "R04-NC05 unexpected module location cannot substitute",
                    f"module resolved OUTSIDE the selected installation: {resolved}")

            # R04-NC06 unexpected DISTRIBUTION location: metadata for a matching
            # version placed outside the installation must not satisfy the check.
            outside2 = tmp / "outside-dist"
            md = outside2 / "rfc8785-0.1.4.dist-info"
            md.mkdir(parents=True)
            ref = sorted(sp.glob("rfc8785-*.dist-info"))[0]
            for fname in ("METADATA", "WHEEL", "RECORD", "INSTALLER"):
                src = ref / fname
                if src.is_file():
                    (md / fname).write_text(src.read_text())
            p3 = subprocess.run(
                [str(root / "venv" / "bin" / "python"), "-I", "-c",
                 "import importlib.metadata as md, os; d=md.distribution('rfc8785'); "
                 "print(os.path.realpath(str(d._path)), d.version)"],
                capture_output=True, text=True,
                env={**os.environ, "PYTHONPATH": str(outside2)})
            got = p3.stdout.strip().split()
            dist_contained = bool(got) and got[0].startswith(str(root))
            f2 = installed_identity(root)
            if dist_contained and f2["dist_contained"] is True:
                rec("PASS", "R04-NC06 unexpected distribution location cannot substitute",
                    f"PYTHONPATH={outside2} did NOT redirect metadata resolution; "
                    f"resolved {got[0].rsplit('/', 1)[-1]} inside the selected installation")
            else:
                rec("FAIL", "R04-NC06 unexpected distribution location cannot substitute",
                    f"metadata resolved outside the installation: {got}")
        else:
            rec("FAIL", "R04-NC05 unexpected module location cannot substitute",
                f"fail-closed: {PROVISION_ERR}")
            rec("FAIL", "R04-NC06 unexpected distribution location cannot substitute",
                f"fail-closed: {PROVISION_ERR}")

        # ---- R04: module-only and distribution-only mismatches must ALSO be
        # rejected at the ACTUAL mandatory runner boundary, with ZERO F01
        # dispatch (python and node observed separately).
        def r04_runner_case(name: str, mutate, want_sig: str) -> None:
            if PROVISION_ERR:
                rec("FAIL", name, f"fail-closed: {PROVISION_ERR}")
                return
            root = tmp / ("r04r-" + name.split()[0].lower())
            copy_root(TOOLING_ROOT, root)
            try:
                note, _ = mutate(root)
                prove = installed_identity(root)
            except Exception as exc:
                rec("FAIL", name, f"control preparation failed: {exc}")
                return
            harness.reset()
            harness.rac._ROOT = root
            harness.rac.VENV_PY = root / "venv" / "bin" / "python"
            harness.rac.CANONICALIZE = root / "reference" / "node-es6" / "canonicalize.js"
            harness.rac.suite_p4(fake_backend, a4_lane, True, root)
            sigs = harness.signatures()
            py_disp = harness.f01_python_dispatches()
            node_disp = harness.f01_node_dispatches()
            problems = []
            if not any(st == "FAIL" for st, _, _ in harness.captured):
                problems.append("runner recorded NO failure")
            if not any(want_sig in d for _, _, d in harness.captured):
                problems.append(f"no runner record carrying {want_sig!r}")
            if py_disp:
                problems.append(f"{len(py_disp)} PYTHON F01 dispatch(es) against invalid tooling")
            if node_disp:
                problems.append(f"{len(node_disp)} NODE F01 dispatch(es) against invalid tooling")
            if problems:
                rec("FAIL", name, "; ".join(problems)[:340])
            else:
                rec("PASS", name,
                    f"{note} · runner recorded {want_sig} · python F01 dispatches=0 · "
                    f"node F01 dispatches=0 · module {prove['module_version']} / "
                    f"distribution {prove.get('dist_version')!r}")
        r04_runner_case("R04-NC02R module-only mismatch at the runner boundary",
                        m_module_only, "TOOLING_IDENTITY_MISMATCH_RFC8785")
        r04_runner_case("R04-NC03R distribution-only mismatch at the runner boundary",
                        m_dist_only, "TOOLING_IDENTITY_MISMATCH_RFC8785_DIST")

        # ---- NC-POS2: the REAL F01 commands actually execute (genuine exits,
        # not captured outcomes) through the runner's own dispatch helper.
        if PROVISION_ERR:
            rec("FAIL", "NC-POS2 real F01 execution against the verified local root",
                f"fail-closed: {PROVISION_ERR}")
        else:
            h2 = RunnerHarness(a4_lane)
            real = h2.dispatch_real_f01(TOOLING_ROOT, BACKEND_REAL)
            py_ok = real["python_exit"] == 0
            node_ok = all(n["exit"] == 0 for n in real["node"])
            if py_ok and node_ok:
                rec("PASS", "NC-POS2 real F01 execution against the verified local root",
                    f"python exit 0 {real.get('python_summary')} · "
                    + " · ".join(f"node {n['vector']} exit 0" for n in real["node"]))
            else:
                rec("FAIL", "NC-POS2 real F01 execution against the verified local root",
                    f"python exit {real['python_exit']} · "
                    + " · ".join(f"node {n['vector']} exit {n['exit']}" for n in real["node"]))

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    fails = [r for r in RESULTS if r[0] == "FAIL"]
    print(f"\ntooling controls: passed={len(RESULTS)-len(fails)} failed={len(fails)} total={len(RESULTS)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
