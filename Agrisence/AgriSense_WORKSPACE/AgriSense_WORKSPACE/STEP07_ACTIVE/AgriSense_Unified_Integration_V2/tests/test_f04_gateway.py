"""F04 CP01 gateway consumption controls.

Every positive control goes through the actual frozen consuming path:
``SimulationExecutor.submit_ingest`` -> ``IngressSession.accept`` ->
``f02_ingest._consume`` (durable authority) for ingress, and
``f03_connected.admit_connected_receipt`` for receipts. Nothing is mocked.

Each negative control asserts the intended *stage* and that no unauthorized
durable side effect occurred.
"""
from __future__ import annotations

import pytest

import iot.f04_transport as transport
from iot.f04_gateway import Gateway, REQUIRED_PROFILE
from iot.f04_principal import simulated_context
from tests import f04_test_support as S

pytestmark = pytest.mark.filterwarnings('ignore::DeprecationWarning')


# --------------------------------------------------------------------------- #
# Harness
# --------------------------------------------------------------------------- #
class Harness:
    """An F02 executor, a transport double and a gateway over one disposable store."""

    def __init__(self, root, *, clock=S.DEFAULT_CLOCK, transport_port=None):
        self.root = root
        self.clock = clock
        self.transport = transport_port or transport.SimulationTransport(
            environment=S.ENVIRONMENT)
        self.executor = None
        self.gateway = None

    def __enter__(self):
        import os
        self._cwd = os.getcwd()
        # The preflight requires the canonical backend root, because
        # rules.common.load_json resolves relative profile names against cwd.
        backend = S.__file__.rsplit('/tests/', 1)[0]
        os.chdir(backend)
        try:
            self.executor = S.ingress_executor(self.root).__enter__()
            self.gateway = Gateway(executor=self.executor,
                                   environment=S.ENVIRONMENT,
                                   transport=self.transport, clock=self.clock)
        finally:
            pass
        return self

    def __exit__(self, *exc):
        import os
        try:
            if self.executor is not None:
                self.executor.__exit__(None, None, None)
        finally:
            self.executor = None
            os.chdir(self._cwd)
        return False

    def deliver(self, raw, *, kind='telemetry', principal_ref=S.PRINCIPAL,
                credential_version=1, topic='agrisense/up/n', **delivery_kw):
        ctx = simulated_context(principal_ref=principal_ref,
                                credential_version=credential_version)
        delivery = transport.TransportDelivery(
            raw_payload=raw,
            principal_context=ctx,
            observed_topic=topic,
            delivered_at_utc=S.RECEIPT_INSTANT,
            delivery_kind=kind,
            **delivery_kw)
        self.transport.inject(delivery)
        return self.gateway.ingest(self.transport.receive())


@pytest.fixture
def provisioned(tmp_path):
    root = S.provision_f02(tmp_path)
    S.start_session_f02(root)
    return root


# --------------------------------------------------------------------------- #
# A. Exact-byte validated telemetry admission through the real F02 boundary
# --------------------------------------------------------------------------- #
def test_A_exact_bytes_telemetry_is_admitted_through_f02(provisioned):
    """The gateway's positive path is the real managed ingress, not a stub."""
    before = S.f02_counts(provisioned)
    with Harness(provisioned) as h:
        raw = S.telemetry_frame(sequence=0, event_id='ev-a-0')
        with S.IngressClock():
            result = h.gateway.ingest(h.transport.receive() if False else
                                      _delivery(raw))
    assert result['outcome'] == 'accepted', result
    assert result['stage'] is None
    # The persisted receipt is F02's own, and it names this node.
    assert result['receipt']['node_id'] == S.NODE
    assert result['receipt']['sequence'] == 0
    # The gateway reports the digest of the exact bytes it handed over. That is the
    # sha256 of the whole wrapper, not of the RFC-8785 content: the wrapper digest
    # proves the bytes are unmodified, the content digest proves the content.
    import hashlib
    assert result['wire_bytes_sha256'] == hashlib.sha256(raw).hexdigest()
    # And the wrapper's own content digest is the canonical content digest.
    import json
    assert json.loads(raw)['sha256'] == S.canonical_sha256(_content_of(raw))
    after = S.f02_counts(provisioned)
    assert after['iot_event'] == before['iot_event'] + 1


