"""Test-only provisioning for an operational gateway that must satisfy G01 (GC-S15 §3).

The supervised gateway is the operational ingress: as of GC-S15 it refuses device
telemetry until G01 has authorized the identity the broker established. A control that
drives that gateway therefore has to provision a *real* G01 ownership grant over the
node it publishes for -- there is no test seam that turns the gate off, which is the
point of the change.

Everything here uses accepted entry points only: ``G01Authority.bootstrap_owner`` for
human authority, ``f03_schema.admit_owned`` + ``record_f03_authority`` for the live
device authority, and ``device_authority.grant_binding`` for ownership. No SQL is written
directly and no decision is reproduced.
"""
from __future__ import annotations

import os

BROKER_ENV = "broker"


def provision_owner(tmp_path, *, name="g01-operational"):
    """A real G01 identity store with one Owner -- the authority that can grant."""
    from services.g01.identity import G01Authority

    token = "s15-operational-bootstrap-token-0001"
    # The bootstrap token is needed only while the owner is created. Leaving it in the process
    # environment is the exact defect the G01 harness control refuses ("nothing is left
    # behind"), and it silently broke that control in a wider collection (S02-R1 CP05).
    previous = os.environ.get("AGRISENCE_G01_BOOTSTRAP_TOKEN")
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = token
    root = tmp_path / name
    root.mkdir(mode=0o700, exist_ok=True)
    authority = G01Authority(str(root / "authority.sqlite3"))
    try:
        authority.bootstrap_owner(username="owner", password="owner-strong-password",
                                  authority_token=token)
    finally:
        if previous is None:
            os.environ.pop("AGRISENCE_G01_BOOTSTRAP_TOKEN", None)
        else:
            os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = previous
    actor = authority.resolve_session(
        authority.authenticate("owner", "owner-strong-password"))
    return {"root": root, "authority": authority, "actor": actor, "token": token}


def point_authority_resolution(monkeypatch, *, authority_db: str, ledger_db: str):
    """Tell the G01 readers where the authority and the F03 ledger actually are.

    These are the accepted knobs (``AGRISENCE_G01_DB`` and the device-authority ledger
    environment variable) -- the same ones the accepted G01 controls use. The supervised
    child inherits them, which is how the gate inside that process resolves the stores.
    """
    import services.g01.api_scope as api_scope
    import services.g01.device_authority as device_authority

    monkeypatch.setenv("AGRISENCE_G01_DB", str(authority_db))
    monkeypatch.setenv(device_authority.DEVICE_AUTHORITY_DB_ENV, str(ledger_db))
    api_scope.reset_authority()


def grant_node(actor, *, node_id: str, farm: str, plot: str | None = None):
    """Bind an existing device identity to a farm/plot scope (real authorization)."""
    import services.g01.device_authority as device_authority

    return device_authority.grant_binding(actor, node_id=node_id, farm=farm, plot=plot)


def record_live_authority(conn, *, node_id: str, device_id: str, credential_id: str,
                          binding_revision: int = 1, authority_revision: int = 1,
                          boot_id: str = "b1", session_id: str = "s1"):
    """Record the live F03 authority the gate compares the transport principal against.

    ``device_id`` is the DEVICE principal G01 holds: ``admit_authenticated_principal``
    requires it to equal the transport's principal reference, which is why the F02
    principal name and this value must agree.
    """
    from f04_test_support import record_f03_authority

    return record_f03_authority(conn, node_id=node_id, device_id=device_id,
                                boot_id=boot_id, session_id=session_id,
                                credential_id=credential_id,
                                binding_revision=binding_revision,
                                authority_revision=authority_revision)
