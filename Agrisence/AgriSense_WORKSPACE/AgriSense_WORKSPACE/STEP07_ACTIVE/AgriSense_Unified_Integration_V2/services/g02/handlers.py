"""The G02 job handlers: thin, truthful adapters over the accepted domain services.

Every handler here is an adapter, not an implementation. It validates what it was
given, calls the accepted service, and translates the service's own outcome into a
scheduler outcome. Nothing in this file decides agronomy, thresholds, safety or
authority.

Outcome vocabulary (and why it is this small):

``effect``    the domain service produced its durable result; a receipt is recorded.
``deferred``  the work is legitimate but the resource is owned right now (e.g. the
              supervised gateway holds the F02 executor). Retry with backoff. It is
              never counted as a successful monitoring cycle.
``blocked``   structurally impossible: the handler is not installed, the policy is not
              approved, the required inputs are absent or the scope was revoked. A
              precise, terminal, attributable answer.
``failed``    the service raised, or reported its own failure. Retryable when the
              service's error kind is transient.
"""
from __future__ import annotations

from dataclasses import dataclass, field

FAMILY_MONITORING = "monitoring.projection"
FAMILY_IRRIGATION = "soil.irrigation.advisory"
FAMILY_CAMERA = "camera.capture.request"
FAMILY_CLIMATE = "climate.ventilation.advisory"

#: Families this build actually implements, with the property that makes retry safe.
FAMILIES = {
    FAMILY_MONITORING: {
        "effect": "f02c_projection",
        "idempotent_effect": True,
        "real_handler": True,
        "description": "F02-C status projection through the accepted worker",
    },
    FAMILY_IRRIGATION: {
        "effect": "rule4_advisory",
        "idempotent_effect": True,
        "real_handler": True,
        "description": "Rule 4 software-only irrigation advisory (never actuates)",
    },
    FAMILY_CAMERA: {
        "effect": "camera_capture_request",
        "idempotent_effect": True,
        "real_handler": True,
        "description": "scoped capture request bound to the P6 contract",
    },
    FAMILY_CLIMATE: {
        "effect": None,
        "idempotent_effect": True,
        "real_handler": False,
        "description": "declared, not installed in this build",
    },
}


@dataclass(frozen=True)
class HandlerOutcome:
    kind: str                     # effect | deferred | blocked | failed
    code: str
    detail: str = ""
    effect_kind: str | None = None
    detail_json: dict = field(default_factory=dict)
    retryable: bool = True


def _policy_from_selector(selector):
    """Named policy selection only. The accepted worker has no implicit policy."""
    if selector in (None, "", "none"):
        return None
    if selector == "synthetic_test_policy":
        from iot.f02c_contracts import SYNTHETIC_TEST_POLICY
        return SYNTHETIC_TEST_POLICY
    raise ValueError(f"unknown policy selector {selector!r}")


# --------------------------------------------------------------------------- #
# monitoring
# --------------------------------------------------------------------------- #
def monitoring_projection(job, context) -> HandlerOutcome:
    """Run the accepted F02-C projection once.

    The F02 sandbox has ONE owner. ``evaluate_once`` takes the managed ownership lease
    itself, so when the supervised gateway (or another worker) holds it, this handler
    returns ``deferred/OWNER_BUSY`` and the scheduler backs off. A recurring ownership
    refusal is therefore visible in the job's attempts and worker health, and is never
    reported as a completed monitoring cycle.
    """
    from iot import f02c_worker

    payload = job.get("payload") or {}
    root = context.root
    environment = context.environment
    try:
        policy = _policy_from_selector(payload.get("policy_selector"))
    except ValueError as exc:
        return HandlerOutcome("blocked", "POLICY_NOT_APPROVED", str(exc))
    summary = f02c_worker.evaluate_once(root=root, environment=environment, policy=policy)
    outcome = summary.get("outcome")
    if outcome == "completed":
        return HandlerOutcome(
            "effect", "PROJECTION_COMPLETED",
            f"nodes={summary.get('nodes')} channels={summary.get('channels')}",
            effect_kind="f02c_projection", detail_json=summary)
    reason = str(summary.get("reason") or "")
    if outcome == "refused" and reason.startswith("OWNERSHIP"):
        return HandlerOutcome("deferred", "OWNER_BUSY", reason)
    if outcome == "refused":
        return HandlerOutcome("blocked", "PROJECTION_REFUSED", reason, retryable=False)
    return HandlerOutcome("failed", "PROJECTION_" + str(outcome).upper(), reason)


# --------------------------------------------------------------------------- #
# irrigation advisory
# --------------------------------------------------------------------------- #
def _reading(spec, label: str):
    """Build the accepted ``Reading`` from a job payload field, or refuse it."""
    from rules.common import Reading

    if not isinstance(spec, dict):
        raise ValueError(f"{label} is required")
    value = spec.get("value")
    unit = spec.get("unit")
    if value is None or not isinstance(unit, str) or not unit:
        raise ValueError(f"{label} requires a numeric value and a unit")
    when = spec.get("timestamp")
    timestamp = None
    if when is not None:
        from services.g02.store import parse
        timestamp = parse(when) if isinstance(when, str) else when
    return Reading(value, unit, timestamp=timestamp, method=spec.get("method"),
                   quality=spec.get("quality", "ok"), source=spec.get("source"))


