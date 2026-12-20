"""GC-M4-B05-S01-R1 (R1.3): the smallest authorized HTTP adapters over G03 and G04.

The two domain services were qualified through their own campaigns and never exposed. The
studio could therefore *describe* the gap but not exercise it. This module mounts the
narrowest surface that closes the gap without re-implementing either service:

* every decision below is taken by the accepted service (``CameraLifecycle`` /
  ``AlertLifecycle``) or by the accepted authority (``G01Authority`` through
  ``resource_scope``); nothing here re-derives a lifecycle rule;
* every route is scope-bound in the handler against the *stored* record's own farm/plot,
  so a nested id is never a scope claim and an unauthorized id is indistinguishable from
  an unknown one;
* every durable effect is attributable: the capture receipt, the inference job, the alert
  row and its audit chain are the services' own rows, produced on the caller's session.

What this module deliberately does **not** do:

* it does not open a camera, move an actuator or deliver a notification — physical
  capture and push delivery stay disabled, and the responses say so rather than implying
  otherwise;
* it does not fabricate an inference label. If the approved runtime cannot be imported on
  this host, ``CameraLifecycle`` reports ``MODEL_RUNTIME_UNAVAILABLE`` and the route returns
  that state verbatim;
* it does not run the durable scheduler. The worker is its own process
  (``python -m services.g02 --once``); the studio may *arm* a schedule and *read* what the
  worker did, which is exactly the R1.2 boundary.
"""
from __future__ import annotations

import os

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from services.g01 import api_scope as g01_scope
from services.g01 import resource_scope as _rs

router = APIRouter()

CAPTURE_CONTRACT = "g0-capture-http/1"
ALERT_CONTRACT = "g0-alert-http/1"

#: The upload bound. It matches the studio proxy's own body limit, so the same frame is
#: accepted or refused in both places rather than one silently truncating what the other
#: allowed.
MAX_CAPTURE_BYTES = 8 * 1024 * 1024

#: Permissions. `assets:write` is the accepted permission the G02 camera family already
#: requires for an automated capture, so an upload cannot be cheaper than the request that
#: authorized it. The matrix has no `assets:read`; `inventory:read` is the reviewed read
#: permission for asset state, and it is what the G02 projection already uses.
PERMISSION_CAPTURE_WRITE = "assets:write"
PERMISSION_CAPTURE_READ = "inventory:read"
PERMISSION_ALERT_READ = "alerts:read"
PERMISSION_ALERT_ACT = "alerts:act"
PERMISSION_NOTIFY = "notifications:manage"


# --------------------------------------------------------------------------- #
# allocation composition
# --------------------------------------------------------------------------- #
def _allocation_root() -> str:
    """The one admitted allocation, through the *accepted* G02 binding check.

    Imported lazily: this module is mounted by ``api.app``, so a module-level import would
    be circular. Reusing the existing helpers means there is exactly one definition of
    "which allocation may this API read", and G03/G04 state lives inside it.
    """
    from api.app import _g02_binding, _g02_root

    root = _g02_root()
    _g02_binding(root)
    return root


def _scheduler_store():
    from api.app import _g02_store

    return _g02_store()


def _g03_state_root(root: str) -> str:
    return os.path.join(root, "g03", "state")


_CAMERA: dict[str, object] = {}


def _registry_crops() -> list:
    """The crops the model registry actually pins, read from the registry itself."""
    import json
    import os as _os

    root = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    try:
        with open(_os.path.join(root, "model_registry.json"), "rb") as handle:
            registry = json.loads(handle.read().decode("utf-8"))
    except OSError:
        return []
    return sorted((registry.get("models") or {}).keys())


def _approved_pin_facts() -> dict:
    """Every crop whose pin actually reads, so a broken pin becomes a refusal, not a crash."""
    facts = {}
    for crop in _registry_crops():
        try:
            facts[crop] = _pin_facts(crop)
        except Exception:                              # noqa: BLE001 - reported by resolve()
            continue
    return facts


def _pin_facts(crop: str) -> dict:
    """The pin facts a crop binding records, or nothing when the crop is not approved."""
    from services.g03.model import load_approved_pin

    root = __import__("os").path.dirname(__import__("os").path.dirname(
        __import__("os").path.abspath(__file__)))
    pin = load_approved_pin(root, crop=crop)
    return {"version": pin.version, "adapter_type": pin.adapter_type,
            "implementation": _implementation_for(crop),
            "weights_sha256": pin.weights_sha256, "registry_sha256": pin.registry_sha256,
            "classes_sha256": pin.classes_sha256, "confidence_unit": pin.confidence_unit,
            "release_status": pin.release_status}


def _implementation_for(crop: str) -> str | None:
    import json
    import os as _os

    root = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    with open(_os.path.join(root, "model_registry.json"), "rb") as handle:
        registry = json.loads(handle.read().decode("utf-8"))
    versions = (registry.get("models") or {}).get(crop) or {}
    active = (registry.get("active") or {}).get(crop)
    entry = versions.get(str(active)) if active is not None else (
        next(iter(versions.values())) if len(versions) == 1 else None)
    return (entry or {}).get("implementation")


