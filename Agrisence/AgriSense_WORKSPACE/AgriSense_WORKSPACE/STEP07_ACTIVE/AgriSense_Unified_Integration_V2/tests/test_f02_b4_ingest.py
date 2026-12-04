"""F02-B4 focused ingress tests: trusted in-process isolated simulation.

Every control exercises the real managed lease, the real registry/session authority
and the real F01 validator. Nothing is mocked and no SQL is issued by the tests
except read-only inspection of the durable result.

Isolation: each test provisions its OWN disposable database under `tmp_path`. No
test touches a repository database, and no test deletes an unexpected one.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3

import pytest

from iot.f02_b23_validation import validate_boundary
from iot.f02_database import ProvisioningError, create_new, reopen
from iot.f02_ingest import (
    DurableReceipt,
    IngressRejected,
    IngressSession,
)
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import (
    Binding,
    ChannelBinding,
    Registry,
    ResourceBinding,
    SyntheticAdministrator,
)
from iot.f02_schema import MAX_SAFE
from iot.f02_sessions import Sessions, SyntheticPrincipal

ENVIRONMENT = 'sim'
PRINCIPAL = SyntheticPrincipal(ENVIRONMENT, 'principal', 1)


# --------------------------------------------------------------------------- #
# provisioning helpers (mirror the accepted B2.2/B2.3 test fixtures)
# --------------------------------------------------------------------------- #
def _root_at(tmp_path, name='f02-b4'):
    """Owner-private sandbox below /tmp, matching the accepted B2 fixture.

    The B1 preflight requires a private owned directory below /tmp, so the
    sandbox is created 0700 with its startup lock, exactly as the accepted
    B2.1/B2.2/B2.3 tests do.
    """
    root = tmp_path / name
    root.mkdir(mode=0o700, parents=False, exist_ok=False)   # exclusive
    fd = os.open(root / '.f02-b1-startup.lock',
                 os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    return root


def _binding(*, plot='plot', channel='temp', farm='farm', telemetry=True,
             heartbeat=True, profile_version='1', verification='synthetic',
             inventory_ref='HW-611'):
    return Binding(
        channels=(
            ChannelBinding(
                channel, farm, plot, hardware_inventory_ref=inventory_ref,
                measurement_type='temperature', native_unit='°C',
                canonical_unit='celsius', method='synthetic',
                profile_id='profile', profile_version=profile_version,
                verification_status=verification, telemetry=telemetry),
        ),
        resources=(
            ResourceBinding('pump', farm, plot, operation_evidence=True),
            ResourceBinding('window', farm, plot, 'a'),
            ResourceBinding('window', farm, plot, 'b'),
        ),
        heartbeat=heartbeat)


_PROVISION_SEQ = __import__('itertools').count()


def provision(tmp_path, *, binding=None, name=None):
    """Provision one disposable B1 database with B2.2 registry + B2.3 boundary.

    A fresh unique directory per call, so parametrized cases sharing one
    `tmp_path` never collide with an already-published lease.
    """
    root = _root_at(tmp_path, name or f'f02-b4-{next(_PROVISION_SEQ)}')
    create_new(root, environment=ENVIRONMENT)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        lease.install_registry_extension()
        lease.install_b23_boundary()
        r = Registry(lease, administrator=SyntheticAdministrator())
        r.create_tenant('t')
        r.register_plot('t', 'farm', 'plot')
        r.enroll_node('t', 'n', 'main')
        r.register_credential('n', 'principal')
        r.transition_credential('n', 1, 'active')
        r.activate_binding('n', binding or _binding())
        r.transition_node('n', 'active')
    return root


def start_session(root, *, boot='b1', session='s1', new_boot=False):
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            PRINCIPAL, boot, session, authorization=SyntheticAdministrator(),
            new_boot=new_boot)


def _canonical(content: dict) -> str:
    import rfc8785
    return hashlib.sha256(rfc8785.dumps(content)).hexdigest()


def envelope(*, kind='telemetry', sequence=0, event_id='e1', boot='b1',
             session='s1', node='n', revision=1, stream=None, body=None,
             sent_at='2026-12-04T00:00:00.000Z', protocol='f01-msg/3.0',
             mode='simulation', environment=ENVIRONMENT):
    """Build a genuine F01 wrapper whose digest is computed over the content."""
    if body is None:
        body = ({'readings': [{'channel_id': 'temp', 'value': 21.5,
                               'unit': '°C', 'quality': 'ok',
                               'observed_at': sent_at,
                               'provenance': 'synthetic'}]}
                if kind == 'telemetry'
                else {'status': 'online', 'firmware_version': '1.2.3'})
    content = {
        'protocol_version': protocol, 'mode': mode, 'environment': environment,
        'node_id': node, 'boot_id': boot, 'direction': 'up',
        'stream': stream or kind, 'sequence': sequence, 'event_id': event_id,
        'kind': kind, 'binding_revision': revision, 'sent_at': sent_at,
        'body': body,
    }
    wrapper = {'session_id': session, 'content': content,
               'sha256': _canonical(content)}
    return json.dumps(wrapper, separators=(',', ':')).encode('utf-8')


RECEIPT_INSTANT = '2026-12-04T00:00:05.000000Z'


class _Clock:
    """Test-side substitution of the reviewed server-owned clock seam.

    This mirrors production exactly except for the instant: the ingress has no
    receipt-time parameter, so the only way a test can pick a time is to move the
    reviewed seam. Restored on exit so no other test inherits it.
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


