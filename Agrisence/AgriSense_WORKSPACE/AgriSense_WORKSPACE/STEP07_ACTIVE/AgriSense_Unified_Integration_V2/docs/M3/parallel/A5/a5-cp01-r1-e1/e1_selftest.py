#!/usr/bin/env python3
"""A5-CP01-R1-E1 harness SELF-TESTS (lane-external).

Proves the evaluator is SENSITIVE before it is trusted on real controls:
  1. the canonical PASS fixtures evaluate to PASS (no false alarms);
  2. an NC02 run whose only signature is ..._RFC8785_DIST is NOT rejected by
     the forbidden module-signature check (the substring trap: the module
     signature is a literal prefix substring of the distribution signature);
  3. a negative control that ACCEPTS (exit 0) is caught;
  4. a negative control that DISPATCHES F01 is caught;
  5. a run that reaches the aggregate suite banner is caught;
  6. a missing log/exit file is caught as a logging failure.
Exit 0 = the evaluator behaved correctly on every fixture.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.join(HERE, "e1_evaluate.py")
CFG = os.path.join(HERE, "e1_config.json")

PASS_LINE = "# PREFLIGHT OWNERSHIP PASS: head=9243347933db branch=parallel/a5-offline-tooling origin=x baseline=d57dfd05 a5_start=40ed0c3f counts={} a5_delta={}\n"
PREFLIGHT_ONLY = "# --preflight-only: entry-point gate passed; no acceptance suite executed\n"
FAIL_LINE = "# PREFLIGHT OWNERSHIP FAIL: {sig}: {detail}\n"
NO_SUITE = "# no acceptance suite executed — the entry-point gate failed closed (C01)\n"
SUITE_BANNER = "# A4-06 run_all_checks — baseline d57dfd05 — offline; PHYSICAL_ACTUATION=NOT_AUTHORIZED\n# policy=STRICT_ACCEPTANCE\n"

CFG_JSON = json.load(open(CFG))
POS_ROOT = [c for c in CFG_JSON["controls"] if c["id"] == "E1-POS"][0]["tooling_root"]
POS_VENV = POS_ROOT + "/venv/bin/python"
# EXACT tracer frame (v3): argc=<a0|a1|a2...> argv_count=<n>
PROBE_LOG = (f'EXECVE pid=100 path=/bin/sh argc=/bin/sh|{POS_ROOT}/x/run_all_checks.py|--strict argv_count=3\n'
             f'EXECVE pid=101 path={POS_VENV} argc={POS_VENV}|-I|-c|<probe>|{POS_ROOT} argv_count=4\n')
F01_LOG = (f'EXECVE pid=200 path={POS_VENV} '
           f'argc={POS_VENV}|-I|/a4/conformance/tools/run_f01_reference_checks.py|/b|/a|--no-evidence argv_count=5\n')


def write_case(root, cid, exit_code, stdout, tracer, omit=None):
    """Fixtures use the evaluator's REAL flat naming: <run>/<id>.<suffix>."""
    for name, content in (("stdout.txt", stdout), ("stderr.txt", ""), ("exit.txt", f"{exit_code}\n"),
                          ("execs.log", tracer)):
        if name == omit:
            continue
        open(os.path.join(root, f"{cid}.{name}"), "w").write(content)


def run_eval(run_dir, out):
    p = subprocess.run([sys.executable, EVAL, CFG, run_dir, out], capture_output=True, text=True)
    data = json.load(open(out)) if os.path.exists(out) else {}
    per = {r["id"]: r for r in data.get("controls", [])}
    return p.returncode, per, data