def _camera_lifecycle(root: str):
    """One lifecycle per allocation root: it holds no state, the store is the state."""
    lifecycle = _CAMERA.get(root)
    if lifecycle is None:
        from services.g01.identity import G01Authority
        from services.g03.admission import TrustedClock
        from services.g03.lifecycle import CameraLifecycle

        authority_db = (os.environ.get("AGRISENCE_G01_DB") or "").strip()
        if not authority_db:
            raise HTTPException(status_code=503,
                                detail={"code": "G01_AUTHORITY_UNCONFIGURED",
                                        "detail": "AGRISENCE_G01_DB is required for the capture boundary"})
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        try:
            lifecycle = CameraLifecycle.open(
                allocation=root,
                g03_root=os.path.join(root, "g03"),
                authority=G01Authority(authority_db),
                repo_root=repo_root,
                clock=TrustedClock())
        except Exception as exc:                       # noqa: BLE001 - translated, not masked
            raise HTTPException(status_code=503,
                                detail={"code": "G03_UNAVAILABLE", "detail": str(exc)}) from exc
        _CAMERA[root] = lifecycle
    return lifecycle


_ALERTS: dict[str, object] = {}


def _alert_store(root: str):
    store = _ALERTS.get(root)
    if store is None:
        from services.g04.store import G04Store

        try:
            store = G04Store(os.path.join(root, "g04"), environment="broker")
            store.install()
        except Exception as exc:                       # noqa: BLE001 - translated, not masked
            raise HTTPException(status_code=503,
                                detail={"code": "G04_UNAVAILABLE", "detail": str(exc)}) from exc
        _ALERTS[root] = store
    return store


def _tenant() -> str:
    """The allocation's own tenant label.

    G04's `AllocationScope` needs a tenant, a crop and a device identity. They are
    allocation configuration in this candidate (G04-DEP-02): the accepted P5/G01 authority
    that supplies them per-request does not exist yet, so they are explicit configuration
    with an explicit default, not a value invented per request.
    """
    return (os.environ.get("AGRISENSE_TENANT_ID") or "local-tenant").strip() or "local-tenant"


class _SessionAuthority:
    """G04's authority seam, bound to this request's verified session.

    `AlertLifecycle` calls ``authority.require(label, permission, farm=, plot=)`` where the
    label is what the audit row records. The real decision is re-derived from the caller's
    verified session on every call, so the label can only *name* the actor whose session is
    being spent -- it can never widen what that session holds.
    """

    def __init__(self, authority, actor) -> None:
        self._authority = authority
        self._actor = actor

    def require(self, actor, permission: str, *, farm=None, plot=None):
        return self._authority.require(self._actor, permission, farm=farm, plot=plot)


def _g01_authority():
    from services.g01.identity import G01Authority

    authority_db = (os.environ.get("AGRISENCE_G01_DB") or "").strip()
    if not authority_db:
        raise HTTPException(status_code=503,
                            detail={"code": "G01_AUTHORITY_UNCONFIGURED",
                                    "detail": "AGRISENCE_G01_DB is required for the alert boundary"})
    return G01Authority(authority_db)


#: What an allocation says when its scope declares no active growing season. It is not a crop
#: name and must never be read as one; capture facts are attributed from their own binding.
ALLOCATION_CROP_UNRESOLVED = "unresolved"


def _scope_crop(actor, farm: str | None, plot: str | None,
                crop_id: str | None = None) -> dict | None:
    """The crop this scope is growing, from the authoritative crop session — never a default.

    F-02. This route used to label every producer fact ``tomato`` because nobody had said
    otherwise. Now the label comes from G01's own crop sessions for the scope the caller named;
    when the scope declares no active crop, the caller is told so instead of being handed an
    allocation for a crop nobody planted.
    """
    from services.g03.crop_binding import resolve_crop_only

    if not farm:
        # Nothing names a scope, so there is no crop to read -- and none is assumed.
        return None
    try:
        return resolve_crop_only(sessions=_g01_authority().crop_sessions(actor),
                                 farm=farm, plot=plot, requested_crop=crop_id)
    except Exception as exc:                            # noqa: BLE001 - the service's own refusal
        if str(getattr(exc, "code", "") or "") in ("CROP_IDENTITY_ABSENT",
                                                   "CROP_SESSION_NOT_ACTIVE") \
                and crop_id is None:
            # The scope simply declares no growing season. G04 records the absence explicitly
            # (`ALLOCATION_CROP_UNRESOLVED`) instead of borrowing a neighbour's crop; a
            # *declared* crop that disagrees with the season is still refused below.
            return None
        raise _refuse(exc, prefix="g04-scope") from exc


def _allocation_scope(crop_id: str | None, device_id: str | None, *, farm=None, plot=None,
                      actor=None, resolved_crop: str | None = None):
    from services.g04.facts import AllocationScope

    crop = (resolved_crop or crop_id or os.environ.get("AGRISENSE_CAPTURE_CROP") or "").strip()
    if not crop:
        # No default and no crop literal. The scope declares no growing season, so the
        # allocation says exactly that: `unresolved`. Capture-derived facts still carry the
        # crop their own capture was bound to, so nothing is attributed to this label.
        crop = ALLOCATION_CROP_UNRESOLVED
    return AllocationScope(tenant_id=_tenant(), crop_id=crop,
                           device_id=(device_id or "studio-upload").strip())


def _alert_lifecycle(store, actor, *, crop_id=None, device_id=None, farm=None, plot=None,
                     resolved_crop=None):
    from services.g04.authority import G04Authority
    from services.g04.lifecycle import AlertLifecycle

    root = _allocation_root()
    return AlertLifecycle(
        store,
        allocation=_allocation_scope(crop_id, device_id, farm=farm, plot=plot, actor=actor,
                                     resolved_crop=resolved_crop),
        authority=G04Authority(_SessionAuthority(_g01_authority(), actor),
                               label=f"g01-session:{getattr(actor, 'user_id', 'unknown')}"),
        clock=store.clock,
        g02_root=root,
        g03_root=_g03_state_root(root),
        opener=getattr(store, "opener", None))


