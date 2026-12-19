"""The bounded headless soil/nutrition evidence adapter.

Central's S02 finding: Rule 1 soil analysis and the bounded nutrition assessment existed,
but only behind the API's request path (``api/unified_workflow``). Nothing in the
operational scheduler could feed them, so ``G02_SOIL_NUTRITION_EVIDENCE_ADAPTER`` had no
implementation at all.

This module is that adapter and nothing else:

* **Bounded.** It reads ONE evidence document per occurrence, from one named file inside
  the allocation, under ``soil_evidence/``. There is no caller-supplied reading, no list of
  documents, no arbitrary path and no glob: the identity the job names must exist, be a
  regular file (never a symlink), be readable only by its owner, and live inside the
  allocation.
* **Reuse, not reimplementation.** It calls the accepted ``guard_consumer_evidence``,
  ``separate_optional_rule1_nutrients``, ``analyze_soil`` and ``assess_nutrition``. It
  imports no API module (enforced by a control, not by a comment).
* **Evidence-preserving.** Identity, scope, method, unit, timestamp, quality and
  provenance travel from the document into the typed ``Reading`` objects, and the
  assessment's own provenance is reported back rather than summarised away.
* **Refusing, never inferring.** A missing analyte is reported absent. N/P/K are never
  estimated from anything: an unsupported, incomplete, stale, out-of-scope or
  independently-unwitnessed document is refused with a named durable code.
"""
from __future__ import annotations

import json
import os
import stat
from datetime import datetime, timedelta, timezone

#: The one directory an evidence document may live in, relative to the allocation.
EVIDENCE_DIR = "soil_evidence"

#: Structured nutrients the accepted nutrition assessment consumes. The adapter never
#: *derives* any of these; it only carries what the document states.
SUPPORTED_ANALYTES = ("n", "p", "k", "ca", "mg", "s", "fe", "mn", "zn", "b", "cu", "mo")

#: Soil properties the accepted Rule 1 analysis consumes, mapped onto its own measurement
#: vocabulary. They are carried as typed readings, never as numbers the adapter scaled.
SOIL_PROPERTIES = {"ph": "ph", "ec": "ec", "organic_matter": "organic_matter",
                   "soil_moisture": "soil_moisture", "soil_temperature": "soil_temperature",
                   "salinity": "salinity", "cec": "cec"}

#: An independent laboratory result is meaningful for a bounded window. Beyond it the
#: document is stale and the occurrence is refused rather than re-used.
MAX_AGE = timedelta(days=90)

REQUIRED_FIELDS = ("evidence_id", "farm", "plot", "environment", "medium", "sampled_at",
                   "laboratory", "method", "quality", "nutrients")

#: Codes the handler records durably. Each names a *different* defect, so an operator can
#: tell "we have no document" from "we have a document we may not trust".
REFUSALS = {
    "EVIDENCE_ABSENT": "no evidence document with that identity exists in the allocation",
    "EVIDENCE_NOT_PRIVATE": "the evidence document is readable by other users",
    "EVIDENCE_SYMLINK": "the evidence document is a symlink",
    "EVIDENCE_UNREADABLE": "the evidence document could not be read",
    "EVIDENCE_INCOMPLETE": "the evidence document is missing required structure",
    "EVIDENCE_SCOPE_MISMATCH": "the evidence document belongs to another scope",
    "EVIDENCE_ENVIRONMENT_MISMATCH": "the evidence document is from another environment",
    "EVIDENCE_STALE": "the evidence document is older than the accepted window",
    "EVIDENCE_UNSUPPORTED_ANALYTE": "the document carries an analyte this build cannot use",
    "EVIDENCE_NOT_ELIGIBLE": "the accepted evidence gate refused this document",
    "EVIDENCE_UNIT_REFUSED": "a nutrient value has no unit",
}


class EvidenceRefused(RuntimeError):
    """A named, durable refusal. Never a partial assessment."""

    def __init__(self, code: str, detail: str = "", *, path: str | None = None,
                 reasons: tuple = ()):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail or REFUSALS.get(code, code)
        self.path = path
        self.reasons = reasons

    def as_detail(self) -> dict:
        return {"code": self.code, "detail": self.detail, "path": self.path,
                "reasons": list(self.reasons)}


