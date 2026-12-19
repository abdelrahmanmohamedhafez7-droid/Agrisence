"""GC-G02-S03-R1 / §5 — the two delegated open kinds, reconciled where they are observed.

S03 classified ``g02-scheduler-vent-read`` (F02) and ``g02-authority-binding-read`` (G01) as
*delegated*: they open another lane's store, so they are outside the G02 population. Central's
R1 condition is that classification alone is not evidence — the opens must be **observed and
reconciled by the population that owns the store they open**.

This module is that additive joint population. It drives the product's own read paths — the
sensor read the climate/soil handlers use and the binding read the authorize path uses — on
one declared owner-population ledger, and reconciles what was declared with what the accepted
instrumentation observed. Nothing here opens a connection itself: every open is the open the
product performs, through the seam production leaves ``None``.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest

from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener, qualify_campaign
from services.g02 import authz, sensors
from services.g02.store import OP_BINDING_READ, OP_VENT_READ, SchedulerStore
from tests.g02 import _support

ENVIRONMENT = "broker"
TENANT, FARM, PLOT, NODE = "t", "farm", "plot", "n"


def _now():
    return datetime.now(timezone.utc)


@pytest.fixture()
def allocation(tmp_path):
    root = tmp_path / "allocation"
    root.mkdir(mode=0o700)
    os.chmod(str(root), 0o700)
    store = SchedulerStore(str(root), environment=ENVIRONMENT)
    store.install(now=_now())
    store.auth = _support.provision_authority(str(root))
    store.grant = store.auth["grant"]
    return {"root": str(root), "store": store}


def _binding():
    from iot.f02_registry import Binding, ChannelBinding, ResourceBinding

    return Binding(
        channels=(ChannelBinding("temp", FARM, PLOT, hardware_inventory_ref="HW-611",
                                 measurement_type="air_temperature", native_unit="\u00b0C",
                                 canonical_unit="\u00b0C", method="driver_compensated",
                                 profile_id="bme280-air_temperature-c", profile_version="1",
                                 verification_status="synthetic", telemetry=True),),
        resources=(ResourceBinding("pump", FARM, PLOT, operation_evidence=True),),
        heartbeat=True)


def _provision_f02(root: str) -> None:
    """The accepted F02 sandbox provisioning path — no fixture database is written by hand."""
    from iot.f02_database import create_new
    from iot.f02_managed_database import ManagedSimulation

    os.makedirs(root, mode=0o700, exist_ok=True)
    os.chmod(root, 0o700)
    # the accepted provisioning contract: the sandbox declares its startup lock before any
    # database filename exists, so a partial provision cannot be opened as an F02 store
    fd = os.open(os.path.join(root, ".f02-b1-startup.lock"),
                 os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    create_new(root, environment=ENVIRONMENT)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        lease.install_registry_extension()
        lease.install_b23_boundary()
        lease.install_f02c_extension()
        # the accepted registry path: a real tenant, plot, node and active binding
        from iot.f02_registry import Registry, SyntheticAdministrator

        registry = Registry(lease, administrator=SyntheticAdministrator())
        registry.create_tenant(TENANT)
        registry.register_plot(TENANT, FARM, PLOT)
        registry.enroll_node(TENANT, NODE, "main")
        registry.register_credential(NODE, "principal")
        registry.transition_credential(NODE, 1, "active")
        registry.activate_binding(NODE, _binding())
        registry.transition_node(NODE, "active")
    # one accepted F02-C projection, so the read has a published projection to read
    import iot.f02c_worker as worker
    from iot.f02c_contracts import SYNTHETIC_TEST_POLICY

    summary = worker.evaluate_once(root=root, environment=ENVIRONMENT,
                                   policy=SYNTHETIC_TEST_POLICY, cycle_id="g02-s03-r1-joint")
    assert summary["outcome"] == "completed", summary


def test_the_two_delegated_opens_reconcile_against_the_owner_population(allocation):
    root = allocation["root"]
    _provision_f02(os.path.join(root, "f02"))

    ledger = ManagedSqliteOpener(campaign_id="g02-s03-r1-joint-population")
    expected = ledger.declare_expected(operation_ids={OP_VENT_READ, OP_BINDING_READ},
                                       root_count=2, child_count=0)
    authority = authz.OperationalAuthority.from_allocation(root, opener=ledger)
    assert authority.authority is not None

    # (1) the F02-owned read: the product's own sensor view, on its declared operation id
    f02_root = os.path.join(root, "f02")
    try:
        view = sensors.node_view(f02_root, ENVIRONMENT, tenant_id=TENANT, farm=FARM,
                                 plot=PLOT, node_id=NODE, opener=ledger)
        vent = {"read": True, "presently_authorized": view.get("presently_authorized"),
                "node_id": view.get("node_id")}
    except sensors.SensorUnavailable as exc:
        vent = {"read": False, "code": exc.code}

    # (2) the G01-owned read: the authorize path's binding read, through the default reader
    job = {"job_family": "camera.capture.request", "mode": "advisory",
           "subject": allocation["store"].grant["subject"],
           "authz_session": allocation["store"].grant["authz_session"],
           "farm": allocation["store"].grant.get("farm", "farm-a"),
           "plot": allocation["store"].grant.get("plot", "plot-1"),
           "payload": {"node_id": NODE}}
    decision = authority.authorize(job)

    verdict = qualify_campaign(ledger, expected=expected)
    facts = dict(verdict.facts)
    assert verdict.ok, verdict.errors
    assert facts["roots"] == 2 and facts["children"] == 0, facts
    assert facts["expected_operations"] == facts["observed_operations"] == 2, facts
    observed = {observation.operation_id: observation for observation in ledger.observations}
    assert set(observed) == {OP_VENT_READ, OP_BINDING_READ}, observed
    assert all(o.outcome == "opened" and o.quality == "ok"
               for o in observed.values())
    # the two opens are on two different stores: the population is not one store twice
    assert (observed[OP_VENT_READ].database_token
            != observed[OP_BINDING_READ].database_token)
    # and the reads reached their owners' answers, not a placeholder
    assert vent["read"] is True, vent
    assert vent["node_id"] == NODE
    # no authenticated ingress session is live in this fixture, and the owner says so rather
    # than presenting a channel: the read is an answer about the store, not a placeholder
    assert vent["presently_authorized"] is False
    assert decision.allowed is False and decision.code == "DEVICE_NOT_BOUND", decision.code