def irrigation_advisory(job, context) -> HandlerOutcome:
    """Rule 4, software-only, advisory. It cannot actuate and does not pretend to.

    A recommendation is a *recommendation*: the handler records the decision as its
    effect. No pump command, no dose confirmation and no physical delivery is created
    here — the accepted pump lifecycle remains the only path to that, under its own
    authority.
    """
    from services import rule4_simulation

    payload = job.get("payload") or {}
    try:
        profiles = rule4_simulation.load_simulation_thresholds(
            payload.get("profile_file"))
    except Exception as exc:                                  # noqa: BLE001
        return HandlerOutcome("blocked", "POLICY_NOT_APPROVED",
                              f"simulation policy unavailable: {exc}", retryable=False)
    required = ("crop", "stage", "medium", "method")
    missing = [name for name in required
               if not isinstance(payload.get(name), str) or not payload.get(name)]
    if missing:
        return HandlerOutcome("blocked", "INPUTS_INCOMPLETE",
                              "missing " + ", ".join(sorted(missing)), retryable=False)
    try:
        moisture = _reading(payload.get("moisture"), "moisture")
        water_level = None
        if payload.get("water_level") is not None:
            water_level = _reading(payload.get("water_level"), "water_level")
    except (ValueError, Exception) as exc:                    # noqa: BLE001
        return HandlerOutcome("blocked", "INPUTS_INVALID", str(exc), retryable=False)
    dose = payload.get("dose") or {}
    state = payload.get("state") or {}
    if not isinstance(dose, dict) or not isinstance(state, dict):
        return HandlerOutcome("blocked", "INPUTS_INVALID", "dose/state must be objects",
                              retryable=False)
    tunables = {name: payload[name] for name in
                ("tank_unit", "low_tank_pct", "flow_tolerance_pct", "require_flow_feedback",
                 "max_age_s", "tank_max_age_s")
                if payload.get(name) is not None}
    try:
        result = rule4_simulation.simulation_irrigation_decision(
            payload["crop"], payload["stage"], payload["medium"], moisture, water_level,
            dose, state, method=payload["method"], now=context.now,
            environment=payload.get("environment", "greenhouse"),
            simulation_profiles=profiles, **tunables)
    except rule4_simulation.Rule4SimulationError as exc:
        return HandlerOutcome("blocked", "RULE4_REFUSED", str(exc), retryable=False)
    except Exception as exc:                                  # noqa: BLE001
        return HandlerOutcome("failed", "RULE4_ERROR", f"{type(exc).__name__}: {exc}")
    details = dict(getattr(result, "details", {}) or {})
    decision = details.get("decision") or getattr(result, "decision", None)
    advice = {
        "decision": decision,
        "reasons": list(getattr(result, "reasons", []) or []),
        "details": details,
    }
    return HandlerOutcome("effect", f"RULE4_{str(decision).upper()}",
                          "advisory only; no actuation", effect_kind="rule4_advisory",
                          detail_json=advice)


# --------------------------------------------------------------------------- #
# camera
# --------------------------------------------------------------------------- #
def camera_capture(job, context) -> HandlerOutcome:
    """Record a scoped capture request against the P6 contract.

    G03 is not installed in this build. The honest answer is a durable request whose
    ``consumer_state`` is ``UNAVAILABLE``: no image is fabricated, no inference result
    is invented, and the job is *blocked* on a named dependency rather than reported as
    a successful capture. Other families continue to run.
    """
    from services.g02 import camera

    payload = job.get("payload") or {}
    scope = payload.get("scope") or {}
    if not isinstance(scope, dict):
        return HandlerOutcome("blocked", "INPUTS_INVALID", "scope must be an object",
                              retryable=False)
    consumer_state = camera.consumer_state()
    record = camera.request_capture(
        store=context.store, job=job, scope=scope, consumer_state=consumer_state,
        now=context.now)
    if consumer_state == camera.UNAVAILABLE:
        return HandlerOutcome(
            "blocked", "CAMERA_CONSUMER_UNAVAILABLE",
            "the G03 capture consumer is not installed; the request is durable and "
            "pending, no image or inference result was produced",
            detail_json=record, retryable=False)
    return HandlerOutcome("effect", "CAMERA_REQUEST_ISSUED", record["request_id"],
                          effect_kind="camera_capture_request", detail_json=record)


#: The registry the worker dispatches through. Absence is a first-class outcome.
HANDLERS = {
    FAMILY_MONITORING: monitoring_projection,
    FAMILY_IRRIGATION: irrigation_advisory,
    FAMILY_CAMERA: camera_capture,
}


def handler_for(job_family: str):
    return HANDLERS.get(job_family)


def family_supported(job_family: str) -> bool:
    return bool(FAMILIES.get(job_family, {}).get("real_handler"))
