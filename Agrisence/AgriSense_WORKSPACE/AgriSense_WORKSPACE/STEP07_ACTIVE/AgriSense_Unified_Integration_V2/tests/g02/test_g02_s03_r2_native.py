"""GC-G02-S03-R2 / §5 — the corrected boundary, proven natively under live broker traffic.

Central's R1 acceptance did not ask for the five-minute soak again, and repeating it would
add nothing: the soak measured a campaign, not this correction. What the directive asks for
is a *targeted native operational control*: the real supervised gateway, a real broker over
mutual TLS, real authenticated telemetry arriving **while** the scheduler runs, and the
corrected monitoring-scope boundary deciding an occurrence in that live process.

The world here is the CP01 composition world, unchanged and un-substituted: the same
``start_gateway`` → contained child → ``iot.f04_supervised_gateway.run`` path, the same
trusted deployment configuration enabling the composition, the same owner-thread executor.
One extra occurrence is enqueued under a real **farm-scoped** operator enrolled in the same
allocation authority. The control decides three things at once, in one live campaign:

1. the allocation-wide scheduled occurrence still projects on the gateway's owner thread
   while frames are being delivered (the correction did not close the operational path);
2. the farm-scoped occurrence is refused by name, and leaves no projection effect;
3. deliveries keep being accepted after both decisions, and the gateway shuts down cleanly.

Honest scope: loopback broker, software identities, no physical device or actuator. A
publish acknowledgement is never treated as an effect; the durable stores are.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import pytest

from f04_broker_support import requires_broker
from f04_test_support import NODE, telemetry_frame
from iot.f04_gateway_supervision import start_gateway

from tests.g02 import test_g02_s03_gateway_composition as composition
from tests.g02.test_g02_s03_gateway_composition import (  # noqa: F401 - reused helpers
    _accepted, _config, _cycle_rows, _publish, _wait, BROKER_ENV, FARM, PLOT)

OPERATOR_PASSWORD = "r2-farm-operator-password-01"


@pytest.fixture()
def world(tmp_path, monkeypatch):
    """The CP01 composition world, obtained by running its own fixture generator."""
    generator = composition.operational_world.__wrapped__(tmp_path, monkeypatch)
    value = next(generator)
    try:
        yield value
    finally:
        try:
            next(generator)
        except StopIteration:
            pass


@requires_broker
def test_the_corrected_boundary_holds_while_the_broker_is_delivering(world):
    store = world["store"]
    owner = world["owner"]
    allocation = world["allocation"]

    # -- a real farm-scoped operator, enrolled by the real allocation owner ---------- #
    from services.g01.identity import G01Authority

    authority = G01Authority(os.path.join(allocation, "authority.sqlite3"))
    user_id = authority.enroll_user(owner["actor"], username="r2-farm-operator",
                                    password=OPERATOR_PASSWORD, farm=FARM, plot=PLOT,
                                    role="OPERATOR")
    operator = authority.resolve_session(authority.authenticate("r2-farm-operator",
                                                                OPERATOR_PASSWORD))
    created = store.enqueue(
        job_family="monitoring.projection", payload={}, idempotency_key="r2-native-farm",
        subject=user_id, authz_session=operator.session_id, mode="monitor",
        farm=FARM, plot=PLOT, now=datetime.now(timezone.utc))["job"]
    farm_job = store.job(created["job_id"])
    assert farm_job["farm"] == FARM

    log = open(world["tmp_path"] / "gateway-r2.log", "wb")
    process = start_gateway(assignment=world["assignment"], config=_config(world),
                            stdout=log, stderr=log)
    world["processes"].append(process)
    try:
        assert process.wait_for("BROKER_SUBSCRIPTIONS_READY", 25), process.observations
        first = telemetry_frame(sequence=1, event_id="r2-e1", channel="temperature",
                                unit="\u00b0C", environment=BROKER_ENV,
                                sent_at="2026-12-17T00:00:00.000Z")
        _publish(world["run"], first, f"agrisense/up/{NODE}")
        assert _wait(lambda: _accepted(world["f02_root"]) >= 1), "no accepted delivery"

        # -- (1) the allocation-wide occurrence still projects, live ----------------- #
        def scheduled_completed():
            return [job for job in store.jobs() if job["state"] == "completed"
                    and job.get("schedule_id") == "operational-monitoring"]

        assert _wait(scheduled_completed, 40), (
            "the allocation-wide occurrence did not project while the broker was live; "
            f"jobs={[(j['schedule_id'], j['state']) for j in store.jobs()]}")
        projected = scheduled_completed()[0]
        assert projected["effect_state"] == "EFFECT_COMMITTED"
        assert store.receipt_for(projected["idempotency_key"])["effect_kind"] == \
            "f02c_projection"

        # -- (2) the farm-scoped occurrence is refused, with no projection effect ---- #
        def farm_decided():
            return [job for job in store.jobs()
                    if job["idempotency_key"] == "r2-native-farm"
                    and job["state"] in ("blocked", "failed")]

        assert _wait(farm_decided, 40), (
            f"the farm-scoped occurrence was never decided: "
            f"{[(j['idempotency_key'], j['state']) for j in store.jobs()]}")
        refused = farm_decided()[0]
        recorded = json.dumps({key: str(value) for key, value in dict(refused).items()})
        assert "ALLOCATION_SCOPE_NOT_HELD" in recorded, recorded
        assert store.receipt_for("r2-native-farm") is None
        assert farm_job["job_id"] not in {job["job_id"] for job in scheduled_completed()}
        cycles = [row for row in _cycle_rows(world["f02_root"])
                  if row[0].startswith(f"g02:{farm_job['job_id']}:")]
        assert cycles == [], cycles

        # -- (3) delivery continues after both decisions, then a clean shutdown ------ #
        second = telemetry_frame(sequence=2, event_id="r2-e2", channel="temperature",
                                 unit="\u00b0C", environment=BROKER_ENV,
                                 sent_at="2026-12-17T00:00:01.000Z")
        _publish(world["run"], second, f"agrisense/up/{NODE}")
        assert _wait(lambda: _accepted(world["f02_root"]) >= 2), "post-decision delivery lost"
        assert process.process.poll() is None, "the gateway died during the control"

        process.request_stop()
        assert process.wait_death(40) == 0, process.observations
    finally:
        try:
            if not process.death_confirmed:
                process.kill_and_wait(5)
            process.close()
        except Exception:                                       # noqa: BLE001 - teardown
            pass