# --------------------------------------------------------------------------- #
# scope helpers
# --------------------------------------------------------------------------- #
def _scope_of(actor):
    """(is_global, memberships) from the authority — never from the request body."""
    return _rs.allowed_scopes(actor)


def _visible(is_global: bool, scopes, farm: str | None, plot: str | None) -> bool:
    if is_global:
        return True
    for member_farm, member_plot in scopes:
        if member_farm == "*" and not member_plot:
            return True
        if (member_farm or "") == (farm or "") and (plot in (None, "") or (member_plot or "") == plot):
            return True
    return False


def _concrete_scope(farm: str | None, plot: str | None) -> tuple[str | None, str | None]:
    """A caller may name a farm or leave it to a global principal; it may not name `*`.

    `*` is how the authority spells the global lane internally. Accepting it from a request
    would turn the wildcard into an identity a browser can assert, and `_selected` would then
    quietly read it as "no filter" while the echoed `scope_filter` claimed a wildcard.
    """
    if (farm or "").strip() == "*" or (plot or "").strip() == "*":
        raise HTTPException(
            status_code=422,
            detail="a scope selector names a concrete farm and plot; '*' is not an identity")
    return farm, plot


def _selected(is_global: bool, scopes, farm: str | None, plot: str | None,
              row_farm: str | None, row_plot: str | None) -> bool:
    """A row is listed only if it is visible **and** inside the caller's explicit filter.

    CP01-A (F-05c): the three read handlers authorized with the filter but selected with the
    caller's whole membership set, so an actor holding two farms asking for one farm received
    the other's rows while the response's own `scope_filter` claimed otherwise. Authorization
    is not selection, and echoing a filter that was not applied is a lie about the answer.
    """
    if not _visible(is_global, scopes, row_farm, row_plot):
        return False
    if farm in (None, "", "*"):
        return True
    if (row_farm or "") != farm:
        return False
    if plot in (None, ""):
        return True
    return (row_plot or "") == plot


def _alert_scope(alert: dict) -> tuple[str | None, str | None]:
    return alert.get("farm_id"), alert.get("plot_id")


def _alert_or_404(store, alert_id: str, actor):
    """An alert the caller may not see and an alert that does not exist answer the same.

    CWE-639: a distinguishable refusal turns the id space into an existence oracle over
    other tenants' alerts.
    """
    alert = store.alert(alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail={"code": "ALERT_UNKNOWN"})
    is_global, scopes = _scope_of(actor)
    if not _visible(is_global, scopes, alert.get("farm_id"), alert.get("plot_id")):
        raise HTTPException(status_code=404, detail={"code": "ALERT_UNKNOWN"})
    try:
        _rs.authority().require(actor, PERMISSION_ALERT_READ,
                                farm=alert.get("farm_id"), plot=alert.get("plot_id"))
    except Exception:                                  # noqa: BLE001 - translated below
        raise HTTPException(status_code=404, detail={"code": "ALERT_UNKNOWN"}) from None
    return alert


def _public_alert(alert: dict) -> dict:
    return {
        "alert_id": alert.get("alert_id"),
        "incident_id": alert.get("incident_id"),
        "state": alert.get("state"),
        "severity": alert.get("severity"),
        "source_family": alert.get("source_family"),
        "source_record_id": alert.get("source_record_id"),
        "source_state": alert.get("source_state"),
        "fact_kind": alert.get("fact_kind"),
        "scope": {"farm": alert.get("farm_id"), "plot": alert.get("plot_id")},
        "occurrences": alert.get("occurrences"),
        "state_version": alert.get("state_version"),
        "first_seen_utc": alert.get("first_seen_utc"),
        "last_seen_utc": alert.get("last_seen_utc"),
        "acked_utc": alert.get("acked_utc"),
        "acked_by": alert.get("acked_by"),
        "resolved_utc": alert.get("resolved_utc"),
        "resolved_by": alert.get("resolved_by"),
        "resolution_evidence_id": alert.get("resolution_evidence_id"),
    }


# --------------------------------------------------------------------------- #
# G03: capture request → upload → receipt → inference → status
# --------------------------------------------------------------------------- #
@router.get("/api/v1/captures/requests", tags=["G03 Capture"])
def list_capture_requests(farm: str | None = None, plot: str | None = None,
                          actor=Depends(g01_scope.current_actor)):
    """Pending capture requests the durable scheduler produced, in the caller's scope.

    The request's *binding* is not returned. The client addresses a capture by its
    server-derived request id and the server binds the upload to its own stored request,
    so a caller cannot supply a binding of its own making.
    """
    farm, plot = _concrete_scope(farm, plot)
    _rs.admit_scope(PERMISSION_CAPTURE_READ, farm, plot, actor=actor)
    store = _scheduler_store()
    is_global, scopes = _scope_of(actor)
    rows = []
    for record in store.camera_requests():
        if not _selected(is_global, scopes, farm, plot,
                         record.get("farm"), record.get("plot")):
            continue
        rows.append({
            "request_id": record.get("request_id"),
            "job_id": record.get("job_id"),
            "capture_identity": record.get("capture_identity"),
            "state": record.get("state"),
            "consumer_state": record.get("consumer_state"),
            "scope": {"farm": record.get("farm"), "plot": record.get("plot")},
            "requested_at_utc": record.get("requested_at_utc")
        })
    return {
        "contract": CAPTURE_CONTRACT,
        "scope_filter": {"farm": farm, "plot": plot},
        "requests": rows,
        "physical_capture_claimed": False,
        "note": ("a request exists because the durable worker executed an armed schedule; the "
                 "studio never claims a camera produced an image")
    }


