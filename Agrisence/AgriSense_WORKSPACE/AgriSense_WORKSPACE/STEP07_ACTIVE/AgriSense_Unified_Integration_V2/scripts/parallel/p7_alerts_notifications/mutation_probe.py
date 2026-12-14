"""Fail-and-restore causal mutation proof for the CP01 identity contract vector."""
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
EVIDENCE = ROOT / "docs/M3/parallel/P7-alerts-notifications/evidence/CP01"
RUNNER = HERE / "run_tests.py"
SOURCE = HERE / "adapter.py"
NODE = "test_adapter.AdapterTests.test_candidate_key_matches_contract_vector"
OLD = b'digest = hashlib.sha256(identity_bytes).hexdigest()'
MUTANT = b'digest = hashlib.sha256(identity_bytes + b"|P7-CP01-CAUSAL-MUTANT").hexdigest()'


def run_phase(label: str, junit: Path) -> subprocess.CompletedProcess:
    command = [sys.executable, str(RUNNER), "--test", NODE, "--junit", str(junit)]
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
    print(f"--- {label} ---")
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


def main() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    original = SOURCE.read_bytes()
    original_sha = hashlib.sha256(original).hexdigest()
    if original.count(OLD) != 1:
        print(f"CONTROL_ERROR=expected exactly one mutation anchor, got {original.count(OLD)}")
        return 2

    baseline = run_phase("BASELINE_PASS_REQUIRED", EVIDENCE / "mutation-baseline.junit.xml")
    if baseline.returncode != 0:
        print("CONTROL_ERROR=baseline target did not pass; mutant was not applied")
        return 3

    mutated = original.replace(OLD, MUTANT, 1)
    mutated_sha = hashlib.sha256(mutated).hexdigest()
    if mutated == original:
        print("CONTROL_ERROR=mutant did not change source bytes")
        return 4

    mutant_result = None
    restore_sha = None
    try:
        SOURCE.write_bytes(mutated)
        if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != mutated_sha:
            raise RuntimeError("mutant bytes did not persist exactly")
        mutant_result = run_phase("CAUSAL_MUTANT_MUST_FAIL", EVIDENCE / "mutation-mutant.junit.xml")
    finally:
        SOURCE.write_bytes(original)
        restore_sha = hashlib.sha256(SOURCE.read_bytes()).hexdigest()

    restored = run_phase("RESTORE_PASS_REQUIRED", EVIDENCE / "mutation-restored.junit.xml")
    mutant_output = (mutant_result.stdout + mutant_result.stderr) if mutant_result else ""
    causal_failure = (
        mutant_result is not None
        and mutant_result.returncode != 0
        and "FAIL: test_candidate_key_matches_contract_vector" in mutant_output
        and "AssertionError" in mutant_output
        and "ERROR: test_candidate_key_matches_contract_vector" not in mutant_output
    )
    restored_clean = restore_sha == original_sha and SOURCE.read_bytes() == original
    success = causal_failure and restored_clean and restored.returncode == 0
    print(f"MUTATION_ANCHOR={OLD.decode('ascii')}")
    print(f"MUTATION_REPLACEMENT={MUTANT.decode('ascii')}")
    print(f"ORIGINAL_SOURCE_SHA256={original_sha}")
    print(f"MUTANT_SOURCE_SHA256={mutated_sha}")
    print(f"RESTORED_SOURCE_SHA256={restore_sha}")
    print(f"CAUSAL_ASSERTION_FAILURE={str(causal_failure).upper()}")
    print(f"RESTORE_BYTE_IDENTITY={str(restored_clean).upper()}")
    print(f"RESTORE_TEST_PASS={str(restored.returncode == 0).upper()}")
    print(f"MUTATION_CONTROL_EXIT_CODE={0 if success else 1}")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