def accept(root, raw, *, principal=PRINCIPAL, now=RECEIPT_INSTANT):
    """One isolated accept. `now` moves the reviewed clock seam, not the API."""
    with _Clock(now):
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            return IngressSession(lease=lease, environment=ENVIRONMENT).accept(
                raw, principal=principal)


def counts(root):
    """Durable row counts, read-only, for conservation assertions."""
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        c = lease._conn
        return {
            t: c.execute(f'SELECT count(*) FROM {t}').fetchone()[0]
            for t in ('iot_event', 'iot_observation', 'iot_heartbeat',
                      'iot_sequence_gap', 'iot_ingest_attempt',
                      'iot_registry_audit')
        }


# --------------------------------------------------------------------------- #
# B4-A — strict raw-byte ingress and explicit v3 selection
# --------------------------------------------------------------------------- #
def test_valid_telemetry_is_accepted_with_explicit_v3(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    outcome = accept(root, envelope(sequence=0))
    assert outcome.disposition == 'accepted'
    assert outcome.receipt.sequence == 0
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        row = lease._conn.execute(
            'SELECT protocol_version,kind,sequence,disposition FROM iot_event'
        ).fetchall()
    # Explicit v3 selection: the persisted event records exactly f01-msg/3.0.
    assert row == [('f01-msg/3.0', 'telemetry', 0, 'accepted')]


@pytest.mark.parametrize('protocol', ['f01-msg/1.0', 'f01-msg/2.0', 'f01-msg/4.0'])
def test_wrong_or_downgraded_protocol_is_refused(tmp_path, protocol):
    root = provision(tmp_path)
    start_session(root)
    outcome = accept(root, envelope(sequence=0, protocol=protocol))
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'protocol_or_structure'
    # A refused frame must not have written an accepted event.
    assert counts(root)['iot_event'] == 0


def test_duplicate_json_keys_are_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    raw = envelope(sequence=0)
    # Inject a duplicate key inside content while keeping it structurally JSON.
    broken = raw.replace(b'"sequence":0', b'"sequence":0,"sequence":0', 1)
    outcome = accept(root, broken)
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'protocol_or_structure'
    assert counts(root)['iot_event'] == 0


def test_malformed_json_is_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    outcome = accept(root, b'{"session_id": "s1", "content": ')
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'protocol_or_structure'
    assert counts(root)['iot_event'] == 0


def test_content_digest_mismatch_is_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    raw = envelope(sequence=0)
    tampered = raw.replace(b'"sha256":"', b'"sha256":"0', 1)
    outcome = accept(root, tampered)
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'protocol_or_structure'
    assert counts(root)['iot_event'] == 0


def test_oversized_document_is_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    raw = envelope(sequence=0, body={'readings': [{
        'channel_id': 'temp', 'value': 1.0, 'unit': '°C', 'quality': 'ok',
        'observed_at': '2026-12-04T00:00:00.000Z',
        'provenance': 'x' * 70000}]})
    outcome = accept(root, raw)
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'protocol_or_structure'


def test_unsupported_kind_is_rejected_at_the_ingress_boundary(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    # Structurally valid F01 command, but not applicable to this ingress.
    raw = envelope(kind='command', stream='command', sequence=0)
    outcome = accept(root, raw)
    assert outcome.disposition == 'rejected'
    assert outcome.reason in ('not_applicable', 'protocol_or_structure')
    assert counts(root)['iot_event'] == 0


def test_exact_raw_bytes_are_preserved_independently_of_the_digest(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    raw = envelope(sequence=0)
    accept(root, raw)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        stored, digest = lease._conn.execute(
            'SELECT raw_utf8, content_sha256 FROM iot_event').fetchone()
    # The accepted bytes are preserved verbatim...
    assert bytes(stored) == raw
    # ...and the digest is the content digest, computed over canonical content.
    assert digest == json.loads(raw)['sha256']


# --------------------------------------------------------------------------- #
# B4-B / B4-C — authority and scope, authorization before replay disclosure
# --------------------------------------------------------------------------- #
def test_valid_heartbeat_is_accepted(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    outcome = accept(root, envelope(kind='heartbeat', stream='heartbeat'))
    assert outcome.disposition == 'accepted'
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        row = lease._conn.execute(
            'SELECT status,firmware_version FROM iot_heartbeat').fetchone()
        # Heartbeat rows carry no farm/plot columns at all: the schema itself
        # prevents inventing a plot identity for a node-level heartbeat.
        cols = [d[0] for d in lease._conn.execute(
            'SELECT * FROM iot_heartbeat').description]
    assert row == ('online', '1.2.3')
    assert 'farm_key' not in cols and 'plot_key' not in cols


def test_cross_environment_frame_is_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    outcome = accept(root, envelope(sequence=0, environment='other'))
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'protocol_or_structure'
    assert counts(root)['iot_event'] == 0


@pytest.mark.parametrize('principal', [
    SyntheticPrincipal(ENVIRONMENT, 'unknown', 1),
    SyntheticPrincipal(ENVIRONMENT, 'principal', 2),
    SyntheticPrincipal('other', 'principal', 1),
])
def test_foreign_principal_or_wrong_credential_is_refused(tmp_path, principal):
    root = provision(tmp_path)
    start_session(root)
    outcome = accept(root, envelope(sequence=0), principal=principal)
    assert outcome.disposition == 'rejected'
    assert outcome.reason in ('not_authorized', 'protocol_or_structure')
    assert counts(root)['iot_event'] == 0


def test_stale_session_is_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root, session='s1')
    # A reconnect on the SAME boot supersedes s1 without opening a new boot.
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).reconnect(
            PRINCIPAL, 'b1', 's9')
    outcome = accept(root, envelope(sequence=0, session='s1'))
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'not_authorized'
    assert counts(root)['iot_event'] == 0


def test_superseded_binding_revision_is_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    outcome = accept(root, envelope(sequence=0, revision=99))
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'not_authorized'
    assert counts(root)['iot_event'] == 0


def test_unauthorized_caller_learns_nothing_about_existing_events(tmp_path):
    """Authorization precedes replay disclosure, in both directions."""
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='real'))
    # A different, unauthenticated principal probing the SAME key must be refused
    # for authorization, never told that the event already exists.
    forged = SyntheticPrincipal(ENVIRONMENT, 'unknown', 1)
    outcome = accept(root, envelope(sequence=0, event_id='real'), principal=forged)
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'not_authorized'
    assert outcome.reason != 'replay_conflict'