def evidence_path(root: str, evidence_id: str) -> str:
    """The one admissible path for an evidence identity (no caller-selectable path)."""
    if not isinstance(evidence_id, str) or not evidence_id.strip():
        raise EvidenceRefused("EVIDENCE_INCOMPLETE", "no evidence identity was named")
    name = evidence_id.strip()
    if os.path.sep in name or name in (".", "..") or name.startswith("."):
        raise EvidenceRefused("EVIDENCE_INCOMPLETE",
                              f"evidence identity {evidence_id!r} is not a document name")
    return os.path.join(os.path.abspath(str(root)), EVIDENCE_DIR, name + ".json")


def load(root: str, evidence_id: str) -> dict:
    """Read and validate one evidence document. Nothing is inferred, nothing is filled."""
    path = evidence_path(root, evidence_id)
    try:
        info = os.lstat(path)
    except OSError:
        raise EvidenceRefused("EVIDENCE_ABSENT", f"{EVIDENCE_DIR}/{evidence_id}.json")
    if stat.S_ISLNK(info.st_mode):
        raise EvidenceRefused("EVIDENCE_SYMLINK", path)
    if not stat.S_ISREG(info.st_mode):
        raise EvidenceRefused("EVIDENCE_ABSENT", "not a regular file")
    if info.st_mode & 0o077:
        raise EvidenceRefused("EVIDENCE_NOT_PRIVATE",
                              oct(stat.S_IMODE(info.st_mode)))
    try:
        with open(path, "r", encoding="utf-8") as handle:
            document = json.load(handle)
    except (OSError, ValueError) as exc:
        raise EvidenceRefused("EVIDENCE_UNREADABLE", f"{type(exc).__name__}: {exc}")
    if not isinstance(document, dict):
        raise EvidenceRefused("EVIDENCE_INCOMPLETE", "the document is not an object")
    missing = [field for field in REQUIRED_FIELDS if document.get(field) in (None, "", {})]
    if missing:
        raise EvidenceRefused("EVIDENCE_INCOMPLETE", "missing " + ", ".join(missing))
    if not isinstance(document["nutrients"], dict) or not document["nutrients"]:
        raise EvidenceRefused("EVIDENCE_INCOMPLETE", "no nutrient measurements")
    return document


def _reading(spec, *, analyte: str, document: dict, path: str):
    """One typed ``Reading`` that keeps the document's own provenance."""
    from rules.common import Reading

    if not isinstance(spec, dict) or spec.get("value") is None:
        raise EvidenceRefused("EVIDENCE_INCOMPLETE", f"nutrient {analyte} has no value",
                              path=f"nutrients.{analyte}")
    unit = spec.get("unit") or document.get("unit")
    if not isinstance(unit, str) or not unit:
        raise EvidenceRefused("EVIDENCE_UNIT_REFUSED", f"nutrient {analyte} has no unit",
                              path=f"nutrients.{analyte}")
    sampled = spec.get("sampled_at") or document.get("sampled_at")
    try:
        when = parse_instant(sampled)
    except (TypeError, ValueError) as exc:
        raise EvidenceRefused("EVIDENCE_INCOMPLETE",
                              f"nutrient {analyte} has no valid sampled_at: {exc}")
    return Reading(spec["value"], unit, timestamp=when,
                   method=spec.get("method") or document.get("method"),
                   quality=spec.get("quality") or document.get("quality"),
                   source=(spec.get("provenance") or document.get("provenance")
                           or f"laboratory:{document.get('laboratory')}"))


def parse_instant(value) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if not isinstance(value, str):
        raise TypeError("instant must be an ISO-8601 string")
    text = value.strip().replace("Z", "+00:00")
    moment = datetime.fromisoformat(text)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def validate(document: dict, *, farm, plot, environment: str, now: datetime) -> None:
    """Scope, environment and freshness — the three ways a real document can still be wrong."""
    if (document.get("farm") or "") != (farm or "") or \
            (document.get("plot") or "") != (plot or ""):
        raise EvidenceRefused("EVIDENCE_SCOPE_MISMATCH",
                              f"document scope ({document.get('farm')!r},"
                              f"{document.get('plot')!r}) is not the occurrence's scope "
                              f"({farm!r},{plot!r})")
    if (document.get("environment") or "") != (environment or ""):
        raise EvidenceRefused("EVIDENCE_ENVIRONMENT_MISMATCH",
                              f"{document.get('environment')!r} != {environment!r}")
    sampled = parse_instant(document["sampled_at"])
    if now - sampled > MAX_AGE:
        raise EvidenceRefused("EVIDENCE_STALE",
                              f"sampled {sampled.isoformat()} (max age {MAX_AGE.days} days)")
    if sampled - now > timedelta(minutes=5):
        # a future-sampled laboratory result is not evidence
        raise EvidenceRefused("EVIDENCE_STALE", "the document claims a future sample time")


