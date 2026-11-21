"""M2-B6: research-verify the reference registry.

Every reference in the registry must either be (a) an official or peer-reviewed
source whose claimed values match what the profile uses, or (b) honestly marked
as a lower-confidence educational source with an advisory-only review note.

This suite pins the specific corrections made during the M2 remediation. It
does NOT mark any crop verified — all crops remain provisional_unverified.
"""
import json
from pathlib import Path

from config.settings import BASE_DIR

REG = BASE_DIR / "config" / "profiles_dynamic_draft.json"


def _registry():
    return json.loads(REG.read_text(encoding="utf-8"))["reference_registry"]


def test_registry_entries_are_structurally_valid():
    reg = _registry()
    for rid, r in reg.items():
        assert isinstance(r, dict), rid
        assert r.get("publisher"), rid
        assert isinstance(r.get("url"), str) and r["url"].startswith("https://"), rid
        assert r.get("title"), rid
        assert r.get("source_type"), rid
        assert r.get("description"), rid
        # No reference is verified; that is the honest posture.
        assert r.get("verified") is False, rid


def test_onion_agri_references_onion_specifically():
    reg = _registry()
    onion = reg["onion.open_field.agri"]
    # Must not cite a garlic/allium-garlic page.
    assert "garlic" not in onion["url"].lower()
    assert "garlic" not in onion["title"].lower()
    assert onion["publisher"] == "University of Minnesota Extension"
    assert "extension.umn.edu" in onion["url"]


def test_onion_temp_source_is_oregon_state_not_aces():
    reg = _registry()
    onion_t = reg["onion.open_field.temp.aces"]
    assert "oregonstate.edu" in onion_t["url"]
    assert "Oregon State" in onion_t["publisher"]


def test_pepper_and_eggplant_temp_sources_are_oregon_state():
    reg = _registry()
    for key in ("pepper.open_field.temp.aces", "eggplant.open_field.temp.aces"):
        ref = reg[key]
        assert "oregonstate.edu" in ref["url"], key
        assert "Oregon State" in ref["publisher"], key


def test_strawberry_source_is_honestly_advisory_only():
    reg = _registry()
    strawberry = reg["strawberry.open_field.agri"]
    # A greenhouse-focused blog is not an agronomic certification; the note must
    # say so honestly.
    assert "advisory" in (strawberry.get("review_note") or "").lower()


def test_grape_source_is_university_of_massachusetts_not_a_blog():
    reg = _registry()
    grapes = reg["grapes.open_field.agri"]
    assert "umass.edu" in grapes["url"]
    assert "blog" not in (grapes["url"] + " " + grapes["title"]).lower()


def test_citrus_seedfarm_source_is_replaced_with_credible_extension_source():
    reg = _registry()
    citrus = reg["citrus.open_field.seedfarm"]
    assert "seedfarm.co.ke" not in citrus["url"]
    assert "ufl.edu" in citrus["url"] or "extension" in citrus["publisher"].lower()


def test_date_palm_source_is_credible_and_pH_not_overstated():
    reg = _registry()
    date_palm = reg["date_palm.open_field.agri"]
    assert "agriculture.institute" not in date_palm["url"]
    # The description claims pH 8-10 (not 8-11), reflecting the cited source.
    assert "8-10" in date_palm["description"]
    assert "12 dS/m" in date_palm["description"]


def test_sweet_potato_source_is_hawai_extension():
    reg = _registry()
    sp = reg["sweet_potato.open_field.agri"]
    assert "hawaii.edu" in sp["url"]


def test_faba_bean_sources_are_present_and_honest():
    reg = _registry()
    assert reg["faba_bean.open_field.agri"]["description"]
    assert reg["faba_bean.open_field.temp.midwest"]["description"]
    # NRCS temp guide is a credible USDA source.
    assert "NRCS" in reg["faba_bean.open_field.temp.midwest"]["publisher"]


def test_lettuce_agri_and_temp_sources_match_claims():
    reg = _registry()
    assert "extension.umn.edu" in reg["lettuce.open_field.agri"]["url"]
    assert "ncsu.edu" in reg["lettuce.open_field.temp.ncsu"]["url"]


def test_mango_and_guava_are_present_and_consistent():
    reg = _registry()
    mango = reg["mango.open_field.agri"]
    assert "itfnet.org" in mango["url"]
    assert "24-27" in mango["description"]
    guava = reg["guava.open_field.agri"]
    assert "agricolbikaner.org" in guava["url"]
    assert "6.5-8.2" in guava["description"]


def test_reference_ids_used_by_profile_exist_in_registry():
    """Every reference_ids entry used anywhere in the profile must exist."""
    reg = _registry()
    profile = json.loads(REG.read_text(encoding="utf-8"))

    def walk(node):
        if isinstance(node, dict):
            refs = node.get("reference_ids") or node.get("references")
            if isinstance(refs, list):
                for rid in refs:
                    if isinstance(rid, str):
                        yield rid
            for v in node.values():
                yield from walk(v)
        elif isinstance(node, list):
            for v in node:
                yield from walk(v)

    used = set(walk(profile))
    for rid in used:
        assert rid in reg, f"reference_ids entry {rid!r} missing from reference_registry"
    # The registry must not contain orphan entries that no profile uses.
    # (Orphans are allowed for greenhouse/archive, but this is a sanity check.)


def test_profile_pH_band_never_exceeds_cited_source_range():
    """P1-A: a profile may be more conservative than its cited source but must
    never claim a pH band wider than the source it cites. Date palm and
    watermelon were the two cases where the profile overstated the registry
    (date_palm 8-11 -> 8-10; watermelon 6.0-6.8 -> 6.0-6.6)."""
    import re
    profile = json.loads(REG.read_text(encoding="utf-8"))
    reg = profile["reference_registry"]
    for cid, crop in profile["crops"].items():
        env = (crop.get("environments") or {}).get("open_field") or {}
        ph = (env.get("measurements") or {}).get("ph") or {}
        pmin, pmax = ph.get("min"), ph.get("max")
        if pmin is None or pmax is None:
            continue
        for rid in (ph.get("reference_ids") or []):
            ref = reg.get(rid)
            if not ref:
                continue
            desc = ref.get("description", "")
            for lo_s, hi_s in re.findall(r"pH\s*([0-9.]+)\s*[-–]\s*([0-9.]+)", desc, re.I):
                los, his = float(lo_s.rstrip(".")), float(hi_s.rstrip("."))
                assert pmin >= los - 0.05 and pmax <= his + 0.05, (
                    f"{cid} pH band {pmin}-{pmax} exceeds cited source {rid!r} "
                    f"claimed range {los}-{his} (advisory, never overstated)")