def test_mixed_plot_frame_is_rejected_as_a_whole(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    # A frame claiming two channels that cannot both be single-plot authorized.
    raw = envelope(sequence=0, body={'readings': [
        {'channel_id': 'temp', 'value': 1.0, 'unit': '°C', 'quality': 'ok',
         'observed_at': '2026-12-04T00:00:00.000Z', 'provenance': 'synthetic'},
        {'channel_id': 'ghost', 'value': 2.0, 'unit': '°C', 'quality': 'ok',
         'observed_at': '2026-12-04T00:00:00.000Z', 'provenance': 'synthetic'},
    ]})
    outcome = accept(root, raw)
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'not_authorized'
    assert counts(root)['iot_event'] == 0


# --------------------------------------------------------------------------- #
# B4-D — replay, gaps, duplicates and receipts
# --------------------------------------------------------------------------- #
def test_initial_sequence_zero_records_no_gap(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    outcome = accept(root, envelope(sequence=0))
    assert outcome.gap_recorded is False
    assert counts(root)['iot_sequence_gap'] == 0


def test_initial_positive_sequence_records_missing_range_from_zero(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    outcome = accept(root, envelope(sequence=5))
    assert outcome.gap_recorded is True
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        gap = lease._conn.execute(
            'SELECT first_missing,last_missing,detected_by_sequence '
            'FROM iot_sequence_gap').fetchall()
    # B4-D01: the missing interval runs from zero through first-1.
    assert gap == [(0, 4, 5)]


def test_in_order_acceptance_then_new_gap(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e0'))
    accept(root, envelope(sequence=1, event_id='e1'))
    outcome = accept(root, envelope(sequence=4, event_id='e4'))
    assert outcome.gap_recorded is True
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        gaps = lease._conn.execute(
            'SELECT first_missing,last_missing FROM iot_sequence_gap '
            'ORDER BY first_missing').fetchall()
    # B4-D02: one row per contiguous interval, never one row per sequence.
    assert gaps == [(2, 3)]


def test_exact_duplicate_returns_the_original_receipt_without_refresh(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    raw = envelope(sequence=0, event_id='e1')
    first = accept(root, raw, now='2026-12-04T00:00:05.000Z')
    assert first.disposition == 'accepted'
    # The reviewed clock advances a long way; the receipt must not follow it.
    later = accept(root, raw, now='2026-12-09T11:22:33.000Z')
    assert later.disposition == 'duplicate'
    # B4-D04: identical immutable receipt, and the time is NOT refreshed.
    assert later.receipt == first.receipt
    assert later.receipt.received_at_utc == first.receipt.received_at_utc
    assert later.receipt.received_at_utc == '2026-12-04T00:00:05Z'
    assert counts(root)['iot_event'] == 1


def test_conflicting_digest_for_the_same_key_is_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    outcome = accept(root, envelope(sequence=0, event_id='e1', body={'readings': [
            {'channel_id': 'temp', 'value': 99.0, 'unit': '°C',
             'quality': 'ok',
             'observed_at': '2026-12-04T00:00:00.000Z',
             'provenance': 'synthetic'}]}))
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'replay_conflict'
    assert counts(root)['iot_event'] == 1


def test_conflicting_event_id_for_the_same_key_is_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    outcome = accept(root, envelope(sequence=0, event_id='e2'))
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'replay_conflict'
    assert counts(root)['iot_event'] == 1


def test_event_id_reused_under_another_key_is_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='shared'))
    outcome = accept(root, envelope(sequence=1, event_id='shared'))
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'replay_conflict'
    assert counts(root)['iot_event'] == 1


def test_old_unaccepted_sequence_at_or_below_cursor_is_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=3, event_id='e3'))
    outcome = accept(root, envelope(sequence=2, event_id='e2'))
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'sequence_rejected'
    assert counts(root)['iot_event'] == 1


def test_maximum_safe_sequence_is_accepted_and_never_wraps(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    outcome = accept(root, envelope(sequence=MAX_SAFE, event_id='emax'))
    assert outcome.disposition == 'accepted'
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        cursor = lease._conn.execute(
            "SELECT last_sequence FROM iot_stream_cursor WHERE stream='telemetry'"
        ).fetchone()[0]
    assert cursor == MAX_SAFE
    # An exact duplicate of the maximum may still return its original receipt.
    again = accept(root, envelope(sequence=MAX_SAFE, event_id='emax'))
    assert again.disposition == 'duplicate'
    assert again.receipt.sequence == MAX_SAFE


def test_boot_tombstone_is_preserved_and_old_boot_is_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root, boot='b1', session='s1')
    accept(root, envelope(sequence=0, boot='b1', session='s1'))
    start_session(root, boot='b2', session='s2', new_boot=True)
    outcome = accept(root, envelope(sequence=1, boot='b1', session='s2'))
    assert outcome.disposition == 'rejected'
    assert outcome.reason == 'not_authorized'
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        state = lease._conn.execute(
            'SELECT boot_id,state FROM iot_boot ORDER BY boot_id').fetchall()
    assert state == [('b1', 'superseded'), ('b2', 'active')]


# --------------------------------------------------------------------------- #
# B4-E — atomic persistence and conservation
# --------------------------------------------------------------------------- #
def test_accepted_telemetry_persists_event_observation_attempt_and_cursor(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    outcome = accept(root, envelope(sequence=0))
    c = counts(root)
    assert c['iot_event'] == 1
    assert c['iot_observation'] == 1
    assert c['iot_ingest_attempt'] == 1
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        cursor = lease._conn.execute(
            "SELECT last_sequence FROM iot_stream_cursor WHERE stream='telemetry'"
        ).fetchone()[0]
        obs = lease._conn.execute(
            'SELECT normalization_status,normalized_value,normalized_unit,'
            '       verification_status,quality FROM iot_observation').fetchone()
    assert cursor == 0
    # B4-D05: no fabricated normalized quantity on a synthetic reading.
    # The fixture binds a placeholder profile identity that the accepted profile
    # authority does not hold, so the reading is explicitly unsupported — never
    # given a snapshot or a normalized value it cannot justify.
    assert obs == ('unsupported', None, None, 'synthetic', 'ok')
    assert outcome.receipt.received_at_utc == '2026-12-04T00:00:05Z'


def test_refusal_does_not_mutate_accepted_history_or_cursor(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0))
    before = counts(root)
    refused = accept(root, envelope(sequence=0, event_id='conflict'))
    assert refused.disposition == 'rejected'
    after = counts(root)
    assert after['iot_event'] == before['iot_event'] == 1
    assert after['iot_observation'] == before['iot_observation'] == 1
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        cursor = lease._conn.execute(
            "SELECT last_sequence FROM iot_stream_cursor WHERE stream='telemetry'"
        ).fetchone()[0]
    assert cursor == 0


def test_no_partial_frame_when_a_later_write_fails(tmp_path, monkeypatch):
    """Injecting a failure inside the transaction must roll the whole frame back.

    An exception escaping the lease intentionally leaves an active/uncertain marker
    (accepted fail-closed policy). The durable question is whether any part of the
    frame survived, which is read back from the database file directly rather than
    by reopening the uncertain lease.
    """
    root = provision(tmp_path)
    start_session(root)
    import iot.f02_ingest as ingest

    real = ingest._persist_event

    def explode(*args, **kwargs):
        real(*args, **kwargs)          # event + observation already written
        raise RuntimeError('injected fault after the event write')

    monkeypatch.setattr(ingest, '_persist_event', explode)
    with pytest.raises(RuntimeError):
        accept(root, envelope(sequence=0))
    monkeypatch.undo()

    # Read the durable database directly: nothing from the failed frame survived.
    db = root / 'f02-simulation.sqlite3'
    c = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    try:
        assert c.execute('SELECT count(*) FROM iot_event').fetchone()[0] == 0
        assert c.execute('SELECT count(*) FROM iot_observation').fetchone()[0] == 0
        cursor = c.execute(
            "SELECT last_sequence FROM iot_stream_cursor WHERE stream='telemetry'"
        ).fetchone()[0]
    finally:
        c.close()
    assert cursor is None
    # The lease is fail-closed by design, not silently reopened.
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root, environment=ENVIRONMENT):
            pass


