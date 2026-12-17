"""Disposable synthetic fixture built ONLY through accepted source primitives.

Every fixture here is created in a fresh, private, owned ``/tmp`` sandbox with a
pre-created startup lock file, exactly as the accepted F02/B1 provisioning path
requires (``iot.f02_b1_preflight._private_sandbox`` /
``sandbox_startup_lock``). No repository path, no default database path and no
environment-selected database path is ever used.

The fixture contains ONLY synthetic identifiers. Nothing in this module is a
production identity store, a credential, or a production policy.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from iot.f02_database import ProvisioningError, create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import (
    Binding,
    ChannelBinding,
    Registry,
    ResourceBinding,
    SyntheticAdministrator,
)
from iot.f02_sessions import Sessions, SyntheticPrincipal

#: Environment label for the disposable simulation sandbox. The accepted
#: ``iot.f01_contracts.Deployment`` identifier rule is enforced by the source.
ENVIRONMENT = 'sim'

#: Synthetic identifiers. Deliberately prefixed and never derived from any real
#: user, farm, cable, device or owner record.
TENANT_ID = 'p5-tenant'
FARM = 'p5-farm'
PLOT = 'p5-plot'
NODE_ID = 'p5-node'
OTHER_NODE_ID = 'p5-node-other'
PRINCIPAL_REF = 'p5-principal'
UNKNOWN_PRINCIPAL_REF = 'p5-principal-unknown'

BOOT_ID = 'p5-boot-1'
SESSION_ID = 'p5-session-1'


def synthetic_binding() -> Binding:
    """The accepted F02 binding shape for the synthetic fixture device.

    One synthetic temperature channel on the fixture plot plus explicit pump,
    window A and window B resources, heartbeat enabled, camera capture disabled.
    """
    return Binding(
        channels=(
            ChannelBinding(
                channel_id='p5-chan-temp-1',
                farm=FARM,
                plot=PLOT,
                hardware_inventory_ref='synthetic-hw-p5-1',
                measurement_type='temperature',
                native_unit='°C',
                canonical_unit='celsius',
                method='synthetic',
                profile_id='p5-profile',
                profile_version='1',
                verification_status='synthetic',
                telemetry=True,
            ),
        ),
        resources=(
            ResourceBinding('pump', FARM, PLOT, operation_evidence=True),
            ResourceBinding('window', FARM, PLOT, 'a'),
            ResourceBinding('window', FARM, PLOT, 'b'),
        ),
        heartbeat=True,
    )


def make_private_sandbox() -> Path:
    """Create a private owned sandbox under /tmp with a pre-created lock file.

    Mirrors the accepted test helper ``root_at`` used by the governing F02
    suites: ``tempfile.mkdtemp`` creates a 0700 directory owned by this euid,
    and the ``.f02-b1-startup.lock`` file must be pre-created 0600 because the
    accepted flock mechanism refuses to create it.
    """
    root = Path(tempfile.mkdtemp(prefix='p5-cp01-'))
    os.chmod(root, 0o700)
    lock = root / '.f02-b1-startup.lock'
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    return root


def dispose_sandbox(root: Path) -> None:
    """Remove a disposable sandbox. Test-only cleanup of a /tmp fixture."""
    shutil.rmtree(root, ignore_errors=True)


def logical_state_digest(conn) -> dict:
    """Content-exact digest of the whole logical database state.

    Enumerates every user table (``sqlite_%`` internals excluded), recording the
    stored DDL and the sorted multiset of full rows per table. Any insert,
    update or delete in any table changes the digest, so a denied operation can
    be proven to have mutated nothing without inspecting individual tables.
    """
    tables = [
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    ]
    per_table = {}
    for table in tables:
        schema_row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        rows = conn.execute(f'SELECT * FROM "{table}"').fetchall()
        normalized = sorted(
            json.dumps(list(row), default=str, ensure_ascii=True, separators=(',', ':'))
            for row in rows
        )
        payload = {'schema': schema_row[0] if schema_row else None, 'rows': normalized}
        per_table[table] = {
            'row_count': len(normalized),
            'sha256': hashlib.sha256(
                json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
            ).hexdigest(),
        }
    combined = hashlib.sha256(
        json.dumps(per_table, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()
    return {'digest': combined, 'tables': per_table}


def provision_empty_f02(root: Path) -> None:
    """Create a fresh F02 simulation database in ``root`` (accepted B1 path)."""
    create_new(root, environment=ENVIRONMENT)


def enroll_synthetic_device(lease) -> Registry:
    """Enroll the fully-active synthetic device inside an open managed lease.

    Order follows the accepted F02 registry transitions: deployment (created by
    ``create_new``) -> tenant -> plot -> node -> credential -> credential active
    -> binding active -> node active. Every mutation is performed by the
    accepted transactional ``Registry``.
    """
    lease.install_registry_extension()
    lease.install_b23_boundary()
    registry = Registry(lease, administrator=SyntheticAdministrator())
    registry.create_tenant(TENANT_ID)
    registry.register_plot(TENANT_ID, FARM, PLOT)
    registry.enroll_node(TENANT_ID, NODE_ID, 'main')
    registry.register_credential(NODE_ID, PRINCIPAL_REF)
    registry.transition_credential(NODE_ID, 1, 'active')
    registry.activate_binding(NODE_ID, synthetic_binding())
    registry.transition_node(NODE_ID, 'active')
    return registry


def build_sandbox() -> dict:
    """Provision a completed fixture sandbox and return its paths.

    Leaves the database published (quiescent) so a later ``ManagedSimulation``
    can reopen it exactly as the governing tests do.
    """
    root = make_private_sandbox()
    provision_empty_f02(root)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        enroll_synthetic_device(lease)
    return {'root': root, 'environment': ENVIRONMENT}


def synthetic_principal(principal_ref: str = PRINCIPAL_REF,
                        credential_version: int = 1,
                        environment: str = ENVIRONMENT) -> SyntheticPrincipal:
    """Build the accepted F02 synthetic principal (a harness reference only)."""
    return SyntheticPrincipal(environment, principal_ref, credential_version)


__all__ = [
    'ENVIRONMENT', 'TENANT_ID', 'FARM', 'PLOT', 'NODE_ID', 'OTHER_NODE_ID',
    'PRINCIPAL_REF', 'UNKNOWN_PRINCIPAL_REF', 'BOOT_ID', 'SESSION_ID',
    'ProvisioningError', 'ManagedSimulation', 'Sessions', 'SyntheticAdministrator',
    'SyntheticPrincipal', 'synthetic_binding', 'make_private_sandbox',
    'dispose_sandbox', 'logical_state_digest', 'provision_empty_f02',
    'enroll_synthetic_device', 'build_sandbox', 'synthetic_principal',
]