@router.post("/api/v1/captures", tags=["G03 Capture"])
async def upload_capture(file: UploadFile = File(...), request_id: str = Form(...),
                         media_type: str = Form("image/jpeg"),
                         crop: str | None = Form(None),
                         actor=Depends(g01_scope.current_actor)):
    """Admit a provenance-recorded frame against a durable capture request."""
    store = _scheduler_store()
    pending = next((row for row in store.camera_requests()
                    if row.get("request_id") == request_id), None)
    if pending is None:
        raise HTTPException(status_code=404, detail={"code": "CAPTURE_REQUEST_UNKNOWN"})
    # CP01-A (F-05): the scope is the *stored* request's, never a body field, so a caller
    # who is not a member of that scope must not be able to tell this request from one that
    # does not exist. `admit_record` derives the scope from the record and answers the same
    # 404 body as the branch above; a caller who *is* a member but lacks the role still gets
    # a real 403, and no other exception is masked.
    _rs.admit_record(PERMISSION_CAPTURE_WRITE, pending,
                     actor=actor, not_found={"code": "CAPTURE_REQUEST_UNKNOWN"})
    if pending.get("state") not in ("pending_consumer", "requested", "open"):
        raise HTTPException(status_code=409,
                            detail={"code": "CAPTURE_REQUEST_NOT_PENDING",
                                    "state": pending.get("state")})
    if media_type not in ("image/jpeg", "image/png"):
        raise HTTPException(status_code=415,
                            detail={"code": "CAPTURE_MEDIA_TYPE_REFUSED",
                                    "detail": "only image/jpeg and image/png are admitted"})
    raw = await file.read(MAX_CAPTURE_BYTES + 1)
    if len(raw) > MAX_CAPTURE_BYTES:
        raise HTTPException(status_code=413, detail={"code": "CAPTURE_TOO_LARGE",
                                                    "limit_bytes": MAX_CAPTURE_BYTES})
    if not raw:
        raise HTTPException(status_code=422, detail={"code": "CAPTURE_EMPTY"})
    lifecycle = _camera_lifecycle(_allocation_root())
    binding = (pending.get("detail") or {}).get("capture_binding") or {}
    # F-02: which crop is this a picture of? Resolved from the authoritative crop session for
    # the request's own scope, pinned to the model the registry approves for it. A caller may
    # *declare* a crop, but a declaration that disagrees with the season is a refusal, not a
    # second opinion. An upload with no resolvable crop is refused: it would otherwise be
    # scored by whichever model the farm last loaded.
    from services.g03.crop_binding import resolve

    detail = pending.get("detail") or {}
    farm = pending.get("farm") or detail.get("farm") or binding.get("farm")
    plot = pending.get("plot") or detail.get("plot") or binding.get("plot")
    def _resolve_now():
        return resolve(
            sessions=_g01_authority().crop_sessions(actor),
            farm=farm, plot=plot, requested_crop=crop,
            registry_crops=_registry_crops(), approved_pins=_approved_pin_facts())

    try:
        crop_binding = _resolve_now()
    except Exception as exc:                           # noqa: BLE001 - the service's refusal
        raise _refuse(exc, prefix="g03-crop") from exc
    try:
        result = await run_in_threadpool(
            lifecycle.ingest, binding=binding, raw_bytes=raw,
            request_id=request_id, media_type=media_type, crop_binding=crop_binding,
            # P0-3: the same authoritative read runs again inside the receipt interval.
            crop_revalidator=_resolve_now)
    except HTTPException:
        raise
    except Exception as exc:                           # noqa: BLE001 - the service's own refusal
        raise _refuse(exc, prefix="g03-ingest") from exc
    result.pop("receipt", None)          # the row is large and adds nothing a caller needs
    result["contract"] = CAPTURE_CONTRACT
    result["actor"] = actor.user_id
    result["physical_capture_claimed"] = False
    result["note"] = ("the frame was supplied by the operator; this is a durable upload "
                      "receipt, not a claim that a camera captured it")
    # P0-2: ``result["crop_binding"]`` is the lifecycle's answer. A duplicate delivery returns
    # the binding the receipt recorded -- never the one this request happened to resolve.
    result.pop("receipt", None)
    return result