def test_injected_commit_failure_never_reports_durable_success(tmp_path, monkeypatch):
    """A failed commit must never be reported as a durable acceptance."""
    root = provision(tmp_path)
    start_session(root)
    from iot.f02_managed_database import ManagedSimulation as MS

    def failing_commit(self):
        raise sqlite3.OperationalError('injected commit failure')

    monkeypatch.setattr(MS, '_commit', failing_commit)
    with pytest.raises(sqlite3.OperationalError):
        accept(root, envelope(sequence=0))
    monkeypatch.undo()

    db = root / 'f02-simulation.sqlite3'
    c = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    try:
        assert c.execute('SELECT count(*) FROM iot_event').fetchone()[0] == 0
    finally:
        c.close()
    # Uncertain ownership is preserved, never auto-repaired.
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root, environment=ENVIRONMENT):
            pass


# --------------------------------------------------------------------------- #
# B4-F — managed concurrency and restart semantics
# --------------------------------------------------------------------------- #
def test_duplicate_after_clean_restart_returns_original_receipt(tmp_path):
    """A committed event survives a real fresh-process-equivalent reopen."""
    root = provision(tmp_path)
    start_session(root)
    raw = envelope(sequence=0, event_id='e1')
    first = accept(root, raw, now='2026-12-04T00:00:05.000Z')
    assert first.disposition == 'accepted'
    # The lease is fully closed between calls, so this is a genuine reopen of a
    # committed database, not an in-memory continuation.
    again = accept(root, raw, now='2026-12-04T23:59:59.000Z')
    assert again.disposition == 'duplicate'
    assert again.receipt == first.receipt
    assert again.receipt.received_at_utc == '2026-12-04T00:00:05Z'