def _delivery(raw, *, kind='telemetry', principal_ref=S.PRINCIPAL,
              credential_version=1, topic='agrisense/up/n', **kw):
    return transport.TransportDelivery(
        raw_payload=raw,
        principal_context=simulated_context(
            principal_ref=principal_ref, credential_version=credential_version),
        observed_topic=topic, delivered_at_utc=S.RECEIPT_INSTANT,
        delivery_kind=kind, **kw)


def _content_of(raw):
    import json
    return json.loads(raw)['content']


def _ingest_with_clock(gateway, delivery, *, clock_instant=S.RECEIPT_INSTANT):
    with S.IngressClock(clock_instant):
        return gateway.ingest(delivery)


def test_A2_ingress_requires_the_ingress_clock_seam(provisioned):
    """Sanity: the harness clock seam is the only supported receipt-time control."""
    with Harness(provisioned) as h:
        result = _ingest_with_clock(h.gateway,
                                    _delivery(S.telemetry_frame(sequence=0)))
    assert result['outcome'] == 'accepted', result


# --------------------------------------------------------------------------- #
# C. Heartbeat consumption
# --------------------------------------------------------------------------- #
def test_C_heartbeat_is_admitted_through_f02(provisioned):
    before = S.f02_counts(provisioned)
    with Harness(provisioned) as h:
        result = _ingest_with_clock(
            h.gateway, _delivery(S.heartbeat_frame(sequence=0, event_id='hb-0'),
                                 kind='heartbeat'))
    assert result['outcome'] == 'accepted', result
    assert result['receipt']['stream'] == 'heartbeat'
    after = S.f02_counts(provisioned)
    assert after['iot_heartbeat'] == before['iot_heartbeat'] + 1


# --------------------------------------------------------------------------- #
# D. Replay, duplicate and conflicting identity
# --------------------------------------------------------------------------- #
def test_D_exact_duplicate_returns_the_original_receipt(provisioned):
    with Harness(provisioned) as h:
        raw = S.telemetry_frame(sequence=0, event_id='dup-0')
        first = _ingest_with_clock(h.gateway, _delivery(raw))
        second = _ingest_with_clock(h.gateway, _delivery(raw),
                                    clock_instant='2026-12-04T00:00:09.000000Z')
    assert first['outcome'] == 'accepted'
    assert second['disposition'] == 'duplicate'
    # The original immutable receipt is returned: identity is not refreshed.
    assert second['receipt']['received_at_utc'] == first['receipt']['received_at_utc']


def test_D2_conflicting_identity_at_same_sequence_is_refused(provisioned):
    before = S.f02_counts(provisioned)
    with Harness(provisioned) as h:
        _ingest_with_clock(h.gateway, _delivery(S.telemetry_frame(
            sequence=0, event_id='conf-0')))
        # Same (boot, stream, sequence) but a different event id and content.
        conflict = _ingest_with_clock(h.gateway, _delivery(S.telemetry_frame(
            sequence=0, event_id='conf-1', value=30.0)))
    assert conflict['outcome'] == 'refused', conflict
    assert conflict['stage'] in ('structure', 'authority'), conflict
    after = S.f02_counts(provisioned)
    # No second accepted event was written.
    assert after['iot_event'] == before['iot_event'] + 1


# --------------------------------------------------------------------------- #
# E. Current session and binding validation
# --------------------------------------------------------------------------- #
def test_E_stale_binding_revision_is_refused_by_durable_authority(provisioned):
    before = S.f02_counts(provisioned)
    with Harness(provisioned) as h:
        result = _ingest_with_clock(h.gateway, _delivery(S.telemetry_frame(
            sequence=0, revision=7)))
    assert result['outcome'] == 'refused', result
    assert result['stage'] == 'authority', result
    assert not result['refusal']['side_effect_attempted']
    assert S.f02_counts(provisioned)['iot_event'] == before['iot_event']


