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

import os
from dataclasses import dataclass, field

FAMILY_MONITORING = "monitoring.projection"
FAMILY_IRRIGATION = "soil.irrigation.advisory"
FAMILY_CAMERA = "camera.capture.request"
FAMILY_CLIMATE = "climate.ventilation.advisory"

#: Families this build actually implements, with the property that makes retry safe.
#: ``probe`` names the function that can *prove* what a crashed attempt did. A family
#: without a probe can never be re-run after an interrupted attempt: reconciliation can
#: only mark it ``EFFECT_OUTCOME_UNCERTAIN``. Retry safety is therefore a property of the
#: real handler, not of a boolean declaration.
FAMILIES = {
    FAMILY_MONITORING: {
        "effect": "f02c_projection",
        "probe": "monitoring",
        "real_handler": True,
        "description": "F02-C status projection through the accepted worker",
    },
    FAMILY_IRRIGATION: {
        "effect": "rule4_advisory",
        "probe": "irrigation",
        "real_handler": True,
        "description": "Rule 4 software-only irrigation advisory (never actuates)",
    },
    FAMILY_CAMERA: {
        "effect": "camera_capture_request",
        "probe": "camera",
        "real_handler": True,
        "description": "scoped capture request bound to the P6 contract",
    },
    FAMILY_CLIMATE: {
        "effect": None,
        "probe": None,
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


def _effect_gate(context):
    """The protected-effect boundary, as a callable.

    Handlers call it *immediately before* the durable effect, never once at the top:
    the whole point is that authority is re-derived at the boundary, not carried from
    the start of the cycle.
    """
    gate = getattr(context, "effect_gate", None)
    if gate is None:
        return lambda: None
    return gate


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
    cycle_id = projection_cycle_id(job)
    _effect_gate(context)()          # re-derived authority, immediately before the effect
    summary = f02c_worker.evaluate_once(root=root, environment=environment, policy=policy,
                                        cycle_id=cycle_id)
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
    _effect_gate(context)()          # re-derived authority, immediately before the effect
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
    _effect_gate(context)()          # re-derived authority, immediately before the effect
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


# --------------------------------------------------------------------------- #
# effect probes: what can actually be proven after an interrupted attempt
# --------------------------------------------------------------------------- #
def projection_cycle_id(job: dict) -> str:
    """The projection cycle identity a scheduled occurrence asks for.

    Stable, server-derived and unique per attempt: the F02-C cycle row written by a
    successful projection therefore names the attempt that produced it, which is what
    makes ``EFFECT_COMMITTED`` provable rather than guessed.
    """
    return f"g02:{job['job_id']}:{job.get('attempt_no') or 1}"


def probe_monitoring(store, job_id: str) -> str:
    """Did the projection commit for this job's attempt?"""
    from services.g02.store import (EFFECT_COMMITTED, EFFECT_OUTCOME_UNCERTAIN, NO_EFFECT,
                                    parse)
    job = store.job(job_id)
    attempt = (store.attempts(job_id) or [None])[-1]
    if job is None or not attempt:
        return EFFECT_OUTCOME_UNCERTAIN
    cycle_id = projection_cycle_id({**job, "attempt_no": attempt["attempt_no"]})
    db_path = os.path.join(str(store.root), "f02.sqlite3")
    try:
        from iot.f02_database import DB_NAME
        db_path = os.path.join(str(store.root), DB_NAME)
    except Exception:                                          # noqa: BLE001
        pass
    if not os.path.isfile(db_path):
        # No F02 sandbox at this root: nothing could have been projected.
        return NO_EFFECT
    from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener
    opener = ManagedSqliteOpener(campaign_id=f"g02-probe:{os.getpid()}")
    try:
        with opener.managed_connection(db_path, operation_id="g02-scheduler-effect-probe",
                                       isolation_level=None, commit_on_success=False) as read:
            row = read.execute(
                "SELECT outcome FROM f02c_evaluation_cycle WHERE cycle_id=?",
                (cycle_id,)).fetchone()
    except Exception:                                          # noqa: BLE001
        return EFFECT_OUTCOME_UNCERTAIN
    if row is None:
        return NO_EFFECT
    return EFFECT_COMMITTED if row[0] == "completed" else NO_EFFECT


def probe_irrigation(store, job_id: str) -> str:
    """Rule 4 is a pure function over the payload: it writes nothing outside the receipt.

    So "no receipt" *provably* means no effect — this is a property of the handler, not
    an assumption about the crash.
    """
    from services.g02.store import EFFECT_COMMITTED, NO_EFFECT, OP_PROBE
    with store._connection(OP_PROBE) as conn:
        row = conn.execute(
            "SELECT 1 FROM g02_effect_receipt r JOIN g02_job j"
            " ON r.idempotency_key=j.idempotency_key WHERE j.job_id=?",
            (job_id,)).fetchone()
    return EFFECT_COMMITTED if row else NO_EFFECT


def probe_camera(store, job_id: str) -> str:
    """The durable capture request is the camera effect; its identity is the job's."""
    from services.g02.store import EFFECT_COMMITTED, NO_EFFECT, OP_PROBE
    with store._connection(OP_PROBE) as conn:
        row = conn.execute(
            "SELECT 1 FROM g02_camera_request WHERE job_id=?", (job_id,)).fetchone()
    return EFFECT_COMMITTED if row else NO_EFFECT


#: The registry the worker dispatches through. Absence is a first-class outcome.
HANDLERS = {
    FAMILY_MONITORING: monitoring_projection,
    FAMILY_IRRIGATION: irrigation_advisory,
    FAMILY_CAMERA: camera_capture,
}

#: family -> probe. Used by reconciliation; a missing entry means "uncertain".
EFFECT_PROBES = {
    FAMILY_MONITORING: probe_monitoring,
    FAMILY_IRRIGATION: probe_irrigation,
    FAMILY_CAMERA: probe_camera,
}


def handler_for(job_family: str):
    return HANDLERS.get(job_family)


def family_supported(job_family: str) -> bool:
    return bool(FAMILIES.get(job_family, {}).get("real_handler"))
