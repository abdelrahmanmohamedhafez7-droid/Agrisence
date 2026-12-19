"""GC-G03-S02 / CP02.4 — the A06 population extended, and the record that proves it ran.

CP01's qualification was 78 local controls in a runtime without a model. CP02 has to say more
than that without pretending CP01 said less than it did. Three things are therefore proven here:

* CP01's record is *preserved*: its digest is still the published digest, byte for byte;
* the CP02 record is *additive*: its own protocol, its own suites, the CP01 record referenced by
  digest and described with its narrower scope;
* the qualification *refuses* to qualify when the evidence does not hold: a red required suite,
  an operation observed but never declared, an executed model that scored bytes other than the
  stored ones, or a modified CP01 record.

The last control executes the CP02 census for real in this runtime (once; the full suite runs via
the script) and checks the declared/observed/delegated reconciliation against what the code
actually declares.
"""
from __future__ import annotations

import hashlib
import json
import os

import pytest

from services.g03 import qualification_cp02 as Q
from services.g03.constants import DECLARED_OPERATIONS, EXECUTION_ACTUAL, EXECUTION_SYNTHETIC

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EVIDENCE = os.path.join(REPO_ROOT, "docs", "M3", "central_integration", "evidence", "g03")


def _green(tests: int = 3) -> dict:
    return {"selector": "tests/g03/test_placeholder.py", "exit_code": 0, "tests": tests,
            "failures": 0, "errors": 0, "skipped": 0, "passed": True}


def _red() -> dict:
    return {"selector": "tests/g03/test_placeholder.py", "exit_code": 1, "tests": 3,
            "failures": 1, "errors": 0, "skipped": 0, "passed": False}


def _stub_lifecycle(**overrides) -> dict:
    base = {
        "census": {"campaign_id": "g03-a06-native-cp02",
                   "operations": {"g03-state-read": 4, "g03-state-write": 3},
                   "observed_operation_count": 7, "undeclared_operations": [],
                   "paths": ["g03.sqlite3"], "verdict": "CENSUS_CLEAN"},
        "qualification": {"campaign_id": "g03-a06-native-cp02",
                          "operations": {"g03-state-read": 4, "g03-state-write": 3},
                          "observed_operation_count": 7, "undeclared_operations": [],
                          "declared_operations": list(DECLARED_OPERATIONS),
                          "verdict": "CENSUS_CLEAN"},
        "failure_cases": [
            {"case": "unknown_request", "refused": True, "code": "REQUEST_NOT_FOUND"},
            {"case": "oversized_body", "refused": True, "code": "RAW_BYTES_OVER_LIMIT"},
            {"case": "revoked_principal", "refused": True, "code": "AUTHORITY_REVOKED"}],
        "capture_id": "capture:job-1", "receipt_id": "rcpt-1", "inference_job_id": "infjob-1",
        "drain_state": "SUCCEEDED", "execution_class": EXECUTION_ACTUAL,
        "status_state": "available", "status_reason": None,
        "label": "Gummy_Stem_Blight", "confidence": 56.5, "confidence_unit": "percent",
        "image_sha256": "a" * 64, "stored_bytes_sha256": "a" * 64,
        "prediction_provenance": {
            "model_version": "cucumber-model-v1.0.0", "class_map_sha256": "b" * 64,
            "policy_sha256": "c" * 64, "package_manifest_sha256": "d" * 64,
            "release_status": "development_only_external_validation_pending",
            "model_qualification_claimed": False, "raw_status": "accepted"},
        "runtime_identity": {"python": "3.11.2", "device": "cpu", "deviations": [],
                             "qualified_by_pin": True},
        "registry_pin": {"version": "cucumber-model-v1.0.0",
                         "release_status": "development_only_external_validation_pending"},
        "attribution": {"capture_id": "capture:job-1", "receipt_id": "rcpt-1",
                        "inference_job_id": "infjob-1", "attempt": 1, "fencing_token": 1,
                        "worker_id": "w", "lease_id": "l"},
        "reconcile": {"receipts": 1, "results": 1, "orphan_objects": [], "missing_objects": [],
                      "corrupt_objects": [], "objects_present": 1, "rows_with_objects": 1,
                      "conflicts": [], "orphan_attempts": [], "receipts_without_jobs": []},
    }
    base.update(overrides)
    return base