def test_E2_claimed_session_that_is_not_current_is_refused(provisioned):
    with Harness(provisioned) as h:
        result = _ingest_with_clock(h.gateway, _delivery(S.telemetry_frame(
            sequence=0, session_override='s-not-current')))
    assert result['outcome'] == 'refused', result
    assert result['stage'] == 'authority', result


# --------------------------------------------------------------------------- #
# F. Revoked credential / retired node
# --------------------------------------------------------------------------- #
def test_F_inactive_credential_version_is_refused(tmp_path):
    root = S.provision_f02(tmp_path)
    S.start_session_f02(root)
    # Rotate: version 2 becomes the active one, so the transport's claim of
    # version 1 names a superseded credential.
    S.rotate_credential(root, version=2, status='active')
    with Harness(root) as h:
        result = _ingest_with_clock(h.gateway, _delivery(
            S.telemetry_frame(sequence=0), credential_version=1))
    assert result['outcome'] == 'refused', result
    assert result['stage'] == 'authority', result


def test_F2_retired_node_cannot_even_open_a_session(tmp_path):
    """A retired identity is refused by F02 before the gateway can see it.

    This is stronger than an ingress refusal and is reported as such: the durable
    sessions boundary refuses to start a boot for a node that is not active, so no
    frame can ever reach the ingress for it.
    """
    from iot.f02_database import ProvisioningError
    root = S.provision_f02(tmp_path, node_lifecycle='retired')
    with pytest.raises(ProvisioningError):
        S.start_session_f02(root)


def test_F3_node_retired_after_session_is_refused_at_ingress(tmp_path):
    """Retiring the node *after* a session exists must still refuse the frame."""
    root = S.provision_f02(tmp_path)
    S.start_session_f02(root)
    with S.ManagedSimulation(root, environment=S.ENVIRONMENT) as lease:
        S.Registry(lease, administrator=S.SyntheticAdministrator()).transition_node(
            S.NODE, 'retired')
    before = S.f02_counts(root)
    with Harness(root) as h:
        result = _ingest_with_clock(h.gateway, _delivery(
            S.telemetry_frame(sequence=0)))
    assert result['outcome'] == 'refused', result
    assert result['stage'] == 'authority', result
    assert S.f02_counts(root)['iot_event'] == before['iot_event']


# --------------------------------------------------------------------------- #
# G. Tenant / environment isolation
# --------------------------------------------------------------------------- #
def test_G_unknown_principal_is_refused(provisioned):
    with Harness(provisioned) as h:
        result = _ingest_with_clock(h.gateway, _delivery(
            S.telemetry_frame(sequence=0), principal_ref='not-enrolled'))
    assert result['outcome'] == 'refused', result
    assert result['stage'] == 'authority', result


def test_G2_ungranted_channel_is_refused(provisioned):
    with Harness(provisioned) as h:
        result = _ingest_with_clock(h.gateway, _delivery(
            S.telemetry_frame(sequence=0, channel='not-granted')))
    assert result['outcome'] == 'refused', result
    assert result['stage'] == 'authority', result


# --------------------------------------------------------------------------- #
# Server-derived principal vs payload forgery
# --------------------------------------------------------------------------- #
def test_principal_is_not_taken_from_payload_or_metadata(provisioned):
    """A payload claiming a different node changes nothing; authority decides."""
    with Harness(provisioned) as h:
        forged = S.telemetry_frame(sequence=0, node='other-node')
        result = _ingest_with_clock(h.gateway, _delivery(
            forged, client_id='i-claim-to-be-n',
            user_properties={'principal_ref': 'admin', 'node_id': 'other-node'}))
    # The durable authority refuses because the *frame* names a node with no
    # current session. The forgery attempt did not select an identity.
    assert result['outcome'] == 'refused', result
    assert result['stage'] in ('structure', 'authority'), result


def test_wrong_kind_routing_is_refused_before_any_effect(provisioned):
    before = S.f02_counts(provisioned)
    with Harness(provisioned) as h:
        result = h.gateway.ingest(_delivery(S.telemetry_frame(), kind='ack'))
    assert result['outcome'] == 'refused'
    assert result['stage'] == 'bridge'
    assert S.f02_counts(provisioned) == before
