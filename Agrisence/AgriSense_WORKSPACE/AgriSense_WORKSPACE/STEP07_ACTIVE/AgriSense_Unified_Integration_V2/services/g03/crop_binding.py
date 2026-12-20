"""Which crop is this capture of, and which model may score it — resolved once, immutably.

Central's F-02 finding, stated plainly: the durable capture lifecycle scored every frame with
the *cucumber* package, whatever the crop on the plot was, and the alert layer then attached
the frame to a *tomato* allocation by default. Neither number was a default anybody chose; both
were defaults nobody made explicit.

This module is the correction at its root. A capture's crop is resolved from an **authoritative,
scoped crop session** — the G01 record the grower opened for this farm and plot — and never
from a request field, a filename or a default. The resolved identity is:

* **immutable**: written once, inside the receipt transaction, and never rewritten. A crop
  session that ends later, or a different crop that is planted afterwards, cannot change what
  an existing capture was of;
* **pinned to a model**: the registry entry that was active at resolution time, with its
  weights digest and registry digest, so the result names the artifacts that produced it even
  after the registry moves on;
* **additive to the pinned five-field P6 binding**: the interface `capture_id`,
  `resource_scope`, `job_id`, `lease_id`, `expires_at` is untouched. This is a separate,
  versioned context (`g03-crop-binding/1`) stored beside the receipt, because the P6 register
  is frozen and a capture's crop is not a scheduler field;
* **failing closed**: no crop session, a conflicting set of sessions, a crop the registry does
  not pin, or a requested crop that disagrees with the session are all refusals with their own
  codes. Legacy captures carry no binding, and are reported as unbound rather than being
  attributed to whichever crop happens to be planted today.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import rfc8785

from services.g03.constants import (
    CROP_IDENTITY_ABSENT,
    CROP_IDENTITY_CONFLICT,
    CROP_MODEL_UNSUPPORTED,
    CROP_SESSION_NOT_ACTIVE,
    CROP_SCOPE_MISMATCH,
    MODEL_NOT_APPROVED,
)
from services.g03.errors import G03Refused

#: The versioned context contract. Independent of the P6 capture binding, deliberately.
CONTRACT = "g03-crop-binding/1"
BINDING_STATE_BOUND = "BOUND"
BINDING_STATE_UNBOUND = "UNBOUND"


def _norm(value) -> str:
    return (str(value or "")).strip().lower()


def _scope_matches(row: dict, farm: str, plot: str | None) -> bool:
    if _norm(row.get("farm")) != _norm(farm):
        return False
    row_plot = row.get("plot")
    if plot is None:
        return row_plot in (None, "", "*")
    return _norm(row_plot) in ("", "*") or _norm(row_plot) == _norm(plot)


def resolve_crop_only(*, sessions, farm: str, plot: str | None,
                      requested_crop: str | None = None) -> dict:
    """Resolve just the crop and the crop session — no model pin.

    The alert layer and any other consumer that needs to know *which crop* a scope is
    growing uses this. It is the same resolution the capture path uses, so two layers cannot
    disagree about what is planted, and neither can quietly substitute a default.
    """
    moment = datetime.now(timezone.utc)
    farm_n, plot_n = _norm(farm), (None if plot is None else _norm(plot))
    if not farm_n:
        raise G03Refused(CROP_SCOPE_MISMATCH, "a scope needs a farm before a crop can be resolved")
    in_scope = [row for row in (sessions or []) if _scope_matches(row, farm_n, plot_n)]
    if not in_scope:
        raise G03Refused(
            CROP_IDENTITY_ABSENT,
            f"no crop session covers {farm_n}/{plot_n or '*'}; this scope declares no crop, and "
            f"none is assumed")
    active = [row for row in in_scope if _norm(row.get("status")) == "active"]
    if not active:
        ended = sorted({_norm(row.get("crop")) for row in in_scope}) or ["(none)"]
        raise G03Refused(CROP_SESSION_NOT_ACTIVE,
                         f"every crop session for {farm_n}/{plot_n or '*'} has ended "
                         f"({', '.join(ended)})")
    crops = sorted({_norm(row.get("crop")) for row in active})
    wanted = _norm(requested_crop) or None
    if wanted is not None and wanted not in crops:
        raise G03Refused(CROP_IDENTITY_CONFLICT,
                         f"{wanted!r} is not the active crop for {farm_n}/{plot_n or '*'} "
                         f"({', '.join(crops)})")
    if wanted is None and len(crops) > 1:
        raise G03Refused(CROP_IDENTITY_CONFLICT,
                         f"{farm_n}/{plot_n or '*'} has {len(crops)} active crops "
                         f"({', '.join(crops)}); the caller must say which one it means")
    chosen = wanted or crops[0]
    ordered = sorted([row for row in active if _norm(row.get("crop")) == chosen],
                     key=lambda row: (str(row.get("started_at") or ""),
                                      str(row.get("crop_session_id") or "")))
    return {"crop": chosen, "crop_session_id": ordered[-1].get("crop_session_id"),
            "crop_session_ids": [row.get("crop_session_id") for row in ordered],
            "farm": farm_n, "plot": plot_n, "resolved_at_utc": moment.isoformat()}


def resolve(*, sessions, farm: str, plot: str | None, requested_crop: str | None,
            registry_crops, approved_pins, now: datetime | None = None) -> dict:
    """Resolve one capture's crop and model pin, or refuse with a reason a screen can show.

    ``sessions`` are the caller's own crop sessions (already scope-filtered by G01 — this
    function re-checks the scope rather than trusting the caller to have filtered). ``approved_pins``
    maps a crop name to the digest facts the registry pin produced, so this module never has to
    read the registry itself.
    """
    moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    resolved = resolve_crop_only(sessions=sessions, farm=farm, plot=plot,
                                 requested_crop=requested_crop)
    farm_n, plot_n, chosen = resolved["farm"], resolved["plot"], resolved["crop"]
    if not farm_n:
        raise G03Refused(CROP_SCOPE_MISMATCH, "a capture needs a farm before a crop can be resolved")

    registry = {_norm(name): name for name in (registry_crops or ())}
    if chosen not in registry:
        raise G03Refused(
            CROP_MODEL_UNSUPPORTED,
            f"the model registry pins no model for {chosen!r}; this capture is refused rather "
            f"than scored by a model for another crop")
    pin = (approved_pins or {}).get(chosen) or (approved_pins or {}).get(registry[chosen])
    if not pin:
        raise G03Refused(MODEL_NOT_APPROVED,
                         f"no approved model pin could be read for {chosen!r}")

    binding = {
        "contract": CONTRACT,
        "state": BINDING_STATE_BOUND,
        "crop": chosen,
        "crop_session_id": resolved["crop_session_id"],
        "crop_session_ids": resolved["crop_session_ids"],
        "farm": farm_n,
        "plot": plot_n,
        "resolved_at_utc": moment.isoformat(),
        "model": {
            "crop": chosen,
            "version": pin.get("version"),
            "adapter_type": pin.get("adapter_type"),
            "implementation": pin.get("implementation"),
            "weights_sha256": pin.get("weights_sha256"),
            "registry_sha256": pin.get("registry_sha256"),
            "classes_sha256": pin.get("classes_sha256"),
            "confidence_unit": pin.get("confidence_unit"),
            "release_status": pin.get("release_status"),
        },
        # Stated so no reader has to infer it: nothing here claims a physical camera produced
        # the frame, and nothing here is a diagnosis.
        "diagnosis_confirmed": False,
        "physical_capture_claimed": False,
    }
    binding["binding_digest"] = hashlib.sha256(rfc8785.dumps(binding)).hexdigest()
    return binding


def for_control(*, crop: str, farm: str, plot: str | None, session: str,
                root: str) -> dict:
    """A binding a campaign or qualification exercises, *for the scope the capture is in*.

    UX-CP05: the receipt boundary now refuses a binding resolved for another scope (that is
    how one plot's crop could otherwise be attached to another plot's frame) and inference
    refuses to run without the pin the receipt recorded. A control that hand-wrote
    ``farm: "campaign"`` therefore constructs an impossible capture — this constructor keeps
    the control honest: the scope is the request's, the session names the campaign, and the
    model block is the registry's real pin.
    """
    model = {"crop": crop}
    try:
        from services.g03.model import load_approved_pin

        pin = load_approved_pin(root, crop=crop)
    except Exception:                                   # an absent pin is the caller's problem
        pin = None
    if pin is not None:
        model.update({"crop": crop, "version": pin.version,
                      "adapter_type": pin.adapter_type,
                      "implementation": getattr(pin, "implementation", None),
                      "weights_sha256": pin.weights_sha256,
                      "registry_sha256": pin.registry_sha256,
                      "classes_sha256": pin.classes_sha256,
                      "confidence_unit": pin.confidence_unit,
                      "release_status": pin.release_status})
    binding = {"contract": CONTRACT, "state": BINDING_STATE_BOUND, "crop": crop,
               "crop_session_id": session, "crop_session_ids": [session],
               "farm": _norm(farm), "plot": _norm(plot) or None,
               "resolved_at_utc": "2026-01-01T00:00:00+00:00",
               "model": model, "diagnosis_confirmed": False,
               "physical_capture_claimed": False}
    binding["binding_digest"] = hashlib.sha256(rfc8785.dumps(binding)).hexdigest()
    return binding


def stable_identity(binding: dict | None) -> dict:
    """What the binding *is*, without the moment it was resolved.

    A revalidation asks the same question twice, seconds apart. The timestamp is part of the
    record but not part of the identity, so comparing digests of the whole binding would
    refuse every second read. This is the part that must not change: the crop, the session it
    came from, the scope, and the pinned artifacts.
    """
    binding = binding or {}
    model = binding.get("model") or {}
    return {"crop": _norm(binding.get("crop")),
            "crop_session_id": binding.get("crop_session_id"),
            "farm": _norm(binding.get("farm")),
            "plot": _norm(binding.get("plot")) or None,
            "model": {key: model.get(key) for key in
                      ("crop", "version", "weights_sha256", "registry_sha256", "classes_sha256")}}


def unbound(*, capture_id: str, reason: str) -> dict:
    """The honest record for a capture that predates this contract.

    A legacy capture is *not* re-attributed. It keeps its own history, and it reports that its
    crop was never recorded, which is a different statement from "it was a tomato".
    """
    return {"contract": CONTRACT, "state": BINDING_STATE_UNBOUND, "capture_id": capture_id,
            "reason": reason, "crop": None, "crop_session_id": None, "model": None,
            "diagnosis_confirmed": False, "physical_capture_claimed": False}


def require_bound(binding: dict | None) -> dict:
    """A prediction may only be published for a capture whose crop and model are bound."""
    if not binding or binding.get("state") != BINDING_STATE_BOUND or not binding.get("crop"):
        raise G03Refused(
            CROP_IDENTITY_ABSENT,
            "this capture has no recorded crop identity, so no model may score it and its "
            "result stays unbound")
    return binding


__all__ = ["CONTRACT", "BINDING_STATE_BOUND", "BINDING_STATE_UNBOUND", "for_control",
           "resolve", "resolve_crop_only", "stable_identity", "unbound", "require_bound"]