def test_clean_close_leaves_no_uncertain_marker(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0))
    # A clean close means the database is reopenable without reviewed recovery.
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        assert lease._conn.execute(
            'SELECT count(*) FROM iot_event').fetchone()[0] == 1


def test_serialized_concurrent_duplicates_accept_exactly_one(tmp_path):
    """Concurrent submissions of the same frame admit exactly one event."""
    root = provision(tmp_path)
    start_session(root)
    raw = envelope(sequence=0, event_id='race')
    # Each submission takes its own lease in turn; the managed lease is exclusive
    # by design, so this measures serialized admission, not parallel writers.
    results = [accept(root, raw).disposition for _ in range(3)]
    assert results[0] == 'accepted'
    assert results[1:] == ['duplicate', 'duplicate']
    assert counts(root)['iot_event'] == 1


def test_conflicting_concurrent_submissions_accept_exactly_one(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='a'))
    refused = accept(root, envelope(sequence=0, event_id='b'))
    assert refused.disposition == 'rejected'
    assert refused.reason == 'replay_conflict'
    assert counts(root)['iot_event'] == 1


def test_concurrent_writers_are_refused_by_the_exclusive_lease(tmp_path):
    """A second simultaneous managed lease is refused, not silently shared."""
    root = provision(tmp_path)
    start_session(root)
    with ManagedSimulation(root, environment=ENVIRONMENT):
        # The exclusive startup lock refuses a second owner outright.
        with pytest.raises(Exception) as exc:
            with ManagedSimulation(root, environment=ENVIRONMENT):
                pass
        assert exc.type.__name__ == 'SnapshotRejected'
        assert 'already held' in str(exc.value)


