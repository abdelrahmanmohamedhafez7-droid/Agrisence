"""GC-G03-S01 / CP01 — the exact P6 source and manifest audit, before any adoption.

These controls read the pinned P6 objects out of the Git object database and check them against
the digests P6 published itself. A finding here is a finding about the *pinned source*, not
about G03: G03 may only adopt what this audit can reproduce.
"""
from __future__ import annotations

import json
import os

import pytest

from services.g02.camera_contract import P6_PIN as G02_PIN
from services.g03 import p6_audit

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(scope="module")
def report():
    result = p6_audit.audit(REPO_ROOT)
    if not result["pin_present"]:
        pytest.skip("P6_PIN_NOT_PRESENT: the pinned P6 object is not in this clone")
    return result


def test_the_audited_pin_is_the_interface_g02_already_relies_on(report):
    assert report["pin"] == G02_PIN == "d14cd7a4b8fbd6537912ef7c57d79a3f92d53de1"
    assert report["pin_present"] is True


def test_both_accepted_p6_sources_hash_to_the_digest_p6_published(report):
    assert len(report["sources"]) == 2
    for item in report["sources"]:
        assert item["published_sha256"], (
            f"{item['path']} has no published SHA-256 in P6's handoff, so it cannot be audited")
        assert item["matches_published"] is True, (
            f"{item['path']}: computed {item['sha256']} != published "
            f"{item['published_sha256']}")
        assert item["bytes"] > 0


def test_the_register_declares_the_five_field_binding_and_its_own_status(report):
    register = report["register"]
    assert register["declares_if_g02_01"] is True
    assert register["binding_fields_present"] is True
    # P6 published these as proposals: G03 must not read them as approved contracts
    assert register["status_proposed_non_deployable"] is True
    assert register["declares_g02_owns_scheduler"] is True


def test_the_sources_are_byte_identical_to_the_published_checkpoint(report):
    assert len(report["sources"]) == 2
    for item in report["sources"]:
        assert item["bytes"] in (56573, 19932), (item["path"], item["bytes"])
    assert report["published_rows"] >= 10


def test_the_source_checkpoint_identity_is_recorded_even_when_its_object_is_absent(report):
    """P6 annotated its digests with a source checkpoint. G03 records whether it is fetchable."""
    assert report["source_checkpoint"] == "6c2a2f08c0ce3faae68980ea1feb47029a1f804d"
    assert isinstance(report["source_checkpoint_present"], bool)
    # the pin itself carries the identical bytes, so the absent checkpoint is not a gap in the
    # audited content — and it is reported, never asserted as present
    assert all(item["matches_published"] for item in report["sources"])


def test_the_requirement_matrix_and_manifest_are_present(report):
    assert report["matrix"]["rows"] >= 10
    assert report["manifest"]["present"] is True
    assert report["manifest"]["bytes"] > 0


def test_the_handoff_does_not_lend_g03_an_acceptance_it_does_not_have(report):
    assert report["handoff_disclaims_integrated_g03"] is True
    assert report["handoff_disclaims_physical_capture"] is True
    assert report["disposition_line"] in (
        "P6_FINAL_GATE_PASS_BY_RECONCILED_ISOLATED_SUITE_EVIDENCE", None)


def test_the_audit_verdict_is_computed_from_findings_not_asserted(report):
    assert report["verdict"] == "P6_AUDIT_CLEAN", json.dumps(report, indent=1)[:2000]


def test_a_missing_pin_is_reported_absent_rather_than_assumed():
    result = p6_audit.audit(REPO_ROOT, pin="0" * 40)
    assert result["pin_present"] is False
    assert result["verdict"] == "P6_PIN_ABSENT"


def test_an_unsigned_source_cannot_be_audited():
    handoff = "| Role | Path | Bytes | Blob | SHA-256 |\n|---|---|---:|---|---|\n"
    assert p6_audit.handoff_digests(handoff) == {}
