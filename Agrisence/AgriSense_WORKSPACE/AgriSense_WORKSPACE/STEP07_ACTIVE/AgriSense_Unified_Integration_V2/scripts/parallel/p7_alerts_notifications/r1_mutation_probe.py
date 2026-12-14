"""CP01-R1 fail-and-restore causal controls for identity and scope comparison."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TEST_ROOT = ROOT / "tests/parallel/p7_alerts_notifications"
EVIDENCE = ROOT / "docs/M3/parallel/P7-alerts-notifications/evidence/R1"
RUNNER = HERE / "run_tests.py"

CAMPAIGNS = (
    {
        "name": "candidate_identity",
        "source": HERE / "adapter.py",
        "node": "test_adapter.AdapterTests.test_candidate_key_matches_contract_vector",
        "anchor": b'digest = hashlib.sha256(identity_bytes).hexdigest()',
        "mutant": b'digest = hashlib.sha256(identity_bytes + b"|P7-R1-IDENTITY-MUTANT").hexdigest()',
        "expected_failure": "FAIL: test_candidate_key_matches_contract_vector",
    },
    {
        "name": "trusted_scope",
        "source": HERE / "r1_seams.py",
        "node": "test_r1_seams.R1ScopeTests.test_each_scope_dimension_mismatch_is_rejected",
        "anchor": (b"if supplied_value != authoritative_value:\n"
                   b"            raise ScopeMismatch(dimension)"),
        "mutant": (b"if supplied_value != authoritative_value and dimension != \"farm_id\":\n"
                   b"            raise ScopeMismatch(dimension)"),
        "expected_failure": "FAIL: test_each_scope_dimension_mismatch_is_rejected",
    },
)


def _run_phase(campaign: dict, label: str, junit: Path) -> subprocess.CompletedProcess:
    command = [sys.executable, str(RUNNER), "--test", campaign["node"], "--junit", str(junit)]
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(
        command,
        cwd=TEST_ROOT,
        env=environment,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    print(f"--- {campaign['name']}:{label} ---")
    print(f"COMMAND={shlex.join(command)}")
    print(f"CWD={TEST_ROOT}")
    print(f"EXIT_CODE={result.returncode}")
    print("STDOUT_BEGIN")
    print(result.stdout, end="" if result.stdout.endswith("\n") else "\n")
    print("STDOUT_END")
    if result.stderr:
        print("STDERR_BEGIN")
        print(result.stderr, end="" if result.stderr.endswith("\n") else "\n")
        print("STDERR_END")
    return result


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_campaign(campaign: dict) -> bool:
    source = campaign["source"]
    original = source.read_bytes()
    original_sha = hashlib.sha256(original).hexdigest()
    anchor = campaign["anchor"]
    if original.count(anchor) != 1:
        print(f"CONTROL_ERROR={campaign['name']}: expected one mutation anchor, found {original.count(anchor)}")
        return False

    baseline = _run_phase(campaign, "BASELINE_PASS_REQUIRED",
                          EVIDENCE / f"r1-{campaign['name']}-baseline.junit.xml")
    if baseline.returncode != 0:
        print(f"CONTROL_ERROR={campaign['name']}: baseline target did not pass; mutation not applied")
        return False

    mutant = original.replace(anchor, campaign["mutant"], 1)
    mutant_sha = hashlib.sha256(mutant).hexdigest()
    if mutant == original:
        print(f"CONTROL_ERROR={campaign['name']}: mutant did not change source bytes")
        return False

    mutant_result = None
    restore_sha = None
    restore_error = None
    try:
        source.write_bytes(mutant)
        if source.read_bytes() != mutant or _sha256(source) != mutant_sha:
            raise RuntimeError("mutant bytes did not persist exactly")
        mutant_result = _run_phase(campaign, "CAUSAL_MUTANT_MUST_FAIL",
                                   EVIDENCE / f"r1-{campaign['name']}-mutant.junit.xml")
    finally:
        try:
            source.write_bytes(original)
            restored_bytes = source.read_bytes()
            restore_sha = hashlib.sha256(restored_bytes).hexdigest()
            if restored_bytes != original:
                restore_error = "restored bytes differ from original"
        except Exception as exc:  # preserve a visible control failure while attempting safe cleanup
            restore_error = f"restore raised {type(exc).__name__}: {exc}"

    restored = _run_phase(campaign, "RESTORE_PASS_REQUIRED",
                          EVIDENCE / f"r1-{campaign['name']}-restored.junit.xml")
    mutant_output = (mutant_result.stdout + mutant_result.stderr) if mutant_result else ""
    causal_failure = (
        mutant_result is not None
        and mutant_result.returncode != 0
        and campaign["expected_failure"] in mutant_output
        and "AssertionError" in mutant_output
        and "ERROR: " + campaign["expected_failure"].removeprefix("FAIL: ") not in mutant_output
    )
    restored_clean = restore_error is None and restore_sha == original_sha and source.read_bytes() == original
    success = causal_failure and restored_clean and restored.returncode == 0
    print(f"SOURCE={source}")
    print(f"TARGET={campaign['node']}")
    print(f"MUTATION_ANCHOR={anchor!r}")
    print(f"MUTATION_REPLACEMENT={campaign['mutant']!r}")
    print(f"ORIGINAL_SOURCE_SHA256={original_sha}")
    print(f"MUTANT_SOURCE_SHA256={mutant_sha}")
    print(f"RESTORED_SOURCE_SHA256={restore_sha}")
    print(f"RESTORE_ERROR={restore_error or 'NONE'}")
    print(f"CAUSAL_ASSERTION_FAILURE={str(causal_failure).upper()}")
    print(f"RESTORE_BYTE_IDENTITY={str(restored_clean).upper()}")
    print(f"RESTORE_TEST_PASS={str(restored.returncode == 0).upper()}")
    print(f"CAMPAIGN_EXIT_CODE={0 if success else 1}")
    return success


def main() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    results = [_run_campaign(campaign) for campaign in CAMPAIGNS]
    success = all(results)
    print(f"R1_MUTATION_CAMPAIGNS={len(results)}")
    print(f"R1_MUTATION_CAMPAIGNS_PASSED={sum(results)}")
    print(f"R1_MUTATION_CONTROL_EXIT_CODE={0 if success else 1}")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