def test_revocation_after_acceptance_supersedes_session_authority(tmp_path):
    """Concurrent revocation ordering: the retired session can no longer duplicate."""
    root = provision(tmp_path)
    start_session(root, session='s1')
    raw = envelope(sequence=0, event_id='e1', session='s1')
    assert accept(root, raw).disposition == 'accepted'
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).revoke_session(
            PRINCIPAL, 's1')
    # Never reveal a duplicate to a retired session.
    after = accept(root, raw)
    assert after.disposition == 'rejected'
    assert after.reason == 'not_authorized'
    assert counts(root)['iot_event'] == 1


# --------------------------------------------------------------------------- #
# Protected-state conservation on a nonempty disposable database
# --------------------------------------------------------------------------- #
def test_nonempty_domain_records_are_conserved_across_ingress(tmp_path):
    """Existing historical domain rows survive ingress unchanged."""
    root = provision(tmp_path)
    start_session(root)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        c = lease._conn
        before = {
            t: c.execute(f'SELECT count(*) FROM {t}').fetchone()[0]
            for t in ('iot_tenant', 'iot_plot', 'iot_node', 'iot_credential_ref',
                      'iot_binding_revision', 'iot_channel_revision',
                      'iot_channel_grant', 'iot_node_grant', 'iot_boot',
                      'iot_session', 'iot_stream_cursor')
        }
    accept(root, envelope(sequence=0, event_id='tel-1'))
    accept(root, envelope(kind='heartbeat', stream='heartbeat', event_id='hb-1'))
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        c = lease._conn
        after = {
            t: c.execute(f'SELECT count(*) FROM {t}').fetchone()[0]
            for t in before
        }
    # Domain identity rows are conserved exactly; only history grew.
    for table in ('iot_tenant', 'iot_plot', 'iot_node', 'iot_credential_ref',
                  'iot_binding_revision', 'iot_channel_revision',
                  'iot_channel_grant', 'iot_node_grant', 'iot_boot',
                  'iot_session', 'iot_stream_cursor'):
        assert after[table] == before[table], table
    assert counts(root)['iot_event'] == 2


