"""Pytest conformance suite for AgriSense P2-flutter CP01-R4."""
from __future__ import annotations

from pathlib import Path
import subprocess

from validate_cp01_r4 import (
    run_negative_controls,
    validate_all_json_files,
    validate_artifact_manifest,
    validate_credentials_and_scope,
    validate_endpoint_inventory,
    validate_fixtures,
    validate_historical_r4_transfer_inventory,
    validate_original_evidence_preservation,
    validate_schemas,
    validate_source_identities,
    validate_transfer_inventory,
)

P2_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(
    subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=str(P2_ROOT), text=True).strip()
)


def test_original_cp01_evidence_preserved():
    res = validate_original_evidence_preservation(P2_ROOT, REPO_ROOT)
    assert res["preserved_files_checked"] >= 50


def test_historical_r4_transfer_inventory():
    res = validate_historical_r4_transfer_inventory(P2_ROOT, REPO_ROOT)
    assert res["historical_r4_transfer_files"] == 33


def test_zero_production_eligible_routes():
    import json
    inv = json.loads((P2_ROOT / "contracts/endpoint-inventory.json").read_text())
    all_eps = inv["operations"] + inv["source_only_routes"]
    assert len(all_eps) == 57
    assert sum(1 for e in all_eps if e["verification"]["ui_exposure_eligible_for_production"]) == 0


def test_source_pins_and_tree():
    res = validate_source_identities(P2_ROOT, REPO_ROOT)
    assert res["pinned_source_blobs"] == 15


def test_endpoint_inventory_57_routes():
    res = validate_endpoint_inventory(P2_ROOT, REPO_ROOT)
    assert res == {"endpoint_count": 57, "visible_count": 56, "hidden_count": 1}


def test_schemas_match_openapi():
    res = validate_schemas(P2_ROOT)
    assert res["schema_count"] == 22


def test_current_fixtures_provenance_and_hashes():
    res = validate_fixtures(P2_ROOT)
    assert res["fixture_count"] == 9


def test_all_json_files_valid():
    res = validate_all_json_files(P2_ROOT)
    assert res["json_files_parsed"] >= 45


def test_artifact_manifest_integrity():
    res = validate_artifact_manifest(P2_ROOT)
    assert res["manifest_entries"] >= 60


def test_credentials_and_exclusive_p2_scope():
    res = validate_credentials_and_scope(P2_ROOT, REPO_ROOT)
    assert res["files_scanned_for_credentials"] >= 60


def test_transfer_inventory_integrity():
    res = validate_transfer_inventory(P2_ROOT, REPO_ROOT)
    assert res["transfer_inventory_files"] >= 1


def test_negative_controls_in_isolated_copies():
    res = run_negative_controls(P2_ROOT)
    assert all(item["caught"] for item in res.values())
    assert set(res.keys()) == {
        "duplicate_endpoint_id",
        "incorrect_fixture_provenance",
        "incorrect_manifest_hash",
        "unclassified_proposed_live_capability",
        "unapproved_production_exposure_candidate_route",
    }
