#!/usr/bin/env python3
"""Durable CP02A design & architecture conformance validator for AgriSense P2-flutter."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from validate_cp01_r4 import (
    ValidationFailure,
    run_all as run_cp01_r4_checks,
)

REQUIRED_JOURNEYS = {"J1", "J2", "J3", "J4", "J5", "J6"}
PREPLANT_JOURNEYS = {"J1", "J2", "J4", "J5"}
OPEN_FIELD_JOURNEYS = {"J1", "J2", "J3"}
REQUIRED_STATES = {
    "loading",
    "empty",
    "stale",
    "unknown",
    "degraded",
    "unsupported",
    "offline",
    "unauthorized",
    "error_and_retry",
}
ALLOWED_AVAIL_STATES = {
    "CURRENT_OBSERVED_BOUNDED_RESPONSE",
    "CURRENT_SOURCE_BACKED_CANDIDATE",
    "SIMULATION_ONLY",
    "PROPOSED_MOCK_ONLY",
    "BLOCKED",
    "NOT_APPLICABLE",
}
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValidationFailure(f"Invalid JSON in {path}: {exc}") from exc


def _srgb_to_lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _rel_lum(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    return 0.2126 * _srgb_to_lin(r) + 0.7152 * _srgb_to_lin(g) + 0.0722 * _srgb_to_lin(b)


def _contrast(c1: str, c2: str) -> float:
    l1, l2 = _rel_lum(c1), _rel_lum(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


def validate_design_tokens_and_contrast(p2_root: Path) -> dict:
    tok = _load_json(p2_root / "design" / "design-tokens.json")
    themes = tok.get("themes", {})
    light = themes.get("light", {})
    dark = themes.get("dark", {})

    if not light or not dark:
        raise ValidationFailure("Missing light or dark theme tokens")
    if set(light.keys()) != set(dark.keys()):
        missing_dark = sorted(set(light.keys()) - set(dark.keys()))
        missing_light = sorted(set(dark.keys()) - set(light.keys()))
        raise ValidationFailure(f"Light/dark token parity mismatch: missing_dark={missing_dark}, missing_light={missing_light}")

    for tname, tmap in (("light", light), ("dark", dark)):
        for k, val in tmap.items():
            if not isinstance(val, str) or not HEX_RE.match(val):
                raise ValidationFailure(f"Invalid hex token {tname}.{k}={val!r}")

    checks = tok.get("contrast_checks", [])
    if len(checks) < 20:
        raise ValidationFailure("Expected >=20 contrast checks in design-tokens.json")

    for chk in checks:
        tmap = themes[chk["theme"]]
        fg = tmap[chk["fg"]]
        bg = tmap[chk["bg"]]
        actual = _contrast(fg, bg)
        if abs(actual - chk["calculated_ratio"]) > 0.02:
            raise ValidationFailure(
                f"Contrast ratio mismatch on {chk['id']}: actual={actual}, recorded={chk['calculated_ratio']}"
            )
        if actual < chk["min_required"]:
            raise ValidationFailure(
                f"Contrast check failed WCAG minimum on {chk['id']}: {actual} < {chk['min_required']}"
            )

    return {"semantic_tokens_per_theme": len(light), "contrast_checks_passed": len(checks)}


def validate_localization_contract(p2_root: Path) -> dict:
    loc = _load_json(p2_root / "design" / "localization-contract.json")
    locales = {x["code"] for x in loc.get("supported_locales", [])}
    if locales != {"en", "ar"}:
        raise ValidationFailure(f"Expected supported_locales {{'en', 'ar'}}, got {locales}")
    if loc.get("preference_independence", {}).get("language_independent_from_theme") is not True:
        raise ValidationFailure("language_independent_from_theme must be true")
    matrix = set(loc.get("preference_independence", {}).get("required_verification_matrix", []))
    if matrix != {"en_light", "en_dark", "ar_light", "ar_dark"}:
        raise ValidationFailure(f"Invalid 2x2 matrix: {matrix}")

    keys = loc.get("localization_keys", {})
    if len(keys) < 30:
        raise ValidationFailure("Expected >=30 localization keys")
    for k, entry in keys.items():
        en = entry.get("en", "")
        ar = entry.get("ar", "")
        if not isinstance(en, str) or not en.strip():
            raise ValidationFailure(f"Missing English localization for key {k}")
        if not isinstance(ar, str) or not ar.strip():
            raise ValidationFailure(f"Missing Arabic localization for key {k}")
        if not any("\u0600" <= ch <= "\u06ff" for ch in ar):
            raise ValidationFailure(f"Arabic localization for key {k} lacks Arabic characters: {ar!r}")

    return {"localization_key_count": len(keys)}


def validate_journeys_and_screens(p2_root: Path) -> dict:
    inv = _load_json(p2_root / "contracts" / "endpoint-inventory.json")
    valid_ep_ids = {e["endpoint_id"] for e in inv["operations"] + inv["source_only_routes"]}

    jmap = _load_json(p2_root / "design" / "journey-screen-map.json")
    sdoc = _load_json(p2_root / "design" / "screen-contracts.json")
    proposed_catalog = sdoc.get("proposed_future_contracts", {})
    screens = sdoc.get("screens", [])

    if sdoc.get("production_exposure_approved_count") != 0:
        raise ValidationFailure("screen-contracts.json production_exposure_approved_count must be 0")

    # Screen validations
    seen_sids = set()
    screens_by_id = {}
    for scr in screens:
        sid = scr.get("screen_id")
        if not sid or sid in seen_sids:
            raise ValidationFailure(f"Duplicate or empty screen_id: {sid!r}")
        seen_sids.add(sid)
        screens_by_id[sid] = scr

        if scr.get("production_exposure_approved") is not False:
            raise ValidationFailure(f"Unapproved production exposure on screen {sid}")

        avail = scr.get("feature_availability_state")
        if avail not in ALLOWED_AVAIL_STATES:
            raise ValidationFailure(f"Invalid feature_availability_state {avail!r} on {sid}")

        for eid in scr.get("current_endpoint_ids", []):
            if eid not in valid_ep_ids:
                raise ValidationFailure(f"Unknown screen-to-endpoint mapping {eid!r} on {sid}")

        for pid in scr.get("proposed_contract_ids", []):
            if pid not in proposed_catalog:
                raise ValidationFailure(f"Unknown proposed_contract_id {pid!r} on {sid}")
            if proposed_catalog[pid].get("status") != "PROPOSED_MOCK_ONLY":
                raise ValidationFailure(f"Proposed contract {pid} must be PROPOSED_MOCK_ONLY")

        states = scr.get("states", {})
        if set(states.keys()) != REQUIRED_STATES:
            raise ValidationFailure(f"Missing required states on {sid}: {REQUIRED_STATES - set(states.keys())}")
        for st_name, st_val in states.items():
            if not isinstance(st_val, str) or not st_val.strip():
                raise ValidationFailure(f"Empty state {st_name} on {sid}")

        inv_flags = scr.get("safety_invariants", {})
        if inv_flags.get("allow_preplant_actuation") is not False:
            raise ValidationFailure(f"Pre-plant actuation allowed on {sid}")
        if inv_flags.get("allow_open_field_ventilation") is not False:
            raise ValidationFailure(f"Open-field ventilation allowed on {sid}")
        if inv_flags.get("window_a_and_b_independent") is not True:
            raise ValidationFailure(f"Window A/B independence violated on {sid}")
        if inv_flags.get("camera_upload_separate_from_inference") is not True:
            raise ValidationFailure(f"Camera upload/inference separation violated on {sid}")
        if inv_flags.get("silent_mock_fallback_forbidden") is not True:
            raise ValidationFailure(f"Silent mock fallback rule missing on {sid}")

        # Semantic safety checks by family
        if scr.get("family") == "C_PRE_PLANTING":
            if any("pump" in e or "vent" in e for e in scr.get("current_endpoint_ids", [])):
                raise ValidationFailure(f"Pre-planting screen {sid} references pump/vent endpoint")
            if any("PUMP" in p or "VENT" in p for p in scr.get("proposed_contract_ids", [])):
                raise ValidationFailure(f"Pre-planting screen {sid} references pump/vent proposed contract")

        if scr.get("family") == "F_GREENHOUSE_VENTILATION":
            if set(scr.get("applicable_journeys", [])) & OPEN_FIELD_JOURNEYS:
                raise ValidationFailure(f"Open-field journey exposed on ventilation screen {sid}")

        if sid == "SCR-G02":
            if "ep_v1_disease_predict_post" in scr.get("current_endpoint_ids", []) or "ep_v1_rules_5_evaluate_post" in scr.get("current_endpoint_ids", []):
                raise ValidationFailure("SCR-G02 upload receipt falsely invokes disease inference")

    if "SCR-F02" not in screens_by_id or "SCR-F03" not in screens_by_id:
        raise ValidationFailure("Missing separate Window A (SCR-F02) or Window B (SCR-F03) screens")
    if "SCR-G02" not in screens_by_id or "SCR-G03" not in screens_by_id:
        raise ValidationFailure("Missing separate Upload Receipt (SCR-G02) or Inference (SCR-G03) screens")

    # Verify screens/ family markdowns mention every screen_id
    screens_text = "\n".join(
        p.read_text(encoding="utf-8") for p in sorted((p2_root / "screens").glob("family-*.md"))
    )
    missing_md = sorted(sid for sid in screens_by_id if sid not in screens_text)
    if missing_md:
        raise ValidationFailure(f"Screen IDs missing from screens/family-*.md: {missing_md}")

    # Journey validations
    journeys = jmap.get("journeys", [])
    jids = {j["journey_id"] for j in journeys}
    if jids != REQUIRED_JOURNEYS:
        raise ValidationFailure(f"Expected journeys J1-J6, got {jids}")

    for j in journeys:
        jid = j["journey_id"]
        if j.get("allow_preplant_actuation") is not False:
            raise ValidationFailure(f"Pre-plant actuation allowed on journey {jid}")
        if jid in OPEN_FIELD_JOURNEYS and j.get("allow_greenhouse_ventilation") is not False:
            raise ValidationFailure(f"Open-field ventilation allowed on journey {jid}")
        for sid in j.get("navigation_sequence", []):
            if sid not in screens_by_id:
                raise ValidationFailure(f"Journey {jid} navigation references unknown screen {sid}")
            if jid in OPEN_FIELD_JOURNEYS and screens_by_id[sid].get("family") == "F_GREENHOUSE_VENTILATION":
                raise ValidationFailure(f"Open-field journey {jid} navigates to ventilation screen {sid}")
            if jid in PREPLANT_JOURNEYS and screens_by_id[sid].get("family") in {"E_IRRIGATION", "F_GREENHOUSE_VENTILATION"}:
                raise ValidationFailure(f"Pre-plant journey {jid} navigates to actuation family {sid}")
        for eid in j.get("current_endpoint_ids", []):
            if eid not in valid_ep_ids:
                raise ValidationFailure(f"Journey {jid} references unknown endpoint {eid}")

    return {"journey_count": len(journeys), "screen_count": len(screens), "proposed_contract_count": len(proposed_catalog)}


def validate_required_cp02a_docs(p2_root: Path) -> dict:
    required_docs = [
        "architecture/FLUTTER_APPLICATION_ARCHITECTURE.md",
        "DESIGN_SYSTEM_AR_EN.md",
        "design/NAVIGATION_AND_USER_FLOWS.md",
        "SCREEN_FLOW_AND_CONFORMANCE_MATRIX.md",
        "FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md",
        "evidence/cp01-final-review/cp01-production-flag-correction.json",
        "evidence/cp01-final-review/cp01-final-review-note.md",
    ]
    for rel in required_docs:
        p = p2_root / rel
        if not p.is_file() or p.stat().st_size < 100:
            raise ValidationFailure(f"Missing or empty CP02A deliverable: {rel}")

    guide = (p2_root / "FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md").read_text(encoding="utf-8")
    if "NOT READY FOR EXTERNAL TEAM RELEASE" not in guide:
        raise ValidationFailure("Main team guide must state it is NOT READY FOR EXTERNAL TEAM RELEASE")
    if "PENDING — CP02B" not in guide:
        raise ValidationFailure("Main team guide must preserve reserved CP02B/CP03 markers")

    return {"required_docs_checked": len(required_docs)}


def run_cp02a_negative_controls(p2_root: Path) -> dict:
    results = {}
    with tempfile.TemporaryDirectory(prefix="p2-cp02a-neg-") as tmp:
        tmp_p2 = Path(tmp) / "P2-flutter"
        shutil.copytree(p2_root, tmp_p2, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

        s_path = tmp_p2 / "design" / "screen-contracts.json"
        orig_s = s_path.read_text(encoding="utf-8")

        # 1. Unknown screen-to-endpoint mapping
        doc = json.loads(orig_s)
        doc["screens"][0]["current_endpoint_ids"].append("ep_unknown_nonexistent_route")
        s_path.write_text(json.dumps(doc), encoding="utf-8")
        try:
            validate_journeys_and_screens(tmp_p2)
        except ValidationFailure as exc:
            results["unknown_screen_to_endpoint_mapping"] = {"caught": True, "error": str(exc)}
        else:
            raise ValidationFailure("Negative control 1 failed")
        s_path.write_text(orig_s, encoding="utf-8")

        # 2. Duplicate screen ID
        doc = json.loads(orig_s)
        doc["screens"][1]["screen_id"] = doc["screens"][0]["screen_id"]
        s_path.write_text(json.dumps(doc), encoding="utf-8")
        try:
            validate_journeys_and_screens(tmp_p2)
        except ValidationFailure as exc:
            results["duplicate_screen_id"] = {"caught": True, "error": str(exc)}
        else:
            raise ValidationFailure("Negative control 2 failed")
        s_path.write_text(orig_s, encoding="utf-8")

        # 3. Missing Arabic localization
        loc_path = tmp_p2 / "design" / "localization-contract.json"
        orig_loc = loc_path.read_text(encoding="utf-8")
        loc = json.loads(orig_loc)
        first_key = next(iter(loc["localization_keys"]))
        loc["localization_keys"][first_key]["ar"] = ""
        loc_path.write_text(json.dumps(loc), encoding="utf-8")
        try:
            validate_localization_contract(tmp_p2)
        except ValidationFailure as exc:
            results["missing_arabic_localization"] = {"caught": True, "error": str(exc)}
        else:
            raise ValidationFailure("Negative control 3 failed")
        loc_path.write_text(orig_loc, encoding="utf-8")

        # 4. Missing dark-theme token
        tok_path = tmp_p2 / "design" / "design-tokens.json"
        orig_tok = tok_path.read_text(encoding="utf-8")
        tok = json.loads(orig_tok)
        tok["themes"]["dark"].pop("bg_canvas")
        tok_path.write_text(json.dumps(tok), encoding="utf-8")
        try:
            validate_design_tokens_and_contrast(tmp_p2)
        except ValidationFailure as exc:
            results["missing_dark_theme_token"] = {"caught": True, "error": str(exc)}
        else:
            raise ValidationFailure("Negative control 4 failed")
        tok_path.write_text(orig_tok, encoding="utf-8")

        # 5. Unapproved production exposure
        doc = json.loads(orig_s)
        doc["screens"][0]["production_exposure_approved"] = True
        s_path.write_text(json.dumps(doc), encoding="utf-8")
        try:
            validate_journeys_and_screens(tmp_p2)
        except ValidationFailure as exc:
            results["unapproved_production_exposure"] = {"caught": True, "error": str(exc)}
        else:
            raise ValidationFailure("Negative control 5 failed")
        s_path.write_text(orig_s, encoding="utf-8")

        # 6. Open-field ventilation exposure
        doc = json.loads(orig_s)
        vent_scr = next(s for s in doc["screens"] if s["screen_id"] == "SCR-F01")
        vent_scr["applicable_journeys"].append("J3")
        s_path.write_text(json.dumps(doc), encoding="utf-8")
        try:
            validate_journeys_and_screens(tmp_p2)
        except ValidationFailure as exc:
            results["open_field_ventilation_exposure"] = {"caught": True, "error": str(exc)}
        else:
            raise ValidationFailure("Negative control 6 failed")
        s_path.write_text(orig_s, encoding="utf-8")

        # 7. Pre-plant actuation
        doc = json.loads(orig_s)
        pp_scr = next(s for s in doc["screens"] if s["screen_id"] == "SCR-C01")
        pp_scr["safety_invariants"]["allow_preplant_actuation"] = True
        s_path.write_text(json.dumps(doc), encoding="utf-8")
        try:
            validate_journeys_and_screens(tmp_p2)
        except ValidationFailure as exc:
            results["pre_plant_actuation"] = {"caught": True, "error": str(exc)}
        else:
            raise ValidationFailure("Negative control 7 failed")
        s_path.write_text(orig_s, encoding="utf-8")

        # 8. Camera receipt falsely represented as inference success
        doc = json.loads(orig_s)
        up_scr = next(s for s in doc["screens"] if s["screen_id"] == "SCR-G02")
        up_scr["current_endpoint_ids"].append("ep_v1_disease_predict_post")
        s_path.write_text(json.dumps(doc), encoding="utf-8")
        try:
            validate_journeys_and_screens(tmp_p2)
        except ValidationFailure as exc:
            results["camera_receipt_falsely_inference_success"] = {"caught": True, "error": str(exc)}
        else:
            raise ValidationFailure("Negative control 8 failed")
        s_path.write_text(orig_s, encoding="utf-8")

    return results


def run_all(p2_root: Path, *, check_transfer: bool = True) -> dict:
    cp01_r4_res = run_cp01_r4_checks(p2_root, check_transfer=check_transfer)
    cp02a_pos = {
        "design_tokens_and_contrast": validate_design_tokens_and_contrast(p2_root),
        "localization_contract": validate_localization_contract(p2_root),
        "journeys_and_screens": validate_journeys_and_screens(p2_root),
        "required_cp02a_docs": validate_required_cp02a_docs(p2_root),
    }
    cp02a_neg = run_cp02a_negative_controls(p2_root)
    return {
        "status": "PASS",
        "cp01_r4_and_manifest": cp01_r4_res,
        "cp02a_positive": cp02a_pos,
        "cp02a_negative": cp02a_neg,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate P2 CP02A architecture & design package.")
    parser.add_argument("--p2-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--skip-transfer", action="store_true")
    args = parser.parse_args()
    res = run_all(args.p2_root.resolve(), check_transfer=not args.skip_transfer)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