@pytest.fixture()
def evidence(tmp_path):
    """A private evidence directory holding a byte-identical copy of the CP01 record."""
    directory = tmp_path / "evidence"
    directory.mkdir()
    source = os.path.join(EVIDENCE, Q.CP01_RECORD_NAME)
    assert os.path.isfile(source), "the published CP01 record must be present"
    with open(source, "rb") as handle:
        payload = handle.read()
    (directory / Q.CP01_RECORD_NAME).write_bytes(payload)
    return str(directory)


def _qualify(evidence_dir, *, lifecycle=None, monkeypatch=None, **suite_overrides):
    if monkeypatch is not None:
        monkeypatch.setattr(Q, "cp02_lifecycle_census",
                            lambda repo_root: lifecycle or _stub_lifecycle())
    runs = {}

    def runner(selector, path):
        name = os.path.basename(path).replace(".xml", "")
        runs[selector] = suite_overrides.get(name, _green())
        return runs[selector]

    return Q.qualify_cp02(REPO_ROOT, evidence_dir, strict=False, runner=runner)


# --------------------------------------------------------------------------- #
# 1. CP01's record is preserved, not rewritten
# --------------------------------------------------------------------------- #
def test_the_published_cp01_record_is_byte_identical_to_its_publication():
    path = os.path.join(EVIDENCE, Q.CP01_RECORD_NAME)
    assert os.path.isfile(path)
    with open(path, "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    assert digest == Q.CP01_RECORD_SHA256
    reference = Q.preserved_cp01_record(REPO_ROOT, EVIDENCE)
    assert reference["unchanged_since_publication"] is True
    assert reference["scope"] and "narrower" in reference["scope"]


def test_the_cp02_record_references_the_cp01_record_and_adds_its_own_suites(evidence, monkeypatch):
    record = _qualify(evidence, monkeypatch=monkeypatch)
    assert record["protocol"] == "g03-a06-native/2.0"
    assert record["cp01_record"]["unchanged_since_publication"] is True
    assert record["cp01_record"]["sha256"] == Q.CP01_RECORD_SHA256
    assert record["cp01_record"]["scope"]
    # the CP02 record is a different file: the CP01 file was not overwritten
    assert os.path.basename(record["record_path"]) != Q.CP01_RECORD_NAME
    with open(os.path.join(evidence, Q.CP01_RECORD_NAME), "rb") as handle:
        assert hashlib.sha256(handle.read()).hexdigest() == Q.CP01_RECORD_SHA256
    # the S02 suites are required evidence in their own right
    for name in ("g03_s02_authority_ordering", "g03_s02_durability", "g03_s02_model_runtime"):
        assert name in record["suites"]
    assert record["verdict"] == "A06_NATIVE_QUALIFIED_CP02", record["findings"]


# --------------------------------------------------------------------------- #
# 2. the qualification refuses to qualify when the evidence does not hold
# --------------------------------------------------------------------------- #
def test_a_red_required_suite_blocks_the_verdict(evidence, monkeypatch):
    record = _qualify(evidence, monkeypatch=monkeypatch,
                      **{"g03_s02_durability": _red()})
    assert record["verdict"] == "A06_NATIVE_FINDINGS"
    assert any("g03_s02_durability" in finding for finding in record["findings"])


def test_an_undeclared_operation_blocks_the_verdict(evidence, monkeypatch):
    poisoned = _stub_lifecycle()
    poisoned["qualification"]["undeclared_operations"] = ["g03-undeclared-write"]
    poisoned["qualification"]["operations"]["g03-undeclared-write"] = 2
    record = _qualify(evidence, monkeypatch=monkeypatch, lifecycle=poisoned)
    assert record["verdict"] == "A06_NATIVE_FINDINGS"
    assert "OPERATION_RECONCILIATION_INCONSISTENT" in record["findings"]


def test_an_executed_model_is_only_accepted_with_byte_exact_attribution(evidence, monkeypatch):
    mismatched = _stub_lifecycle(image_sha256="e" * 64)
    record = _qualify(evidence, monkeypatch=monkeypatch, lifecycle=mismatched)
    assert record["verdict"] == "A06_NATIVE_FINDINGS"
    assert "EXECUTED_MODEL_SCORED_BYTES_THAT_ARE_NOT_THE_STORED_BYTES" in record["findings"]

    unqualified_claim = _stub_lifecycle(prediction_provenance={
        **_stub_lifecycle()["prediction_provenance"],
        "model_qualification_claimed": True})
    record = _qualify(evidence, monkeypatch=monkeypatch, lifecycle=unqualified_claim)
    assert "EXECUTED_MODEL_IMPLIED_A_QUALIFICATION" in record["findings"]

    disguised_synthetic = _stub_lifecycle(execution_class=EXECUTION_SYNTHETIC)
    record = _qualify(evidence, monkeypatch=monkeypatch, lifecycle=disguised_synthetic)
    # a synthetic run is not an execution: it must not carry a label either
    assert record["approved_model_executed"] is False
    assert "LABEL_PRESENT_WITHOUT_AN_APPROVED_EXECUTION" in record["findings"]


def test_a_modified_cp01_record_blocks_the_verdict(evidence, monkeypatch):
    path = os.path.join(evidence, Q.CP01_RECORD_NAME)
    with open(path, "rb") as handle:
        payload = handle.read()
    (evidence and open(path, "wb")).write(payload.replace(b"{", b"{ ", 1))
    record = _qualify(evidence, monkeypatch=monkeypatch)
    assert record["verdict"] == "A06_NATIVE_FINDINGS"
    assert "CP01_RECORD_MODIFIED_OR_ABSENT" in record["findings"]


def test_an_unexecuted_model_must_state_why_and_must_not_carry_a_label(evidence, monkeypatch):
    honest = _stub_lifecycle(execution_class=None, label=None, confidence=None,
                             drain_state="UNAVAILABLE_OR_DEGRADED",
                             status_state="unavailable",
                             status_reason="MODEL_RUNTIME_UNAVAILABLE",
                             prediction_provenance={})
    record = _qualify(evidence, monkeypatch=monkeypatch, lifecycle=honest)
    assert record["verdict"] == "A06_NATIVE_QUALIFIED_CP02", record["findings"]
    assert record["approved_model_executed"] is False
    assert record["unexecuted_reason"] == "MODEL_RUNTIME_UNAVAILABLE"

    silent = _stub_lifecycle(execution_class=None, label=None, drain_state=None,
                             status_reason=None, prediction_provenance={})
    record = _qualify(evidence, monkeypatch=monkeypatch, lifecycle=silent)
    assert "UNAVAILABLE_WITHOUT_A_REASON" in record["findings"]


# --------------------------------------------------------------------------- #
# 3. the real census, executed once in this runtime
# --------------------------------------------------------------------------- #
def test_the_real_census_observes_only_declared_operations_and_executes_the_model():
    census = Q.cp02_lifecycle_census(REPO_ROOT)
    # the population includes the refusal paths, each with its own stated cause
    cases = {case["case"]: case for case in census["failure_cases"]}
    assert set(cases) == {"unknown_request", "oversized_body", "revoked_principal"}
    assert cases["unknown_request"]["code"] == "REQUEST_NOT_FOUND"
    assert cases["oversized_body"]["code"] == "RAW_BYTES_OVER_LIMIT"
    assert cases["revoked_principal"]["code"] == "AUTHORITY_REVOKED"
    assert all(case["refused"] for case in cases.values())
    assert census["qualification"]["verdict"] == "CENSUS_CLEAN", census["census"]
    observed = set(census["census"]["operations"])
    assert observed
    assert observed <= set(DECLARED_OPERATIONS), observed - set(DECLARED_OPERATIONS)
    # the approved package either executed, or the state is honestly degraded with a reason
    if census["execution_class"] == EXECUTION_ACTUAL:
        assert census["image_sha256"] == census["stored_bytes_sha256"]
        assert census["prediction_provenance"]["model_qualification_claimed"] is False
        assert census["runtime_identity"]["deviations"] is not None
        assert census["attribution"]["fencing_token"] >= 1
        assert census["reconcile"]["results"] == 1
    else:
        assert census["label"] is None
        assert census["status_reason"]


def test_the_reconciliation_names_what_only_cp02_observes():
    reconciliation = Q._operation_reconciliation(
        {"operations": {"g03-state-read": 2}, "declared_operations": list(DECLARED_OPERATIONS),
         "undeclared_operations": [], "verdict": "CENSUS_CLEAN"}, {"present": False})
    assert reconciliation["consistent"] is True
    assert reconciliation["observed"] == ["g03-state-read"]
    assert reconciliation["delegated"] == sorted(
        set(DECLARED_OPERATIONS) - {"g03-state-read"})
    assert reconciliation["observed_only_in_cp02"] == ["g03-state-read"]