@router.post("/api/v1/captures/direct-analysis", tags=["G03 Capture"])
async def direct_analysis(file: UploadFile = File(...), farm: str = Form(...),
                          plot: str = Form(...),
                          actor=Depends(g01_scope.current_actor)):
    """Score one frame without recording it — as the *plot's* crop, in the plot's environment.

    UX-CP05 P0-4. The notebook used to send a hard-coded ``greenhouse`` setting with every
    direct analysis, so an open-field plot was scored with greenhouse guidance and nothing in
    the answer said so. Here both facts come from the farm's own records:

    * the **crop** from the plot's active crop session (the same resolver the durable path
      uses, so the two paths cannot disagree about what is planted);
    * the **environment** from the plot's authoritative record in G01.

    Nothing durable is created: no capture row, no receipt, no inference job. The response
    says ``durable_capture: false`` so a screen cannot present it as one.
    """
    from services.g03.crop_binding import resolve as _resolve_crop

    environment = _plot_environment(actor, farm=farm, plot=plot)
    try:
        binding = _resolve_crop(
            sessions=_g01_authority().crop_sessions(actor),
            farm=farm, plot=plot, requested_crop=None,
            registry_crops=_registry_crops(), approved_pins=_approved_pin_facts())
    except Exception as exc:                           # noqa: BLE001 - the service's refusal
        raise _refuse(exc, prefix="g03-crop") from exc

    raw = await file.read(MAX_CAPTURE_BYTES + 1)
    if len(raw) > MAX_CAPTURE_BYTES:
        raise HTTPException(status_code=413, detail={"code": "CAPTURE_TOO_LARGE",
                                                    "limit_bytes": MAX_CAPTURE_BYTES})
    if not raw:
        raise HTTPException(status_code=422, detail={"code": "CAPTURE_EMPTY"})

    from agrisense.api import (evaluate_disease_prediction, predict, read_upload,
                               select_model)

    crop = binding["crop"]
    try:
        _, selected_entry = select_model(crop, None)
    except Exception as exc:                           # noqa: BLE001 - the registry's refusal
        raise _refuse(exc, prefix="g03-model") from exc
    try:
        image, image_info = await run_in_threadpool(read_upload, raw)
    except Exception as exc:                           # noqa: BLE001 - the image's refusal
        raise HTTPException(status_code=422,
                            detail={"code": "IMAGE_INVALID", "detail": str(exc),
                                    "boundary": "g03-image"}) from exc
    try:
        prediction = await run_in_threadpool(predict, crop, image, None)
    except Exception as exc:                           # noqa: BLE001 - the runtime's refusal
        code = type(exc).__name__
        detail = str(exc)
        raise HTTPException(status_code=503,
                            detail={"code": code, "detail": detail,
                                    "boundary": "g03-model"}) from exc
    guidance = evaluate_disease_prediction(prediction, stage=None, setting=environment)
    return {
        "kind": "direct",
        "crop": crop,
        "crop_session_id": binding.get("crop_session_id"),
        "crop_source": "plot_crop_session",
        "environment": environment,
        "environment_source": "plot_record",
        "label": prediction.get("predicted_class") or prediction.get("label"),
        "rawLabel": prediction.get("raw_predicted_class") or prediction.get("raw_label"),
        "status": prediction.get("status"),
        "confidence": prediction.get("confidence"),
        "confidenceUnit": prediction.get("confidence_unit")
        or (selected_entry or {}).get("confidence_unit") or "probability",
        "modelVersion": (selected_entry or {}).get("version")
        or prediction.get("model_version"),
        "releaseStatus": (selected_entry or {}).get("release_status"),
        "rule5": guidance,
        "limitations": [
            "Experimental classification, not a confirmed diagnosis.",
            "Guidance reviewed=false is not specialist-approved.",
            "No pesticide, fertilizer dose, or device actuation is generated from image "
            "predictions.",
            "Model release status: %s. Not a guarantee of diagnosis."
            % ((selected_entry or {}).get("release_status") or "development_only"),
        ],
        "imageValidation": image_info,
        "physicalCaptureClaimed": False,
        "diagnosisConfirmed": False,
        # The whole point of this route: the answer is not a record.
        "durableCapture": False,
        "note": ("this answer was produced for the frame supplied; nothing durable was "
                 "created and no capture request was consumed"),
    }


def _plot_environment(actor, *, farm: str, plot: str) -> str:
    """The plot's own declared environment, or a refusal — never a default.

    ``greenhouse`` used to be the default in the frame endpoint, which meant an open-field
    plot received greenhouse guidance. The farm record is authoritative; a plot the farm does
    not describe is a refusal, and the caller is told which record is missing.
    """
    authority = _g01_authority()
    farm_n = (farm or "").strip().lower()
    plot_n = (plot or "").strip().lower()
    if not farm_n or not plot_n:
        raise HTTPException(status_code=400,
                            detail={"code": "SCOPE_INCOMPLETE",
                                    "detail": "a direct analysis names one farm and one plot"})
    _rs.admit_scope(PERMISSION_CAPTURE_READ, farm_n, plot_n, actor=actor)
    records = (authority.farms(actor) or {}).get("farms") or []
    record = next((row for row in records if str(row.get("farm") or "").lower() == farm_n), None)
    if record is None:
        raise HTTPException(status_code=404,
                            detail={"code": "FARM_RECORD_ABSENT",
                                    "detail": f"this account holds no record of {farm_n!r}"})
    plots = record.get("plots") or []
    entry = next((row for row in plots if str(row.get("plot") or "").lower() == plot_n), None)
    if entry is None:
        raise HTTPException(status_code=404,
                            detail={"code": "PLOT_RECORD_ABSENT",
                                    "detail": f"{farm_n!r} describes no plot {plot_n!r}"})
    environment = str(entry.get("environment") or "").strip().lower()
    if environment not in ("greenhouse", "open_field"):
        raise HTTPException(status_code=422,
                            detail={"code": "PLOT_ENVIRONMENT_UNKNOWN",
                                    "detail": "the plot record declares no usable environment"})
    return environment


@router.get("/api/v1/captures/history", tags=["G03 Capture"])
def capture_history(farm: str, plot: str | None = None, limit: int = 25,
                    actor=Depends(g01_scope.current_actor)):
    """The scope's durable captures, as G03 recorded them.

    This is a read of the store's own rows, not a page-side log: the crop is the one the
    capture was bound to (or ``UNBOUND`` for a legacy record), and the label is only present
    when a settled result carries one.
    """
    farm_concrete, plot_concrete = _concrete_scope(farm, plot)
    _rs.admit_scope(PERMISSION_CAPTURE_READ, farm_concrete, plot_concrete, actor=actor)
    lifecycle = _camera_lifecycle(_allocation_root())
    rows = lifecycle.store.capture_history(farm=farm_concrete, plot=plot_concrete,
                                           limit=max(1, min(int(limit), 100)))
    return {
        "contract": CAPTURE_CONTRACT,
        "scope_filter": {"farm": farm_concrete, "plot": plot_concrete},
        "count": len(rows),
        "captures": rows,
        "physical_capture_claimed": False,
        "note": ("each row is G03's own durable record; a capture the operator uploaded is "
                 "not evidence that a camera captured it, and a label is not a diagnosis")
    }


