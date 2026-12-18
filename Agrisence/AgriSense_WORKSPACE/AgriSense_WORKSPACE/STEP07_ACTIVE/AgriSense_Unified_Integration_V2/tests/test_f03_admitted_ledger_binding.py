"""GC-S17-R2 — the F03 authority resolution is bound to the admitted lease.

The gap Central named: ``f04_supervised_gateway.run`` receives an admitted F03 holder, while
``device_authority.live_authority`` resolves its database through
``AGRISENCE_DEVICE_AUTHORITY_DB``. Two independently valid ledgers therefore existed — the
one the operational lease protects, and whichever one the environment named — and a gate
that authorized against the wrong file would be authorizing against an authority nobody
holds. The boundary's revalidation would then agree with the gate, because both would read
the same wrong file.

``bind_admitted_ledger`` derives the path from the admitted assignment, proves it against the
file the admitted connection actually has open, requires it to be what the environment says,
refuses otherwise, and pins it. Every control below uses two real, independently valid F03
ledgers; none of them invents a path or a probe.
"""
from __future__ import annotations

import os

import pytest

import f04_lifecycle_support as L
import g01_operational_support as OP
import services.g01.device_authority as device_authority
from f04_test_support import NODE
from iot import f03_schema

PRINCIPAL = "dev-1"
CREDENTIAL_ID = "cred-1"
LEDGER = f03_schema.LEDGER_FILENAME


def _valid_ledger(tmp_path, name, monkeypatch):
    """An admitted lease over a ledger that is independently valid."""
    holder = L.admitted_ledger(tmp_path, name=name)
    OP.record_live_authority(holder, node_id=NODE, device_id=PRINCIPAL,
                             credential_id=CREDENTIAL_ID)
    return holder


@pytest.fixture()
def two_ledgers(tmp_path, monkeypatch):
    """Two independently valid F03 ledgers, both admitted, both with authority."""
    first = _valid_ledger(tmp_path, "ledger-first", monkeypatch)
    second = _valid_ledger(tmp_path, "ledger-second", monkeypatch)
    paths = {
        "first": os.path.realpath(os.path.join(str(first.assignment.root), LEDGER)),
        "second": os.path.realpath(os.path.join(str(second.assignment.root), LEDGER)),
    }
    assert paths["first"] != paths["second"]
    assert os.path.isfile(paths["first"]) and os.path.isfile(paths["second"])
    yield {"first": first, "second": second, "paths": paths}
    for handle in (first, second):
        if not handle._closed:
            handle.close()


def test_the_bound_path_is_the_ledger_the_lease_protects(two_ledgers, monkeypatch):
    monkeypatch.setenv(device_authority.DEVICE_AUTHORITY_DB_ENV, two_ledgers["paths"]["first"])
    bound = device_authority.bind_admitted_ledger(two_ledgers["first"])
    assert bound == two_ledgers["paths"]["first"]
    # and the resolution is pinned, so every later reader in this process agrees
    assert os.environ[device_authority.DEVICE_AUTHORITY_DB_ENV] == two_ledgers["paths"]["first"]
    live = device_authority.live_authority(NODE, db_path=bound)
    assert live["node_id"] == NODE


def test_a_configured_ledger_that_is_not_the_admitted_one_is_refused(two_ledgers,
                                                                   monkeypatch):
    """The negative control: both files are valid, the configured one is the wrong one."""
    monkeypatch.setenv(device_authority.DEVICE_AUTHORITY_DB_ENV,
                       two_ledgers["paths"]["second"])
    with pytest.raises(device_authority.DeviceAuthorityRefused) as refused:
        device_authority.bind_admitted_ledger(two_ledgers["first"])
    assert "not the ledger the operational lease protects" in str(refused.value)
    # nothing was silently repinned: the refusal did not rewrite the environment
    assert os.environ[device_authority.DEVICE_AUTHORITY_DB_ENV] == \
        two_ledgers["paths"]["second"]


def test_an_unconfigured_ledger_is_bound_to_the_lease_not_defaulted(two_ledgers, monkeypatch):
    """Unset is not a bypass and not a default path: the derivation IS the resolution."""
    monkeypatch.delenv(device_authority.DEVICE_AUTHORITY_DB_ENV, raising=False)
    bound = device_authority.bind_admitted_ledger(two_ledgers["first"])
    assert bound == two_ledgers["paths"]["first"]
    assert device_authority._db_path() == bound
    live = device_authority.live_authority(NODE)
    assert live["node_id"] == NODE


def test_a_bare_assignment_is_not_an_admitted_holder(two_ledgers, monkeypatch):
    monkeypatch.setenv(device_authority.DEVICE_AUTHORITY_DB_ENV, two_ledgers["paths"]["first"])
    with pytest.raises(device_authority.DeviceAuthorityRefused) as refused:
        device_authority.bind_admitted_ledger(two_ledgers["first"].assignment)
    assert "ADMITTED F03 holder" in str(refused.value)


def test_a_closed_holder_is_refused(two_ledgers, monkeypatch):
    monkeypatch.setenv(device_authority.DEVICE_AUTHORITY_DB_ENV, two_ledgers["paths"]["first"])
    closed = _valid_ledger(two_ledgers["first"].assignment.root.parent, "ledger-closed",
                           monkeypatch)
    closed_path = os.path.realpath(os.path.join(str(closed.assignment.root), LEDGER))
    monkeypatch.setenv(device_authority.DEVICE_AUTHORITY_DB_ENV, closed_path)
    closed.close()
    with pytest.raises(device_authority.DeviceAuthorityRefused) as refused:
        device_authority.bind_admitted_ledger(closed)
    assert "closed" in str(refused.value)


def test_the_derivation_is_proven_against_the_open_connection(two_ledgers, monkeypatch):
    """A handle whose assignment names a ledger its connection is not open on is refused."""
    holder = two_ledgers["first"]
    monkeypatch.setenv(device_authority.DEVICE_AUTHORITY_DB_ENV, two_ledgers["paths"]["second"])
    original = holder.assignment
    holder.assignment = two_ledgers["second"].assignment      # only the claim moves
    try:
        with pytest.raises(device_authority.DeviceAuthorityRefused) as refused:
            device_authority.bind_admitted_ledger(holder)
        assert "not open on the ledger its assignment names" in str(refused.value)
    finally:
        holder.assignment = original


def test_a_non_broker_assignment_is_refused(two_ledgers, monkeypatch):
    monkeypatch.setenv(device_authority.DEVICE_AUTHORITY_DB_ENV, two_ledgers["paths"]["first"])
    with pytest.raises(device_authority.DeviceAuthorityRefused) as refused:
        device_authority.bind_admitted_ledger(two_ledgers["first"], environment="sim")
    assert "not 'sim'" in str(refused.value)
