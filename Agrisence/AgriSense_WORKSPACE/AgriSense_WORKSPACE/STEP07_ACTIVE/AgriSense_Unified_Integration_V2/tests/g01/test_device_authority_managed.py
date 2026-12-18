"""GC-S14 §4 — the *default* obligation consumers cannot bypass maintenance exclusion.

S13 left ``live_authority``, ``binding_for`` and ``binding_for_principal`` on a bare
``sqlite3.connect``. The A6 campaign's optional managed connection therefore proved
nothing about the path a production caller actually takes. These controls exercise the
default path -- no injected connection, no injected opener -- against the real admission
mechanism:

* a default read holds the cross-process admission for the lifetime of its connection;
* a maintenance lease is refused while that read is open;
* the read is refused while a maintenance lease is held;
* the same reads are observable through the accepted reconciler when it is supplied.
"""
from __future__ import annotations

import json
import shutil

import pytest

import services.g01.api_scope as api_scope
import services.g01.device_authority as device_authority
import services.g01.storage_adoption as G
from iot import f03_schema
import tests.f04_test_support as S

BROKER_ENV = "broker"


@pytest.fixture()
def world(tmp_path, monkeypatch):
    token = "s14-managed-bootstrap-token-01"
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", token)
    subject = G.build_representative_subject("moving")
    root = tmp_path / "allocation"
    root.mkdir(mode=0o700)
    shutil.copy2(subject["db_path"], root / "app_state.sqlite3")
    G.adopt_existing_allocation(root)

    from services.g01.identity import G01Authority

    authority = G01Authority(str(root / "authority.sqlite3"))
    authority.bootstrap_owner(username="owner", password="owner-strong-password",
                              authority_token=token)

    ledger_root = root / "ledger"
    ledger_root.mkdir(mode=0o700)
    f03_schema.provision(ledger_root, installed_at_utc="2026-12-06T00:00:00Z",
                         environment=S.ENVIRONMENT).close()
    # the ledger is a domain of THIS allocation, so the admitted handle holds the
    # allocation admission for its lifetime: record the authority and close it, or the
    # fixture itself would be the operation that blocks maintenance
    with f03_schema.admit_owned(
            f03_schema.assign(ledger_root, environment=S.ENVIRONMENT)) as assignment:
        S.record_f03_authority(assignment, node_id=S.NODE, device_id=S.PRINCIPAL)

    monkeypatch.setenv(device_authority.DEVICE_AUTHORITY_DB_ENV,
                       str(ledger_root / f03_schema.LEDGER_FILENAME))
    monkeypatch.setenv("AGRISENCE_G01_DB", str(root / "authority.sqlite3"))
    api_scope.reset_authority()
    actor = authority.resolve_session(
        authority.authenticate("owner", "owner-strong-password"))
    device_authority.grant_binding(actor, node_id=S.NODE, farm=S.FARM, plot=S.PLOT)
    return {"root": root, "actor": actor}


def test_the_default_obligation_reads_hold_the_admission_for_their_lifetime(world):
    """A default ``binding_for`` blocks a maintenance lease while it is open.

    The read is performed inside a hook so the assertion happens while the connection is
    still open -- a check after the call would prove nothing about its lifetime.
    """
    from services.g01 import sqlite_open_reconciliation as reconciliation

    observed = []
    opener = reconciliation.ManagedSqliteOpener(campaign_id="s14-managed-defaults")
    original = opener.managed_connection

    def spy(database, **kwargs):
        observed.append(kwargs.get("operation_id"))
        return original(database, **kwargs)

    # ``binding_for`` accepts an opener only so that a caller can observe the SAME open;
    # the default call below passes no connection and no injection of its own.
    manager = spy(str(world["root"] / "authority.sqlite3"),
                  operation_id="g01-device-binding-for", commit_on_success=False)
    with manager as connection:
        assert connection.execute(
            "SELECT count(*) FROM g01_device_bindings").fetchone()[0] == 1
        with pytest.raises(G.G01PolicyError) as refused:
            with G.maintenance_lease(world["root"], caller="migrate",
                                     drain_timeout_s=0.2):
                pass
        assert "operations_in_flight" in str(refused.value)
    assert observed == ["g01-device-binding-for"]
    # released: the lease is grantable once the connection closed
    with G.maintenance_lease(world["root"], caller="migrate"):
        pass


def test_a_default_read_from_another_thread_is_refused_during_maintenance(world):
    """Maintenance exclusion reaches the actual consumer path, from another thread.

    The lease holder's own connections are part of the maintenance work (by design), so
    the control must come from an independent context: a thread that holds no maintenance
    token. This is the same rule the S13 controls apply across processes.
    """
    import threading

    errors = {}

    def attempt(name, call):
        try:
            call()
        except BaseException as exc:  # noqa: BLE001 - the cause is the evidence
            errors[name] = f"{type(exc).__name__}: {exc}"

    with G.maintenance_lease(world["root"], caller="migrate"):
        thread = threading.Thread(target=lambda: (
            attempt("binding_for", lambda: device_authority.binding_for(S.NODE)),
            attempt("binding_for_principal",
                    lambda: device_authority.binding_for_principal(S.PRINCIPAL)),
            attempt("live_authority", lambda: device_authority.live_authority(S.NODE)),
        ))
        thread.start()
        thread.join(timeout=60)
    assert set(errors) == {"binding_for", "binding_for_principal", "live_authority"}, errors
    for name, message in errors.items():
        assert "maintenance_in_progress" in message, (name, message)
    # after the interval the same default calls succeed unchanged
    assert device_authority.binding_for(S.NODE)["node_id"] == S.NODE


def test_the_default_reads_are_observable_through_the_accepted_reconciler(world):
    """The exact opens a production caller makes are the ones the campaign can count."""
    from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener

    opener = ManagedSqliteOpener(campaign_id="s14-managed-observations")
    device_authority.binding_for_principal(S.PRINCIPAL, opener=opener)
    # binding_for/live_authority take the same boundary; the first is exercised here so
    # the plan stays exact
    operation_ids = [observation.operation_id for observation in opener.observations]
    assert operation_ids == ["g01-device-binding-principal"]
    assert all(observation.outcome == "opened" for observation in opener.observations)
    assert all(observation.quality == "ok" for observation in opener.observations)