@router.get("/api/v1/captures/{capture_id}", tags=["G03 Capture"])
def capture_status(capture_id: str, actor=Depends(g01_scope.current_actor)):
    lifecycle = _camera_lifecycle(_allocation_root())
    receipt = lifecycle.store.receipt(capture_id)
    if receipt is None:
        raise HTTPException(status_code=404, detail={"code": "CAPTURE_UNKNOWN"})
    scope = (receipt.get("identity") or {}).get("scope") or {}
    # CP01-A (F-05): a capture outside the caller's scope answers exactly like one that
    # never existed -- same status, same body. An explicit scope the caller supplied is
    # *not* this path; it is refused with 403 by admit_scope on the list boundary.
    _rs.admit_record(PERMISSION_CAPTURE_READ, {"farm": scope.get("farm"),
                                               "plot": scope.get("plot")},
                     actor=actor, not_found={"code": "CAPTURE_UNKNOWN"})
    status = lifecycle.status(capture_id)
    return {
        "contract": CAPTURE_CONTRACT,
        "capture": status,
        "receipt_scope": {"farm": scope.get("farm"), "plot": scope.get("plot")},
        "evidence_tier": "DURABLE_UPLOAD_RECEIPT",
        "physical_capture_claimed": False
    }


@router.post("/api/v1/captures/{capture_id}/inference", tags=["G03 Capture"])
async def run_capture_inference(capture_id: str, actor=Depends(g01_scope.current_actor)):
    """Execute the capture's registered inference job through the approved runtime.

    An unavailable runtime is reported as unavailable. The route never substitutes a label
    from the registry, a fixture or a previous capture.
    """
    lifecycle = _camera_lifecycle(_allocation_root())
    receipt = lifecycle.store.receipt(capture_id)
    if receipt is None:
        raise HTTPException(status_code=404, detail={"code": "CAPTURE_UNKNOWN"})
    scope = (receipt.get("identity") or {}).get("scope") or {}
    # CP01-A (F-05): same masking as the read above -- and because the admission happens
    # before any execution, a refused caller causes no durable mutation at all.
    _rs.admit_record(PERMISSION_CAPTURE_WRITE, {"farm": scope.get("farm"),
                                                "plot": scope.get("plot")},
                     actor=actor, not_found={"code": "CAPTURE_UNKNOWN"})
    status = lifecycle.status(capture_id)
    job_id = status.get("job_id")
    if not job_id:
        raise HTTPException(status_code=409, detail={"code": "CAPTURE_INFERENCE_JOB_ABSENT"})
    try:
        outcome = await run_in_threadpool(lifecycle.run_inference, job_id,
                                          worker_id=f"studio-{actor.user_id}")
    except HTTPException:
        raise
    except Exception as exc:                           # noqa: BLE001 - the service's own refusal
        raise _refuse(exc, prefix="g03-inference") from exc
    return {
        "contract": CAPTURE_CONTRACT,
        "capture_id": capture_id,
        "job_id": job_id,
        "outcome": outcome,
        "status": lifecycle.status(capture_id),
        "physical_capture_claimed": False,
        "note": "a prediction is not a diagnosis and is not an authorization"
    }


# --------------------------------------------------------------------------- #
# G04: alert read → acknowledge → resolve, notification state
# --------------------------------------------------------------------------- #
#: G04 refusal codes that describe a *precondition* on durable state rather than bad input.
_PRECONDITION_CODES = {
    "STATE_CONFLICT", "ALERT_NOT_OPEN", "ALERT_NOT_FOUND", "EVIDENCE_NOT_DURABLE",
    "RECOVERY_STALE", "PRODUCER_UNVERIFIED", "RECEIPT_UNVERIFIED", "ALERT_ALREADY_RESOLVED",
    "NO_RECOVERY_EVENT",
}


def _refuse(exc, *, prefix: str = "") -> HTTPException:
    """Translate a service refusal without flattening it: the code is the contract."""
    code = str(getattr(exc, "code", None) or type(exc).__name__)
    status = 409 if code in _PRECONDITION_CODES else 422
    detail = {"code": code, "detail": str(exc)}
    if prefix:
        detail["boundary"] = prefix
    return HTTPException(status_code=status, detail=detail)


class AlertActIn(BaseModel):
    """An operator act on one alert. Version fencing is optional but never replaced.

    There is deliberately no free-text evidence field. G04's `resolve()` takes its evidence
    from the producer's own durable recovery record and refuses without one; accepting prose
    here and then dropping it would be a worse lie than refusing it. `extra="forbid"` makes
    that refusal explicit (HTTP 422) instead of silently ignored.
    """

    model_config = ConfigDict(extra="forbid")

    expected_version: int | None = None


class AlertSyncIn(BaseModel):
    """Admit alerts derived from durable producer evidence.

    `capture_ids` narrows the G03 sweep. Omitting it sweeps every capture in the caller's
    scope, which is what the studio's refresh does.
    """

    model_config = ConfigDict(extra="forbid")

    capture_ids: list[str] = Field(default_factory=list)
    farm: str | None = None
    plot: str | None = None


