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
FAMILY_SOIL = "soil.nutrition.assessment"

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
    FAMILY_SOIL: {
        "effect": "soil_assessment",
        "probe": "soil",
        "real_handler": True,
        "description": ("Rule 1 soil analysis + bounded nutrition assessment over one "
                        "bounded laboratory evidence document"),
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
    """The protected-effect boundary, as a callable — never optional when required.

    Handlers call it *immediately before* the durable effect, never once at the top:
    the whole point is that authority is re-derived at the boundary, not carried from
    the start of the cycle.

    GC-G02-S03-R1: a missing gate used to be a silent no-op, which is a bypass — an
    occurrence composed by the operational gateway could reach its durable effect with no
    boundary at all. When the composition declares a boundary is required, an absent gate
    now refuses the effect by name instead of permitting it.
    """
    gate = getattr(context, "effect_gate", None)
    if gate is not None:
        return gate
    if getattr(context, "guard_required", False):
        from services.g02 import authz as _authz

        def absent():
            raise _authz.EffectRefused(
                "EFFECT_GATE_ABSENT",
                "this worker is composed operationally, so every protected effect needs a "
                "re-derived authority boundary; none was composed")

        return absent
    return lambda: None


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
    if submitter is None and getattr(context, "guard_required", False):
        # GC-G02-S03-R1: in the operational composition the projection commits on the
        # gateway's owner thread under the effect boundary. A scheduled occurrence that
        # reached this point *without* that channel would commit the domain effect
        # unguarded, which is the bypass Central named. It is refused, not degraded.
        return HandlerOutcome(
            "blocked", "PROJECTION_GUARD_ABSENT",
            "this scheduler is composed operationally and a monitoring occurrence may not "
            "commit its domain effect without the guarded owner-thread submission",
            retryable=False)
    if submitter is not None:
        try:
            # GC-G02-S03-R2: the queued request carries the ORIGINATING claim, so the
            # owner thread can prove after dequeue that the window it opens belongs to the
            # claim that enqueued it.
            summary = submitter(cycle_id, claim=job)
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
#: Fields a Rule 4 occurrence may NOT carry. Readings are sensor authority, an
#: arbitrary profile path is policy authority, and the safety tunables are neither a
#: scheduled input nor a caller's to move. Naming them explicitly means a refusal can say
#: *what* was refused instead of silently ignoring it.
RULE4_CALLER_INPUTS = ("moisture", "water_level", "readings", "sensor_readings")
RULE4_PROFILE_INPUTS = ("profile_file", "profile_path", "profiles")
RULE4_TUNABLES = ("tank_unit", "low_tank_pct", "flow_tolerance_pct", "require_flow_feedback",
                  "max_age_s", "tank_max_age_s")
#: ``tank_unit`` is a *unit*, not a threshold: a caller may not declare it, but the unit of
#: the authoritative reservoir reading is a property of that reading, so it is derived from
#: it here rather than trusted from the payload.


def _rule4_refusals(payload: dict) -> list[tuple[str, str]]:
    refused = []
    for field in RULE4_CALLER_INPUTS:
        if payload.get(field) is not None:
            refused.append((field, "RULE4_CALLER_READING_REFUSED"))
    for field in RULE4_PROFILE_INPUTS:
        if payload.get(field) is not None:
            refused.append((field, "RULE4_PROFILE_PATH_REFUSED"))
    for field in RULE4_TUNABLES:
        if payload.get(field) is not None:
            refused.append((field, "RULE4_SAFETY_TUNABLE_REFUSED"))
    return refused


#: The provenance vocabulary the accepted vent controller recognises. A reading from the
#: F02-C projection is a *measurement at an identified station* — ``station_observation``
#: — not an "explicitly labeled simulation context". Labelling it ``synthetic_fixture``
#: would make an authoritative input indistinguishable from a test fixture, which is what
#: the directive forbids; labelling it ``station_observation`` is both truthful and
#: accepted by the controller's own boundary.
PROVENANCE_ALLOWED = ("synthetic_fixture", "user_declaration", "provider_estimate",
                      "station_observation")
DEFAULT_AUTHORITATIVE_PROVENANCE = "station_observation"


def _sensor_reading(item: dict, default_unit: str, *, method_default: str | None = None):
    """Build the accepted ``Reading`` from an authoritative sensor item."""
    from rules.common import Reading
    from services.g02.store import parse

    timestamp = item.get("observed_at")
    provenance = item.get("provenance") or {}
    declared = item.get("source") or provenance.get("source")
    if declared in PROVENANCE_ALLOWED:
        # the source travelled with the reading: never overwritten
        source = declared
    elif provenance or item.get("channel_id"):
        # attributable to a projected channel: a measurement at an identified station
        source = DEFAULT_AUTHORITATIVE_PROVENANCE
    else:
        # an unattributed measurement is a fixture. Calling it a station observation
        # would be the fabrication; the accepted controller's simulation lane is the
        # honest context for it.
        source = "synthetic_fixture"
    # The measurement method is the reading's own when it reports one. Only when it does
    # not, the schedule's declared method is used -- and the durable record says so
    # (``method_source``), so a declared method is never presented as a measured one.
    method = item.get("method") or method_default or "f02c_projection"
    return Reading(item["value"], item.get("unit") or default_unit,
                   timestamp=parse(timestamp) if isinstance(timestamp, str) else timestamp,
                   method=method, quality=item.get("quality") or "ok", source=source)


def _authoritative_reader(context, job, payload, measurement_types):
    """The one reader path for scheduled readings: the accepted scoped F02-C contract.

    A handler never reads a job payload for a measurement and never takes a caller's
    reader. Absent authority is a named refusal for this occurrence only.
    """
    from services.g02 import sensors

    node_id = payload.get("node_id")
    composed = getattr(context, "sensor_reader", None)
    if (not isinstance(node_id, str) or not node_id) and composed is None:
        # The operational reader needs the node identity to resolve authority; a composed
        # reader already names its own source, so it does not (and a control that omits the
        # node cannot silently reach the operational path).
        raise sensors.SensorUnavailable(
            "SENSOR_NODE_ABSENT",
            "a scheduled occurrence must name the sensor node whose authority it reads")
    def _checked(measurement_type):
        item = (reader_ref[0] or _default_reader)(measurement_type)
        # Freshness is enforced HERE, not only inside the operational reader: a seam that
        # returned a stale value would otherwise put a lapsed reading into a decision.
        freshness = item.get("freshness")
        if freshness is not None and freshness != "FRESH":
            raise sensors.SensorUnavailable(f"SENSOR_{freshness}",
                                            f"{measurement_type} is not fresh")
        return item

    reader_ref = [getattr(context, "sensor_reader", None)]
    _default_reader = None
    if reader_ref[0] is None:
        # GC-G02-S03-R1: the readings live in the *domain* sandbox, which in the operational
        # composition is a different directory from the scheduler allocation. Reading the
        # allocation root here would answer SENSOR_STORE_ABSENT in exactly the composition
        # that is supposed to resolve real channels.
        effect_root = getattr(context.store, "effect_root", context.root) or context.root

        def _default_reader(measurement_type):
            return sensors.reading_for(
                sensors.node_view(effect_root, context.environment,
                                  tenant_id=payload.get("tenant_id"),
                                  farm=job.get("farm"), plot=job.get("plot"),
                                  node_id=node_id),
                measurement_type)
    return {name: _checked(name) for name in measurement_types}


def irrigation_advisory(job, context) -> HandlerOutcome:
    """Rule 4, software-only, advisory — reading only what the deployment authorizes.

    Central's S02 finding: the handler accepted caller-supplied readings, an arbitrary
    profile file and the safety tunables in the payload. Each of those is *authority*, not
    input, so each is now refused by name. Readings come from the accepted scoped F02-C
    reader through the same seam the climate family uses; the policy is a named selector,
    never a path.
    """
    from services import rule4_simulation
    from services.g02 import sensors

    payload = job.get("payload") or {}
    refused = _rule4_refusals(payload)
    if refused:
        return HandlerOutcome(
            "blocked", refused[0][1],
            "refused scheduled inputs: " + ", ".join(f"{name} ({code})"
                                                     for name, code in refused),
            detail_json={"refused_inputs": [{"field": name, "code": code}
                                            for name, code in refused]},
            retryable=False)
    try:
        profiles = rule4_simulation.load_simulation_thresholds(
            payload.get("profile_selector"))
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
        readings = _authoritative_reader(context, job, payload, ("soil_moisture",))
        moisture = readings["soil_moisture"]
    except sensors.SensorUnavailable as exc:
        return HandlerOutcome("blocked", exc.code, exc.detail, retryable=False)
    except Exception as exc:                                  # noqa: BLE001
        return HandlerOutcome("failed", "SENSOR_READ_ERROR",
                              f"{type(exc).__name__}: {exc}")
    water_level = None
    try:
        water_level = _authoritative_reader(context, job, payload, ("water_level",))[
            "water_level"]
    except Exception:                                         # noqa: BLE001 - optional
        # optional evidence: absent is stated, never filled in
        water_level = None
    dose = payload.get("dose") or {}
    state = payload.get("state") or {}
    if not isinstance(dose, dict) or not isinstance(state, dict):
        return HandlerOutcome("blocked", "INPUTS_INVALID", "dose/state must be objects",
                              retryable=False)
    _effect_gate(context)()          # re-derived authority, immediately before the effect
    derived = {"tank_unit": water_level.get("unit")} if (
        water_level is not None and water_level.get("unit")) else {}
    try:
        result = rule4_simulation.simulation_irrigation_decision(
            payload["crop"], payload["stage"], payload["medium"],
            _sensor_reading(moisture, "pct", method_default=payload["method"]),
            (_sensor_reading(water_level, "pct", method_default=payload["method"])
             if water_level is not None else None),
            dose, state, method=payload["method"], now=context.now,
            environment=payload.get("environment", "greenhouse"),
            simulation_profiles=profiles, **derived)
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
        "inputs": {"soil_moisture": {**{key: moisture.get(key) for key in
                                        ("value", "unit", "observed_at", "quality",
                                         "channel_id", "freshness", "provenance")},
                                     "method": moisture.get("method"),
                                     "method_source": ("reading" if moisture.get("method")
                                                       else "declared_by_schedule")},
                   "water_level": ({key: water_level.get(key) for key in
                                    ("value", "unit", "observed_at", "quality",
                                     "channel_id", "freshness", "provenance")}
                                   if water_level is not None else None)},
    }
    return HandlerOutcome("effect", f"RULE4_{str(decision).upper()}",
                          "advisory only; no actuation", effect_kind="rule4_advisory",
                          detail_json=_jsonable(advice))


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
    report = camera.consumer_report()
    # GC-G02-S03-R2: the pending request is a durable PROTECTED mutation even though it is
    # not a successful capture. It is created inside the same validated window as any other
    # protected effect -- G01 writer exclusion held, claim seal/attempt/fence revalidated --
    # and the row commits on that window's transaction, so a revocation is ordered either
    # before it (and refuses it) or after it (and is ordered after the request).
    window = getattr(context, "effect_boundary", None)
    if window is None and getattr(context, "guard_required", False):
        return HandlerOutcome(
            "blocked", "EFFECT_GATE_ABSENT",
            "this worker is composed operationally, so a pending capture request needs the "
            "validated protected-effect boundary; none was composed",
            retryable=False)
    if window is None:
        record = camera.request_capture(
            store=context.store, job=job, scope=scope, consumer_state=consumer_state,
            claim=job, now=context.now)
    else:
        with window(job) as boundary:
            record = camera.request_capture(
                store=context.store, job=job, scope=scope, consumer_state=consumer_state,
                claim=boundary.claim, now=context.now,
                connection=boundary.connection())
            # the request becomes durable INSIDE the window, then the window releases
            boundary.commit()
    if consumer_state == camera.UNAVAILABLE:
        # Pending is not success: the request exists, the contract is versioned and pinned,
        # and nothing downstream (image, receipt, inference) exists or is claimed to.
        return HandlerOutcome(
            "blocked", "CAMERA_CONSUMER_UNAVAILABLE",
            "the G03 capture consumer is not installed; the request is durable and "
            f"pending under {camera.CONTRACT_VERSION}, no image or inference result was "
            "produced",
            detail_json={"request": record, "consumer": report}, retryable=False)
    return HandlerOutcome("effect", "CAMERA_REQUEST_ISSUED", record["request_id"],
                          effect_kind="camera_capture_request",
                          detail_json={"request": record, "consumer": report})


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