def assess(document: dict, *, crop: str, stage: str, environment: str,
           assessment_context: dict | None = None) -> dict:
    """Feed the accepted consumers. Reuse only; nothing here decides agronomy."""
    from preprocessing.feature_compatibility import (EvidenceNotEligible,
                                                    guard_consumer_evidence,
                                                    legacy_consumer_disposition,
                                                    separate_optional_rule1_nutrients)
    from rules.nutrition_assessment import assess_nutrition
    from rules.rule1_soil_analysis import analyze_soil

    path = f"{EVIDENCE_DIR}/{document['evidence_id']}.json"
    nutrients = document["nutrients"]
    unsupported = sorted(set(nutrients) - set(SUPPORTED_ANALYTES) - set(SOIL_PROPERTIES))
    if unsupported:
        raise EvidenceRefused("EVIDENCE_UNSUPPORTED_ANALYTE", ", ".join(unsupported),
                              path=f"{path}#nutrients")
    readings = {name: _reading(spec, analyte=name, document=document, path=path)
                for name, spec in sorted(nutrients.items()) if name in SUPPORTED_ANALYTES}
    measurements = {SOIL_PROPERTIES[name]: _reading(spec, analyte=name, document=document,
                                                   path=path)
                    for name, spec in sorted(nutrients.items()) if name in SOIL_PROPERTIES}
    context = dict(assessment_context or {})
    payload = {"growing_medium": document.get("medium"),
               "soil_type": document.get("soil_type"),
               "measurements": measurements,
               "nutrients": readings}
    try:
        guard_consumer_evidence("nutrition", structured_nutrients=readings)
    except EvidenceNotEligible as exc:
        raise EvidenceRefused("EVIDENCE_NOT_ELIGIBLE", str(exc), path=exc.path,
                              reasons=tuple(exc.decision.reasons))
    eligible, excluded = separate_optional_rule1_nutrients(dict(payload), **context)
    try:
        guard_consumer_evidence("rule1", eligible, _assessment_context=context)
    except EvidenceNotEligible as exc:
        raise EvidenceRefused("EVIDENCE_NOT_ELIGIBLE", f"rule1: {exc}", path=exc.path,
                              reasons=tuple(exc.decision.reasons))
    rule1_payload = {key: value for key, value in eligible.items()
                     if key not in ("nutrients", "particle_size")}
    soil_monitoring = analyze_soil(rule1_payload)
    nutrition = assess_nutrition(soil_monitoring, structured_nutrients=readings,
                                 environment=environment, crop=crop, stage=stage,
                                 medium=document.get("medium"))
    return {
        "evidence_id": document["evidence_id"],
        "scope": {"farm": document["farm"], "plot": document["plot"]},
        "environment": environment,
        "laboratory": document["laboratory"],
        "method": document["method"],
        "quality": document["quality"],
        "sampled_at": document["sampled_at"],
        "provenance": document.get("provenance"),
        "measurements": {name: {"value": reading.value, "unit": reading.unit,
                                "timestamp": reading.timestamp.isoformat()
                                if reading.timestamp else None,
                                "method": reading.method, "quality": reading.quality,
                                "source": reading.source}
                         for name, reading in measurements.items()},
        "nutrients": {name: {"value": reading.value, "unit": reading.unit,
                             "timestamp": reading.timestamp.isoformat()
                             if reading.timestamp else None,
                             "method": reading.method, "quality": reading.quality,
                             "source": reading.source}
                      for name, reading in readings.items()},
        "excluded_optional": [{"path": item[0] if isinstance(item, (list, tuple)) else str(item),
                               "reasons": list(getattr(item[-1], "reasons", ()) or ())}
                              for item in (excluded or ())],
        "soil_monitoring": soil_monitoring,
        "nutrition_assessment": nutrition.get("nutrition_assessment"),
        "consumer_disposition": legacy_consumer_disposition(),
        "inferred_nutrients": [],          # nothing is ever inferred; stated for the record
        "nutrient_capability": _capability(document),
    }


def _capability(document: dict) -> dict:
    """What this evidence can and cannot support, stated rather than implied."""
    available = sorted(document.get("nutrients") or {})
    absent = [name for name in ("n", "p", "k") if name not in available]
    return {"measured": available,
            "absent": absent,
            "note": ("absent analytes are unavailable; they are never estimated or "
                     "inferred from other evidence" if absent else
                     "all macro nutrients are measured by the laboratory")}