@router.get("/api/v1/alerts", tags=["G04 Alerts"])
def list_alerts(farm: str | None = None, plot: str | None = None, state: str | None = None,
                actor=Depends(g01_scope.current_actor)):
    farm, plot = _concrete_scope(farm, plot)
    _rs.admit_scope(PERMISSION_ALERT_READ, farm, plot, actor=actor)
    store = _alert_store(_allocation_root())
    is_global, scopes = _scope_of(actor)
    wanted = {part.strip().upper() for part in (state or "").split(",") if part.strip()}
    rows = []
    for alert in store.alerts():
        if alert.get("tenant_id") != _tenant():
            continue
        if not _selected(is_global, scopes, farm, plot,
                         alert.get("farm_id"), alert.get("plot_id")):
            continue
        if wanted and str(alert.get("state") or "").upper() not in wanted:
            continue
        rows.append(_public_alert(alert))
    return {
        "contract": ALERT_CONTRACT,
        "scope_filter": {"farm": farm, "plot": plot, "state": sorted(wanted) or None},
        "alerts": rows,
        "delivery": "disabled",
        "note": ("alert state is G04's own durable row; notification delivery is disabled on "
                 "this host and is never inferred from an alert's state")
    }


@router.get("/api/v1/alerts/summary", tags=["G04 Alerts"])
def alerts_summary(farm: str | None = None, plot: str | None = None,
                   actor=Depends(g01_scope.current_actor)):
    farm, plot = _concrete_scope(farm, plot)
    _rs.admit_scope(PERMISSION_ALERT_READ, farm, plot, actor=actor)
    store = _alert_store(_allocation_root())
    is_global, scopes = _scope_of(actor)
    counts = {"ACTIVE": 0, "ACKNOWLEDGED": 0, "RESOLVED": 0, "MUTED": 0}
    for alert in store.alerts():
        if alert.get("tenant_id") != _tenant():
            continue
        if not _selected(is_global, scopes, farm, plot,
                         alert.get("farm_id"), alert.get("plot_id")):
            continue
        key = str(alert.get("state") or "UNKNOWN").upper()
        counts[key] = counts.get(key, 0) + 1
    return {
        "contract": ALERT_CONTRACT,
        "counts": counts,
        "scope_filter": {"farm": farm, "plot": plot},
        "audit": store.audit_chain(verify=True),
        "delivery": "disabled"
    }


@router.get("/api/v1/alerts/{alert_id}", tags=["G04 Alerts"])
def read_alert(alert_id: str, actor=Depends(g01_scope.current_actor)):
    store = _alert_store(_allocation_root())
    alert = _alert_or_404(store, alert_id, actor)
    notifications = [row for row in store.notifications()
                     if row.get("alert_id") == alert_id]
    return {
        "contract": ALERT_CONTRACT,
        "alert": _public_alert(alert),
        "notifications": [{"notification_id": row.get("notification_id"),
                           "channel": row.get("channel"), "state": row.get("state"),
                           "attempt_count": row.get("attempt_count"),
                           "last_outcome": row.get("last_outcome")}
                          for row in notifications],
        "delivery": "disabled",
        "incident": next((inc for inc in store.incidents()
                          if inc.get("incident_id") == alert.get("incident_id")), None)
    }


@router.post("/api/v1/alerts/sync", tags=["G04 Alerts"])
async def sync_alerts(item: AlertSyncIn, actor=Depends(g01_scope.current_actor)):
    """Admit alerts from the durable producer evidence (G02 handoffs, G03 captures).

    G04 re-reads each producer's own record before admitting anything
    (`_verify_producer_evidence`), so this route cannot manufacture an alert: it can only
    ask G04 to look at what the producers actually wrote.
    """
    item.farm, item.plot = _concrete_scope(item.farm, item.plot)
    _rs.admit_scope(PERMISSION_ALERT_ACT, item.farm, item.plot, actor=actor)
    root = _allocation_root()
    store = _alert_store(root)
    scope_crop = _scope_crop(actor, item.farm, item.plot)
    lifecycle = _alert_lifecycle(store, actor, farm=item.farm, plot=item.plot,
                                 resolved_crop=(scope_crop or {}).get("crop"))
    is_global, scopes = _scope_of(actor)

    g02_result = {"admitted": [], "skipped": []}
    try:
        # CP01-A (F-05d): the explicit scope authorizes the call *and* selects what may be
        # admitted. Without this, a caller in one farm could make G04 create alerts from
        # another farm's producer facts -- a durable write outside the scope it named.
        g02_result = lifecycle.admit_g02(scope=(item.farm, item.plot))
    except Exception as exc:                           # noqa: BLE001 - reported, not hidden
        g02_result = {"admitted": [], "skipped": [{"reason": getattr(exc, "code", None)
                                                   or type(exc).__name__}]}

    # CP02-P0 (B): the *requested* scope selects the sweep, for both the automatic
    # discovery below and the caller's explicit ids. Membership decides whether the caller
    # may ask at all (admit_scope above); the selection decides what is read and promoted.
    admitted, skipped = [], []
    candidates: list[tuple[str, dict | None]] = []
    explicit = [str(value) for value in item.capture_ids]

    if explicit:
        for capture_id in explicit:
            try:
                evidence = lifecycle.capture_evidence(capture_id)
            except Exception:                          # noqa: BLE001 - masked on purpose
                evidence = None
            scope = ((evidence or {}).get("receipt") or {}).get("scope") or {}
            if evidence is None or not _selected(is_global, scopes, item.farm, item.plot,
                                                scope.get("farm"), scope.get("plot")):
                # A capture in another farm and a capture that never existed answer the
                # same way, and neither is echoed back with a reason of its own: a distinct
                # reason, a distinct id or a distinct count would rebuild the oracle the
                # read routes just closed.
                skipped.append({"reason": "CAPTURE_NOT_IN_SELECTED_SCOPE"})
                continue
            candidates.append((capture_id, evidence))
    else:
        # G03's own job rows name the captures that have a receipt; there is no separate
        # receipt listing, and inventing one here would be a second reader of G03's state.
        g03 = _camera_lifecycle(root)
        seen: set[str] = set()
        for job in g03.store.jobs():
            capture_id = job.get("capture_id")
            if not capture_id or capture_id in seen:
                continue
            seen.add(capture_id)
            receipt = g03.store.receipt(capture_id)
            scope = ((receipt or {}).get("identity") or {}).get("scope") or {}
            if _selected(is_global, scopes, item.farm, item.plot,
                         scope.get("farm"), scope.get("plot")):
                candidates.append((capture_id, None))

    for capture_id, known in candidates:
        evidence = known
        if evidence is None:
            try:
                evidence = lifecycle.capture_evidence(capture_id)
            except Exception as exc:                   # noqa: BLE001 - translated
                skipped.append({"capture_id": capture_id,
                                "reason": getattr(exc, "code", None) or type(exc).__name__})
                continue
        try:
            outcome = await run_in_threadpool(lifecycle.admit_g03, evidence,
                                              capture_id=capture_id)
        except Exception as exc:                       # noqa: BLE001 - translated
            skipped.append({"capture_id": capture_id,
                            "reason": getattr(exc, "code", None) or type(exc).__name__})
            continue
        admitted.extend(outcome.get("admitted") or [])
        skipped.extend(outcome.get("skipped") or [])

    return {
        "contract": ALERT_CONTRACT,
        "admitted": admitted,
        "skipped": skipped,
        "g02": g02_result,
        "captures_considered": len(candidates),
        "delivery": "disabled",
        "note": ("an admitted alert is G04's own durable row with its own audit entry; a "
                 "notification is an intent, and delivery is disabled on this host")
    }