def main():
    root = tempfile.mkdtemp(prefix="e1-selftest.")
    tests, failures = [], []

    def case(label, expect_eval_exit, mutate):
        """mutate(dir) rewrites fixtures; then evaluate and compare."""
        for cid in ("E1-POS", "E1-NC01", "E1-NC02"):
            for suf in ("stdout.txt", "stderr.txt", "exit.txt", "execs.log"):
                f = os.path.join(root, f"{cid}.{suf}")
                if os.path.exists(f):
                    os.remove(f)
        # canonical good fixtures
        write_case(root, "E1-POS", 0, PASS_LINE + PREFLIGHT_ONLY, PROBE_LOG)
        write_case(root, "E1-NC01", 2, FAIL_LINE.format(sig="TOOLING_IDENTITY_MISMATCH_RFC8785",
                                                        detail="imported rfc8785 module version '9.9.9' != pinned '0.1.4'") + NO_SUITE, PROBE_LOG)
        write_case(root, "E1-NC02", 2, FAIL_LINE.format(sig="TOOLING_IDENTITY_MISMATCH_RFC8785_DIST",
                                                        detail="installed rfc8785 distribution version '9.9.9' != pinned '0.1.4'") + NO_SUITE, PROBE_LOG)
        mutate(root)
        out = os.path.join(root, "eval.json")
        if os.path.exists(out):
            os.remove(out)
        rc, per, data = run_eval(root, out)
        ok = (rc == expect_eval_exit)
        tests.append({"case": label, "eval_exit": rc, "expected": expect_eval_exit,
                      "ok": ok, "statuses": {k: v.get("status") for k, v in per.items()}})
        if not ok:
            failures.append(label)
        return per

    case("1. canonical PASS fixtures -> PASS", 0, lambda r: None)

    per = case("2. NC02 with only *_DIST signature is not a forbidden-module hit", 0, lambda r: None)
    t2 = per.get("E1-NC02", {})
    if t2.get("forbidden_signature_hit"):
        failures.append("substring trap: forbidden check false-positived on the _DIST signature")
    if not t2.get("checks", {}).get("expected_signature_exact"):
        failures.append("substring trap: _DIST exact token not recognised")

    # 3. a negative ACCEPTS -> must FAIL evaluation
    def accept(r):
        write_case(r, "E1-NC01", 0, PASS_LINE + PREFLIGHT_ONLY, PROBE_LOG)
    per = case("3. negative control that accepts is caught", 1, accept)
    if per.get("E1-NC01", {}).get("status") != "FAIL":
        failures.append("accepted negative control NOT caught")

    # 4. a negative DISPATCHES F01 -> must FAIL evaluation
    def dispatch(r):
        write_case(r, "E1-NC02", 2, FAIL_LINE.format(sig="TOOLING_IDENTITY_MISMATCH_RFC8785_DIST", detail="x") + NO_SUITE, F01_LOG)
    per = case("4. observed F01 dispatch is caught", 1, dispatch)
    if per.get("E1-NC02", {}).get("f01_dispatch_observed", 0) != 1:
        failures.append("F01 dispatch NOT observed by the evaluator")
    if per.get("E1-NC02", {}).get("status") != "FAIL":
        failures.append("F01 dispatch did NOT fail the control")

    # 5. aggregate banner present -> must FAIL
    def banner(r):
        write_case(r, "E1-NC01", 2, FAIL_LINE.format(sig="TOOLING_IDENTITY_MISMATCH_RFC8785", detail="x") + SUITE_BANNER + NO_SUITE, PROBE_LOG)
    per = case("5. aggregate suite banner is caught", 1, banner)
    if per.get("E1-NC01", {}).get("status") != "FAIL":
        failures.append("suite banner NOT caught")

    # 6. missing logs -> logging failure
    def missing(r):
        write_case(r, "E1-NC02", 2, FAIL_LINE.format(sig="TOOLING_IDENTITY_MISMATCH_RFC8785_DIST", detail="x") + NO_SUITE, PROBE_LOG)
        os.remove(os.path.join(r, "E1-NC02.execs.log"))   # a truly MISSING log, not a stale one
    per = case("6. missing tracer log is a logging failure", 1, missing)
    if per.get("E1-NC02", {}).get("status") != "RESULT_MISSING":
        failures.append("missing log NOT caught")

    # 7. POS that does NOT reach preflight-only -> must FAIL
    def pos_truncated(r):
        write_case(r, "E1-POS", 0, PASS_LINE, PROBE_LOG)
    per = case("7. POS without the preflight-only boundary line is caught", 1, pos_truncated)
    if per.get("E1-POS", {}).get("status") != "FAIL":
        failures.append("POS truncated boundary NOT caught")

    shutil.rmtree(root, ignore_errors=True)
    print(json.dumps({"self_tests": tests, "failure_count": len(failures), "failures": failures,
                      "verdict": "SELF_TEST_PASS" if not failures else "SELF_TEST_FAIL"}, indent=1))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
