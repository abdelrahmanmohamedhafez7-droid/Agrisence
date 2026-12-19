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
        "effect": "vent_advisory",
        "probe": "climate",
        "real_handler": True,
        "description": "Rule 3 / vent-controller advisory per window (never actuates)",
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


def _jsonable(value):
    """Durable detail must be JSON: convert instants explicitly rather than dropping."""
    import json
    return json.loads(json.dumps(value, default=str))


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
    # CP04: when the supervised gateway owns the F02 sandbox, the projection is executed on
    # that owner thread through the typed submission (no second owner, no generic callable).
    # Otherwise this process takes the lease the accepted way and runs the same operation.
    submitter = getattr(context, "projection_submitter", None)
    if submitter is not None:
        try:
            summary = submitter(cycle_id)
        except Exception as exc:                              # noqa: BLE001
            return HandlerOutcome("deferred", "OWNER_UNAVAILABLE",
                                  f"{type(exc).__name__}: {exc}")
    else:
        summary = f02c_worker.evaluate_once(root=root, environment=environment,
                                            policy=policy, cycle_id=cycle_id)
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
        claim=job, now=context.now)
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
    # The probe must read where the effect actually lands: the configured effect root,
    # which is the allocation root itself in a single-directory deployment.
    effect_root = getattr(store, "effect_root", None) or store.root
    db_path = os.path.join(str(effect_root), "f02.sqlite3")
    try:
        from iot.f02_database import DB_NAME
        db_path = os.path.join(str(effect_root), DB_NAME)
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