def probe_receipt_only(store, job_id: str) -> str:
    """An assessment's only durable effect outside the receipt is the receipt itself.

    So "no receipt" provably means "no assessment was recorded" — a property of the
    handler, not an assumption about the crash.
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

    # One reader path, always: the seam a control supplies and the operational F02-C
    # contract go through the same freshness and provenance checks.
    def reader(measurement_type):
        return _authoritative_reader(context, job, payload, (measurement_type,))[
            measurement_type]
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
    # Outside evidence is what the accepted controller requires before it will recommend a
    # *movement*. It is read from the same authoritative source when the deployment
    # projects it; when it is absent the controller's own refusal is recorded, and no
    # synthetic value is substituted.
    outside: dict = {}
    outside_absent: dict = {}
    for name, measurement in (("outside_t", "outside_temperature"),
                              ("outside_rh", "outside_humidity")):
        try:
            outside[name] = reader(measurement)
        except Exception as exc:                              # noqa: BLE001 - optional
            # Optional evidence: its absence (for any reason, including a channel the
            # deployment does not project) is recorded and never substituted.
            outside[name] = None
            outside_absent[name] = f"{type(exc).__name__}: {exc}"

    from services.vent_controller import VentContractError, evaluate_vent_decision
    from services.vent_simulation import _local_daypart_dt

    def _as_reading(item, unit):
        return _sensor_reading(item, unit)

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
            window=window, reference_now=moment,
            outside_t=(_sensor_reading(outside["outside_t"], "°C")
                       if outside.get("outside_t") is not None else None),
            outside_rh=(_sensor_reading(outside["outside_rh"], "%RH")
                        if outside.get("outside_rh") is not None else None))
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
        "outside_absent": outside_absent,
        "outside_readings": {name: ({key: value for key, value in item.items()
                                     if key in ("value", "unit", "observed_at", "quality",
                                                "freshness", "channel_id")}
                                    if item is not None else None)
                             for name, item in outside.items()},
        "decision": _jsonable(decision),
    }
    _effect_gate(context)()          # re-derived authority, immediately before the effect
    if decision.get("status") == "blocked":
        return HandlerOutcome("blocked", "CLIMATE_INPUTS_BLOCKED",
                              "; ".join(advice["reasons"]) or "the controller blocked",
                              detail_json=advice, retryable=False)
    return _vent_mode_outcome(mode, decision, advice)



# --------------------------------------------------------------------------- #
# soil / nutrition: the bounded headless evidence adapter
# --------------------------------------------------------------------------- #
def soil_nutrition_assessment(job, context) -> HandlerOutcome:
    """Run the accepted Rule 1 + nutrition assessment over ONE evidence document.

    The document is named by identity, never by path; it is validated for structure,
    scope, environment and freshness before any consumer sees it; and every refusal is a
    named durable code. Nothing is inferred, so an absent nutrient stays absent.
    """
    from services.g02 import soil_evidence

    payload = job.get("payload") or {}
    evidence_id = payload.get("evidence_id")
    crop, stage = payload.get("crop"), payload.get("stage")
    missing = [name for name, value in (("evidence_id", evidence_id), ("crop", crop),
                                       ("stage", stage))
               if not isinstance(value, str) or not value]
    if missing:
        return HandlerOutcome("blocked", "INPUTS_INCOMPLETE",
                              "missing " + ", ".join(sorted(missing)), retryable=False)
    environment = payload.get("environment", "greenhouse")
    try:
        document = soil_evidence.load(context.root, evidence_id)
        soil_evidence.validate(document, farm=job.get("farm"), plot=job.get("plot"),
                               environment=environment, now=context.now)
    except soil_evidence.EvidenceRefused as exc:
        return HandlerOutcome("blocked", exc.code, exc.detail,
                              detail_json=exc.as_detail(), retryable=False)
    _effect_gate(context)()          # re-derived authority, immediately before the effect
    try:
        result = soil_evidence.assess(
            document, crop=crop, stage=stage, environment=environment,
            assessment_context={"farm": job.get("farm"), "plot": job.get("plot"),
                                "now": context.now})
    except soil_evidence.EvidenceRefused as exc:
        return HandlerOutcome("blocked", exc.code, exc.detail,
                              detail_json=exc.as_detail(), retryable=False)
    except Exception as exc:                                  # noqa: BLE001
        return HandlerOutcome("failed", "SOIL_ASSESSMENT_ERROR",
                              f"{type(exc).__name__}: {exc}")
    status = (result.get("soil_monitoring") or {}).get("status")
    return HandlerOutcome("effect", "SOIL_ASSESSMENT_COMPLETED",
                          f"soil_status={status}; advisory only", 
                          effect_kind="soil_assessment", detail_json=_jsonable(result))


#: The registry the worker dispatches through. Absence is a first-class outcome.
HANDLERS = {
    FAMILY_MONITORING: monitoring_projection,
    FAMILY_IRRIGATION: irrigation_advisory,
    FAMILY_CAMERA: camera_capture,
    FAMILY_CLIMATE: climate_vent_advisory,
    FAMILY_SOIL: soil_nutrition_assessment,
}

#: family -> probe. Used by reconciliation; a missing entry means "uncertain".
EFFECT_PROBES = {
    FAMILY_MONITORING: probe_monitoring,
    FAMILY_CLIMATE: probe_climate,
    FAMILY_IRRIGATION: probe_irrigation,
    FAMILY_CAMERA: probe_camera,
    FAMILY_SOIL: probe_receipt_only,
}


def handler_for(job_family: str):
    return HANDLERS.get(job_family)


def family_supported(job_family: str) -> bool:
    return bool(FAMILIES.get(job_family, {}).get("real_handler"))