@router.post("/api/v1/alerts/{alert_id}/acknowledge", tags=["G04 Alerts"])
def acknowledge_alert(alert_id: str, item: AlertActIn | None = None,
                      actor=Depends(g01_scope.current_actor)):
    store = _alert_store(_allocation_root())
    alert = _alert_or_404(store, alert_id, actor)
    _rs.admit_scope(PERMISSION_ALERT_ACT, *_alert_scope(alert), actor=actor)
    lifecycle = _alert_lifecycle(store, actor, farm=alert.get("farm"),
                                 plot=alert.get("plot"))
    try:
        result = lifecycle.acknowledge(alert_id, actor=actor.user_id,
                                       expected_version=(item.expected_version
                                                         if item else None))
    except HTTPException:
        raise
    except Exception as exc:                           # noqa: BLE001 - the service's own refusal
        raise _refuse(exc, prefix="g04-acknowledge") from exc
    return {"contract": ALERT_CONTRACT, "alert": _public_alert(store.alert(alert_id)),
            "result": result, "acknowledged_by": actor.user_id}


@router.post("/api/v1/alerts/{alert_id}/resolve", tags=["G04 Alerts"])
def resolve_alert(alert_id: str, item: AlertActIn | None = None,
                  actor=Depends(g01_scope.current_actor)):
    """Close an incident on the producer's own durable recovery evidence.

    G04 reads G02's audit, verifies the recovery's identity and that it is causally after the
    fault. Nothing in this request can supply that evidence, so an alert whose producer has
    recorded no recovery is refused (`EVIDENCE_NOT_DURABLE`) -- which is the honest answer,
    not a gap to be worked around here.
    """
    store = _alert_store(_allocation_root())
    alert = _alert_or_404(store, alert_id, actor)
    _rs.admit_scope(PERMISSION_ALERT_ACT, *_alert_scope(alert), actor=actor)
    lifecycle = _alert_lifecycle(store, actor, farm=alert.get("farm"),
                                 plot=alert.get("plot"))
    try:
        result = lifecycle.resolve(alert_id, actor=actor.user_id,
                                   expected_version=(item.expected_version if item else None))
    except HTTPException:
        raise
    except Exception as exc:                           # noqa: BLE001 - the service's own refusal
        raise _refuse(exc, prefix="g04-resolve") from exc
    return {"contract": ALERT_CONTRACT, "alert": _public_alert(store.alert(alert_id)),
            "result": result, "resolved_by": actor.user_id,
            "note": "resolution evidence is G04's durable G02 readback, not a caller assertion"}


@router.get("/api/v1/notifications", tags=["G04 Alerts"])
def list_notifications(actor=Depends(g01_scope.current_actor)):
    """Outbox state, as G04 recorded it. Nothing is delivered by this route."""
    _rs.authority().require(actor, PERMISSION_NOTIFY)
    store = _alert_store(_allocation_root())
    is_global, scopes = _scope_of(actor)
    rows = []
    for row in store.notifications():
        if not _visible(is_global, scopes, row.get("farm_id"), row.get("plot_id")):
            continue
        rows.append({"notification_id": row.get("notification_id"),
                     "alert_id": row.get("alert_id"),
                     "channel": row.get("channel"), "state": row.get("state"),
                     "attempt_count": row.get("attempt_count"),
                     "last_outcome": row.get("last_outcome"),
                     "last_error": row.get("last_error"),
                     "created_utc": row.get("created_utc")})
    return {
        "contract": ALERT_CONTRACT,
        "notifications": rows,
        "delivery": "disabled",
        "note": ("no dispatcher is configured, so every intent stays an intent; this route "
                 "neither delivers nor marks anything delivered")
    }
