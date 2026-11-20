import math
from datetime import datetime, timezone
from common import *
import json

from .component_registry import active_guidance

# Versioned guidance overlay: upstream vendor/rules is never edited.

DEFAULT_CONF = 0.60
DEFAULT_RH_CONFLICT_BELOW = 50


def _valid_prob(x):
    return (
        isinstance(x, (int, float))
        and not isinstance(x, bool)
        and math.isfinite(x)
        and 0 <= x <= 1
    )


def disease_guidance(
    crop,
    label,
    confidence,
    image_ok=True,
    model_classes=None,
    rh: Reading = None,
    conf_threshold=DEFAULT_CONF,
    rh_conflict_below=DEFAULT_RH_CONFLICT_BELOW,
    now=None,
    stage=None,
    setting=None,
    guidance_data=None,
):
    g = guidance_data if guidance_data is not None else active_guidance()[2]
    res = Result(
        rule="5_disease",
        status=OK,
        references=[g["ref"].get(crop, "?")],
        data_sources=sources_of(rh),
    )
    key = f"{crop}:{label}"
    # Plan page 6 inputs: growth stage and setting (open_field / greenhouse).
    # Recorded as context only; guidance is not changed by them yet.
    res.details["stage"] = stage
    res.details["setting"] = setting
    if setting is not None and setting not in ("open_field", "greenhouse"):
        res.status = INSUFFICIENT
        res.reasons.append(f"Unknown setting: {setting}")
        return res

    if crop not in g["ref"]:
        res.status = INSUFFICIENT
        res.missing = ["crop"]
        res.reasons.append(f"No guidance reference for crop: {crop}")
        return res

    if not image_ok:
        res.status = INSUFFICIENT
        res.reasons.append(
            "Image is not suitable; retake the leaf photo with better "
            "light and closer"
        )
        return res

    if model_classes is not None and label not in model_classes:
        res.status = INSUFFICIENT
        res.reasons.append("Class is not in the model class list")
        return res

    if model_classes is None:
        res.details["model_class_check"] = "skipped: model_classes not supplied"

    if not _valid_prob(conf_threshold) or conf_threshold == 0:
        res.status = INSUFFICIENT
        res.reasons.append("Confidence threshold must be in (0, 1]")
        return res

    if not _valid_prob(confidence) or confidence < conf_threshold:
        res.status = INSUFFICIENT
        res.details["result_type"] = "inconclusive"
        res.reasons.append(
            "Inconclusive result: no specific treatment; retake the photo "
            "or keep monitoring the plant. High confidence alone is not "
            "laboratory confirmation."
        )
        return res

    item = g["classes"].get(key)

    if not item:
        res.status = INSUFFICIENT
        res.details["result_type"] = "no_approved_guidance"
        res.reasons.append(f"Class '{label}' has no approved guidance yet")
        return res

    res.details.update(
        guidance_version=g.get("guidance_version"),
        source_urls=item.get("source_urls", []),
        evidence_status="reference_checked_nonchemical_specialist_signoff_pending",
        advisory_content_state=g.get("content_state"),
        source_review_date=g.get("research_review_date"),
        confirmation_checks=item.get("verification_checks", []),
        context_caution=item.get("context_caution"),
        urgency=item.get("urgency"),
        when_to_escalate=item.get("when_to_escalate"),
        result_type=item["kind"],
        label=label,
        confidence=confidence,
        actions=item["actions"],
        management_plan=item.get("management_plan"),
        guidance_reviewed=item["reviewed"],
        specialist_confirmation=item["kind"] != "healthy",
    )
    res.reasons.append(
        f"Predicted condition: {label} (confidence {confidence:.2f}); "
        "no lesion location or severity"
    )

    if not item["reviewed"]:
        res.details["caveat"] = (
            "Research references have been checked; a locally qualified crop specialist has not approved this advisory"
        )

    if item.get("humidity_linked"):
        note = {"to_decision_engine": "check_humidity_ventilation",
                "advisory_only": True, "single_rh_reading_is_not_diagnostic": True}

        if rh is not None:
            ok, why = check_reading(
                rh,
                now=now or datetime.now(timezone.utc),
                max_age_s=1800,
                units=[RH_UNIT],
                lo=0,
                hi=100,
            )
            if not ok:
                note["rh_unusable"] = why
            else:
                note["current_rh_percent"] = rh.value
                note["interpretation"] = (
                    "This is a single humidity observation. Historical leaf wetness "
                    "and canopy conditions determine disease risk; it cannot "
                    "confirm or rule out the suggested condition."
                )

        res.details["note"] = note

    if item["kind"] == "deficiency":
        res.reasons.append(
            "Deficiency symptoms: review analysis, nutrition, irrigation "
            "and pH; no dose from the image"
        )

    return res
