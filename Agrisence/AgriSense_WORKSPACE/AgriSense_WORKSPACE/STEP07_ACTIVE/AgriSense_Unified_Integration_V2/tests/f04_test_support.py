"""F04 CP01 test support: real F02 provisioning and real F03 assignment.

Nothing here mocks an authority decision. Every helper drives the accepted frozen
entry points so the gateway's controls observe real durable behaviour.

The F02 side mirrors the accepted B2.2/B2.3/B4 fixtures exactly (owner-private
0700 sandbox below tmp_path, exclusive startup lock, `create_new`, managed lease
for provisioning, `SimulationExecutor` for submission), because those are the
supported boundaries — there is no shortcut into the managed database and this
module does not invent one.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone

import rfc8785

import iot.f03_schema as f03_schema
from iot import f01_contracts as F01
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_database import create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import (
    Binding,
    ChannelBinding,
    Registry,
    ResourceBinding,
    SyntheticAdministrator,
)
from iot.f02_sessions import Sessions, SyntheticPrincipal

ENVIRONMENT = 'sim'
PRINCIPAL = 'principal'
NODE = 'n'
TENANT = 't'
FARM = 'farm'
PLOT = 'plot'

#: The F02 receipt instant used by every control. The ingress has no receipt-time
#: parameter, so the only supported way to pick a time is to move the reviewed
#: clock seam inside the ingress module.
RECEIPT_INSTANT = '2026-12-04T00:00:05.000000Z'


# --------------------------------------------------------------------------- #
# The one deterministic clock
# --------------------------------------------------------------------------- #
class IngressClock:
    """Move the reviewed ingress clock seam for the duration of a block.

    This is the accepted B4 test discipline (`tests/test_f02_b4_ingest.py`
    ``_Clock``): the instant is a test input, the seam is production's, and the
    system clock is never touched.
    """

    def __init__(self, instant=RECEIPT_INSTANT):
        self.instant = instant

    def __enter__(self):
        import iot.f02_ingest as ingest
        self._saved = ingest._CLOCK
        ingest._CLOCK = lambda: self.instant
        return self

    def __exit__(self, *exc):
        import iot.f02_ingest as ingest
        ingest._CLOCK = self._saved
        return False


@dataclass(frozen=True)
class DeterministicClock:
    """A single frozen instant used by the gateway for every server-owned time.

    One clock, one instant, for message construction, observation, initialization,
    dispatch and result handling. Formatting matches the ISO-8601 Z form F03
    requires for ``now_utc``.
    """

    instant: datetime

    @classmethod
    def at(cls, iso: str) -> 'DeterministicClock':
        return cls(datetime.fromisoformat(iso.replace('Z', '+00:00')))

    def __call__(self) -> datetime:
        return self.instant

    @property
    def now_utc(self) -> str:
        return (self.instant.astimezone(timezone.utc)
                .isoformat().replace('+00:00', 'Z'))


NOW = '2026-12-06T00:00:00Z'
DEFAULT_CLOCK = DeterministicClock.at(NOW)


# --------------------------------------------------------------------------- #
# F02 provisioning (mirrors the accepted B2/B4 fixture)
# --------------------------------------------------------------------------- #
_SEQ = itertools.count()


def f02_root(tmp_path, name=None):
    """An owner-private sandbox below tmp_path, with its startup lock."""
    root = tmp_path / (name or f'f04-f02-{next(_SEQ)}')
    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    fd = os.open(root / '.f02-b1-startup.lock',
                 os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    return root


def default_binding(*, heartbeat=True, telemetry=True,
                    profile_version='1', verification='synthetic'):
    return Binding(
        channels=(
            ChannelBinding(
                'temp', FARM, PLOT, hardware_inventory_ref='HW-611',
                measurement_type='temperature', native_unit='°C',
                canonical_unit='celsius', method='synthetic',
                profile_id='profile', profile_version=profile_version,
                verification_status=verification, telemetry=telemetry),
        ),
        resources=(
            ResourceBinding('pump', FARM, PLOT, operation_evidence=True),
            ResourceBinding('window', FARM, PLOT, 'a'),
            ResourceBinding('window', FARM, PLOT, 'b'),
        ),
        heartbeat=heartbeat)


def provision_f02(tmp_path, *, binding=None, node_lifecycle='active',
                  credential_status='active'):
    """Provision one disposable F02 managed database with real registry state.

    ``credential_status`` and ``node_lifecycle`` let a control provision an
    already-revoked or already-retired identity without reaching into a table.
    """
    root = f02_root(tmp_path)
    create_new(root, environment=ENVIRONMENT)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        lease.install_registry_extension()
        lease.install_b23_boundary()
        r = Registry(lease, administrator=SyntheticAdministrator())
        r.create_tenant(TENANT)
        r.register_plot(TENANT, FARM, PLOT)
        r.enroll_node(TENANT, NODE, 'main')
        r.register_credential(NODE, PRINCIPAL)
        r.transition_credential(NODE, 1, credential_status)
        r.activate_binding(NODE, binding or default_binding())
        if node_lifecycle != 'enrolled':
            r.transition_node(NODE, node_lifecycle)
    return root


def start_session_f02(root, *, boot='b1', session='s1', new_boot=False):
    """Open a real boot/session through the accepted Sessions boundary."""
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            SyntheticPrincipal(ENVIRONMENT, PRINCIPAL, 1), boot, session,
            authorization=SyntheticAdministrator(), new_boot=new_boot)


def rotate_credential(root, *, version=2, status='active'):
    """Register and activate a new credential version (superseding the old one)."""
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        r = Registry(lease, administrator=SyntheticAdministrator())
        r.register_credential(NODE, PRINCIPAL)
        r.transition_credential(NODE, version, status)


def reactivate_credential(root, *, version=1):
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        Registry(lease, administrator=SyntheticAdministrator()).transition_credential(
            NODE, version, 'active')


def ingress_executor(root, *, capacity=8):
    """A live F02 executor over ``root``; caller owns the context manager."""
    return SimulationExecutor(root, environment=ENVIRONMENT, capacity=capacity)


# --------------------------------------------------------------------------- #
# Exact-byte F01 frame construction
# --------------------------------------------------------------------------- #
def canonical_sha256(content: dict) -> str:
    return hashlib.sha256(rfc8785.dumps(content)).hexdigest()


def telemetry_frame(*, sequence=0, event_id='e-0', boot='b1', session='s1',
                    node=NODE, revision=1, stream=None,
                    value=21.5, channel='temp', unit='°C',
                    sent_at='2026-12-04T00:00:00.000Z', protocol=None,
                    mode='simulation', environment=ENVIRONMENT,
                    kind='telemetry', body=None, session_override=None):
    """Build the exact bytes of one genuine F01 v3 message.

    ``session_override`` exists so a control can *claim* a session that is not the
    current one; that is a wire-level claim, and the durable authority is what
    refuses it.
    """
    if body is None:
        body = ({'readings': [{'channel_id': channel, 'value': value,
                               'unit': unit, 'quality': 'ok',
                               'observed_at': sent_at,
                               'provenance': 'synthetic'}]}
                if kind == 'telemetry'
                else {'status': 'online', 'firmware_version': '1.2.3'})
    content = {
        'protocol_version': protocol or F01.PROTOCOL_VERSION_V3,
        'mode': mode, 'environment': environment, 'node_id': node,
        'boot_id': boot, 'direction': 'up', 'stream': stream or kind,
        'sequence': sequence, 'event_id': event_id, 'kind': kind,
        'binding_revision': revision, 'sent_at': sent_at, 'body': body,
    }
    wrapper = {'session_id': session_override or session, 'content': content,
               'sha256': canonical_sha256(content)}
    return json.dumps(wrapper, separators=(',', ':')).encode('utf-8')


def heartbeat_frame(**kw):
    kw.setdefault('kind', 'heartbeat')
    kw.setdefault('stream', 'heartbeat')
    return telemetry_frame(**kw)


# --------------------------------------------------------------------------- #
# F03 ledger assignment
# --------------------------------------------------------------------------- #
def f03_assignment(root, *, environment=ENVIRONMENT, installed_at_utc=NOW):
    """Provision and assign an F03 ledger, mirroring the accepted F03 fixtures."""
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    root.chmod(0o700)
    f03_schema.provision(root, installed_at_utc=installed_at_utc,
                         environment=environment).close()
    return f03_schema.assign(root, environment=environment)


def record_f03_authority(conn, *, node_id=NODE, device_id='dev-1',
                         boot_id='b1', session_id='s1', credential_id='cred-1',
                         binding_revision=1, authority_revision=1,
                         effective_at_utc=NOW):
    """Record a live F03 current-authority row through the accepted entry point."""
    from iot import f03_connected as connected
    connected.record_current_authority(conn, connected.CurrentAuthority(
        node_id=node_id, device_id=device_id, boot_id=boot_id,
        session_id=session_id, credential_id=credential_id,
        binding_revision=binding_revision, authority_revision=authority_revision,
        effective_at_utc=effective_at_utc))


# --------------------------------------------------------------------------- #
# Read-only conservation
# --------------------------------------------------------------------------- #
def f02_counts(root) -> dict:
    """Durable row counts for conservation assertions. Read-only."""
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        c = lease._conn
        return {
            table: c.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
            for table in ('iot_event', 'iot_observation', 'iot_heartbeat',
                          'iot_ingest_attempt', 'iot_session', 'iot_boot')
        }
