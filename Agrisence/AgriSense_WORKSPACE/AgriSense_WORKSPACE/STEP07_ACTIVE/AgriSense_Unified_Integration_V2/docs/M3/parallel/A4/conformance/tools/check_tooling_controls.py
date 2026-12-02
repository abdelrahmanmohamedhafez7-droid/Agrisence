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

Provisioning uses the network ONLY for the documented lightweight restoration
(pinned wheel + pinned canonicalizer). If provisioning is impossible, every
provisioning-dependent control FAILS CLOSED with TOOLING_PROVISION_FAILED —
strict acceptance must never pass without the exact tooling.

Run: python3 check_tooling_controls.py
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
                               SIG_MANIFEST_IDENTITY_MISMATCH, SIG_MISSING_NODE)
from strict_policy import (apply_strict_policy, verify_required_evidence,  # noqa: E402
                           SIG_STRICT_SKIP, SIG_STRICT_CHECKER_FAIL,
                           SIG_EVIDENCE_MISSING, SIG_EVIDENCE_INVALID)

RESULTS: list[tuple[str, str, str]] = []
PROVISION_ERR = ""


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


def main() -> int:
    global PROVISION_ERR
    tmp = Path(tempfile.mkdtemp(prefix="a4-tooling-ctl-"))
    try:
        # ---- provision one genuine isolated root (documented lightweight provisioning) ----
        prov_root = tmp / "provisioned"
        p = provision(prov_root)
        if p != 0:
            PROVISION_ERR = f"provisioning exited {p} (network or pinned-artifact failure)"
        else:
            ok, issues = verify_tooling(prov_root, strict=True)
            if not ok:
                PROVISION_ERR = f"provisioned root fails verification: {issues}"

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

        # T09 provisioner refuses non-empty root without --force
        if PROVISION_ERR:
            rec("FAIL", "T09 provisioner refuses non-empty root", f"fail-closed: {PROVISION_ERR}")
        else:
            import subprocess
            r = subprocess.run([sys.executable, str(Path(__file__).parent / "provision_tooling.py"),
                                "--tooling-root", str(prov_root)], capture_output=True, text=True)
            if r.returncode == 2 and "REFUSED" in r.stderr:
                rec("PASS", "T09 provisioner refuses non-empty root", "exit 2 REFUSED")
            else:
                rec("FAIL", "T09 provisioner refuses non-empty root", f"exit={r.returncode} stderr={r.stderr[:120]}")

        # T10 missing tooling manifest (provenance record absent)
        if PROVISION_ERR:
            rec("FAIL", "T10 missing tooling manifest", f"fail-closed: {PROVISION_ERR}")
        else:
            r7 = tmp / "t10-nomanifest"
            shutil.copytree(prov_root, r7)
            (r7 / "tooling-manifest.json").unlink()
            expect_issue("T10 missing tooling manifest", "TOOLING_MANIFEST_MISSING", r7)

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    fails = [r for r in RESULTS if r[0] == "FAIL"]
    print(f"\ntooling controls: passed={len(RESULTS)-len(fails)} failed={len(fails)} total={len(RESULTS)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