def probe_climate(store, job_id: str) -> str:
    """The vent advisory is a pure function of authoritative inputs.

    Its only durable effect is the receipt, so "no receipt" provably means "no
    advisory was recorded" — a property of this handler, not an assumption about the
    crash.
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


# --------------------------------------------------------------------------- #
# climate: the accepted vent controller, one window at a time
# --------------------------------------------------------------------------- #
def _vent_mode_outcome(mode: str, decision: dict, advice: dict) -> HandlerOutcome:
    """Modes change what the scheduler *does*, never what it is allowed to do."""
    if mode == "automate":
        # Automation would be a physical movement, and physical enablement is off in
        # this milestone. Refusing here is the honest answer: the advisory is still
        # computed and recorded, but no movement is authorized or attempted.
        return HandlerOutcome("blocked", "PHYSICAL_ENABLEMENT_DISABLED",
                              "mode=automate requests movement; physical enablement is "
                              "FALSE in this milestone, so no movement is authorized",
                              detail_json=advice, retryable=False)
    if mode == "monitor":
        return HandlerOutcome("effect", "CLIMATE_OBSERVED",
                              f"status={decision.get('status')}",
                              effect_kind="climate_observation", detail_json=advice)
    return HandlerOutcome("effect", "VENT_" + str(decision.get("status") or "UNKNOWN").upper(),
                          "advisory only; no actuation", effect_kind="vent_advisory",
                          detail_json=advice)


def climate_vent_advisory(job, context) -> HandlerOutcome:
    """One Rule 3 / vent-controller decision for one window, from real inputs.

    Reuse, not a second controller: the accepted ``evaluate_vent_decision`` is called
    with the accepted ``VentSimulation`` projection as ``reported_state`` and with
    readings from the accepted F02-C projection. Windows are independent lanes: a
    schedule targets one window, so Window A and Window B are separate occurrences with
    separate decisions and separate outcomes. A window whose readings are missing or
    stale is refused *for that window only*.
    """
    from services.g02 import sensors

    payload = job.get("payload") or {}
    mode = job.get("mode") or "advisory"
    window = payload.get("window") or job.get("resource") or None
    if isinstance(window, str) and window.startswith("window:"):
        window = window.split(":", 1)[1]
    crop, stage = payload.get("crop"), payload.get("stage")
    missing = [name for name, value in (("crop", crop), ("stage", stage))
               if not isinstance(value, str) or not value]
    if missing:
        return HandlerOutcome("blocked", "INPUTS_INCOMPLETE",
                              "missing " + ", ".join(missing), retryable=False)
    environment = payload.get("environment", "greenhouse")
    node_id = payload.get("node_id")
    if not isinstance(node_id, str) or not node_id:
        return HandlerOutcome("blocked", "INPUTS_INCOMPLETE",
                              "a scheduled climate occurrence names no sensor node",
                              retryable=False)

    reader = getattr(context, "sensor_reader", None) or (
        lambda measurement_type: sensors.reading_for(
            sensors.node_view(context.root, context.environment,
                             tenant_id=payload.get("tenant_id"),
                             farm=job.get("farm"), plot=job.get("plot"),
                             node_id=node_id),
            measurement_type))
    readings = {}
    try:
        readings["air_t"] = reader("temperature")
        readings["air_rh"] = reader("humidity")
    except sensors.SensorUnavailable as exc:
        # Unavailable for this window; the other window and the other families run.
        return HandlerOutcome("blocked", exc.code, exc.detail, retryable=False)
    except Exception as exc:                                  # noqa: BLE001
        return HandlerOutcome("failed", "SENSOR_READ_ERROR",
                              f"{type(exc).__name__}: {exc}")

    from rules.common import Reading
    from services.vent_controller import VentContractError, evaluate_vent_decision
    from services.vent_simulation import _local_daypart_dt

    def _as_reading(item, unit):
        from services.g02.store import parse
        timestamp = item.get("observed_at")
        return Reading(item["value"], item.get("unit") or unit,
                       timestamp=parse(timestamp) if isinstance(timestamp, str) else timestamp,
                       method="f02c_projection", quality=item.get("quality") or "ok",
                       source="synthetic_fixture")

    projection = getattr(context, "vent_projection", None)
    try:
        reported = projection(window) if projection is not None else None
    except Exception as exc:                                  # noqa: BLE001
        return HandlerOutcome("failed", "VENT_PROJECTION_ERROR",
                              f"{type(exc).__name__}: {exc}")
    moment = context.now
    try:
        decision = evaluate_vent_decision(
            crop=crop, stage=stage, local_dt=_local_daypart_dt(moment, job.get("farm")),
            environment=environment,
            air_t=_as_reading(readings["air_t"], "°C"),
            air_rh=_as_reading(readings["air_rh"], "%RH"),
            reported_state=reported, farm=job.get("farm"), plot=job.get("plot"),
            window=window, reference_now=moment)
    except VentContractError as exc:
        return HandlerOutcome("blocked", "VENT_CONTRACT_REFUSED", str(exc), retryable=False)
    except Exception as exc:                                  # noqa: BLE001
        return HandlerOutcome("failed", "VENT_CONTROLLER_ERROR",
                              f"{type(exc).__name__}: {exc}")

    advice = {
        "window": window, "mode": mode, "status": decision.get("status"),
        "recommendation": decision.get("proposed_movement"),
        "reasons": list(decision.get("reasons") or []),
        "missing": list(decision.get("missing") or []),
        "safety_blocked": decision.get("safety_blocked"),
        "policy": decision.get("policy"),
        "rule3_status": decision.get("rule3_status"),
        "rule3_targets": decision.get("rule3_targets"),
        "resource_key": decision.get("resource_key"),
        "readings": {name: {key: value for key, value in item.items()
                            if key in ("value", "unit", "observed_at", "quality",
                                       "freshness", "channel_id")}
                     for name, item in readings.items()},
        "decision": _jsonable(decision),
    }
    _effect_gate(context)()          # re-derived authority, immediately before the effect
    if decision.get("status") == "blocked":
        return HandlerOutcome("blocked", "CLIMATE_INPUTS_BLOCKED",
                              "; ".join(advice["reasons"]) or "the controller blocked",
                              detail_json=advice, retryable=False)
    return _vent_mode_outcome(mode, decision, advice)


#: The registry the worker dispatches through. Absence is a first-class outcome.
HANDLERS = {
    FAMILY_MONITORING: monitoring_projection,
    FAMILY_IRRIGATION: irrigation_advisory,
    FAMILY_CAMERA: camera_capture,
    FAMILY_CLIMATE: climate_vent_advisory,
}

#: family -> probe. Used by reconciliation; a missing entry means "uncertain".
EFFECT_PROBES = {
    FAMILY_MONITORING: probe_monitoring,
    FAMILY_CLIMATE: probe_climate,
    FAMILY_IRRIGATION: probe_irrigation,
    FAMILY_CAMERA: probe_camera,
}


def handler_for(job_family: str):
    return HANDLERS.get(job_family)


def family_supported(job_family: str) -> bool:
    return bool(FAMILIES.get(job_family, {}).get("real_handler"))
