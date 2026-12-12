"""Pytest conformance suite for AgriSense P2-flutter CP02A."""
from __future__ import annotations

from pathlib import Path

from validate_cp02a import (
    run_cp02a_negative_controls,
    validate_design_tokens_and_contrast,
    validate_journeys_and_screens,
    validate_localization_contract,
    validate_required_cp02a_docs,
)

P2_ROOT = Path(__file__).resolve().parents[1]


def test_design_tokens_parity_and_wcag_contrast():
    res = validate_design_tokens_and_contrast(P2_ROOT)
    assert res["semantic_tokens_per_theme"] >= 35
    assert res["contrast_checks_passed"] >= 20


def test_localization_en_ar_and_2x2_matrix():
    res = validate_localization_contract(P2_ROOT)
    assert res["localization_key_count"] >= 30


def test_six_journeys_and_40_screens():
    res = validate_journeys_and_screens(P2_ROOT)
    assert res["journey_count"] == 6
    assert res["screen_count"] == 40
    assert res["proposed_contract_count"] >= 20


def test_required_cp02a_documents():
    res = validate_required_cp02a_docs(P2_ROOT)
    assert res["required_docs_checked"] == 7


def test_cp02a_eight_negative_controls():
    res = run_cp02a_negative_controls(P2_ROOT)
    assert all(v["caught"] for v in res.values())
    assert set(res.keys()) == {
        "unknown_screen_to_endpoint_mapping",
        "duplicate_screen_id",
        "missing_arabic_localization",
        "missing_dark_theme_token",
        "unapproved_production_exposure",
        "open_field_ventilation_exposure",
        "pre_plant_actuation",
        "camera_receipt_falsely_inference_success",
    }