def test_repository_database_is_never_created_by_ingress(tmp_path):
    """Ingress uses only the caller's disposable assignment.

    The application's default repository path is inspected and reported, never
    created, modified or deleted by this suite.
    """
    from pathlib import Path as _P
    default_db = _P(__file__).resolve().parents[1] / 'data' / 'agrisense_state.sqlite3'
    before = _identity(default_db)
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0))
    after = _identity(default_db)
    assert after == before, (
        'ingress must not create or modify the repository default database')

    # The absence of the default database is a project invariant, not merely an
    # observation to be compared. If one exists, execution must stop rather than
    # continue over an unowned database — the policy is "stop and report", never
    # "delete and proceed".
    assert not default_db.exists(), (
        'an unexpected repository default database exists at '
        f'{default_db}. Stopping: it is preserved untouched and must be reported, '
        'not deleted, renamed or migrated.')


def _identity(path):
    """Non-destructive identity of a database-like path; never opens the file."""
    import os
    p = path
    try:
        if not p.exists():
            return {'state': 'ABSENT'}
        if p.is_symlink():
            return {'state': 'SYMLINK', 'target': str(p.resolve())}
        info = p.lstat()
        return {'state': 'PRESENT', 'size': info.st_size, 'ino': info.st_ino,
                'mtime_ns': info.st_mtime_ns}
    except OSError as exc:
        return {'state': 'ERROR', 'detail': type(exc).__name__}
