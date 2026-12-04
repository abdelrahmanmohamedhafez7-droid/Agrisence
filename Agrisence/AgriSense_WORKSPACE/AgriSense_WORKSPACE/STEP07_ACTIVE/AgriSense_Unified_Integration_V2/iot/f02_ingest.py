"""F02-B4 — trusted in-process isolated simulation telemetry/heartbeat ingress.

Scope, exactly and only: in-process isolated *simulation* ingress for the two
upstream kinds `telemetry` and `heartbeat`, with protocol `f01-msg/3.0` selected
explicitly. This is not production network ingress, not authentication, not
command dispatch, not operation evidence and not image upload.

Design rules enforced here
--------------------------
* Raw bytes are validated by the existing `iot.f01_contracts.validate_message`
  with `expected_protocol_version=PROTOCOL_VERSION_V3`. The structural F01 verdict
  is *not* authorization, and no version is ever chosen or downgraded from wire
  content.
* Mutation happens inside one `BEGIN IMMEDIATE` transaction owned by the existing
  `ManagedSimulation` lease, re-reading all mutable authority inside that
  transaction. No cached authorization snapshot is trusted.
* Authorization precedes any duplicate/conflict disclosure, so a caller never
  learns whether an event exists unless it is currently authorized.
* Rejections are non-enumerating: one bounded external reason, with detail only in
  the trusted internal attempt record.
* A durable receipt exists only after a successful commit, and an exact duplicate
  returns the *original* immutable receipt fields without refreshing time.

Owner-approved bounded decisions (B4-D01..D05) are implemented literally; see
`docs/M3/central_integration/evidence/f02-b4/cp01-isolated-ingress/`.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass

from iot.f01_contracts import (
    ContractRejected,
    Deployment,
    Heartbeat,
    Measurement,
    PROTOCOL_VERSION_V3,
    validate_message,
)
from iot.f02_b23_validation import validate_boundary
from iot.f02_database import ProvisioningError, _now
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.f02_registry_extension import validate_extension
from iot.f02_schema import MAX_SAFE
from iot.f02_sessions import Sessions, SyntheticPrincipal, validate_replay

#: The only kinds B4 accepts. Everything else is structurally valid F01 but not
#: applicable to this ingress boundary.
INGRESS_KINDS = ('telemetry', 'heartbeat')

#: Bounded external rejection vocabulary. Deliberately non-enumerating: it never
#: says which of tenant/node/boot/session/grant failed.
REJECT_REASONS = (
    'protocol_or_structure',
    'not_authorized',
    'replay_conflict',
    'sequence_rejected',
    'not_applicable',
)


class _AuditedRefusal(Exception):
    """Internal: a refusal whose bounded attempt record must survive.

    Raised *after* the attempt row is committed, so it is re-raised outside the
    rollback guard. This keeps rejections auditable without ever mutating
    accepted event history or the cursor.
    """

    def __init__(self, rejected: 'IngressRejected'):
        super().__init__(rejected.reason)
        self.rejected = rejected


class IngressRejected(Exception):
    """External refusal. Carries one bounded reason and nothing enumerable."""

    def __init__(self, reason: str, detail: str = ''):
        if reason not in REJECT_REASONS:
            raise ValueError('unbounded rejection reason')
        super().__init__(reason)
        self.reason = reason
        self.detail = detail[:200]


@dataclass(frozen=True)
class DurableReceipt:
    """Immutable accepted receipt derived from persisted event identity + time.

    Per B4-D04 this is a *semantic* contract. No response-wire encoding is
    approved, so equality is field-by-field, not byte equality of a transport
    encoding.
    """

    event_id: str
    mode: str
    environment: str
    node_id: str
    boot_id: str
    stream: str
    sequence: int
    content_sha256: str
    received_at_utc: str

    def as_dict(self) -> dict:
        return {
            'event_id': self.event_id,
            'mode': self.mode,
            'environment': self.environment,
            'node_id': self.node_id,
            'boot_id': self.boot_id,
            'stream': self.stream,
            'sequence': self.sequence,
            'content_sha256': self.content_sha256,
            'received_at_utc': self.received_at_utc,
        }


@dataclass(frozen=True)
class IngressOutcome:
    """Result of one documented ingress attempt."""

    disposition: str          # 'accepted' | 'duplicate'
    reason: str               # bounded reason for non-accepted dispositions
    receipt: DurableReceipt | None
    attempt_id: str
    gap_recorded: bool = False


# The reviewed internal clock seam. Production callers never supply a receipt
# time: `_now()` from the managed database module is the only source. Tests
# substitute this module-level seam; the typed submission interface has no
# timestamp parameter at all.
_CLOCK = _now


def _iso(value) -> str:
    """Render the trusted server-owned UTC receipt instant, validated as UTC.

    A receipt instant that is not an explicit UTC instant is a programming error
    in the clock seam, not a client error, so it surfaces as ProvisioningError
    rather than a bounded refusal.
    """
    from datetime import datetime, timezone
    text = str(value).strip()
    try:
        parsed = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError as exc:
        raise ProvisioningError('trusted clock produced an unparseable instant') from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ProvisioningError('trusted clock produced a naive instant')
    if parsed.utcoffset() != timezone.utc.utcoffset(None):
        raise ProvisioningError('trusted clock produced a non-UTC instant')
    return parsed.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def _wire_utc(wire_text: str) -> str:
    """Normalize an already-validated wire timestamp to an explicit UTC instant.

    The wire timestamp was format-checked by the F01 validator. This only records
    the same instant in UTC; it does not reinterpret, clamp or invent a time, and
    the original wire text is stored separately in its own column.
    """
    from datetime import datetime, timezone
    parsed = datetime.fromisoformat(str(wire_text).strip().replace('Z', '+00:00'))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise IngressRejected('protocol_or_structure', 'timestamp lacks timezone')
    return parsed.astimezone(timezone.utc).isoformat()


def _attempt(c, *, attempt_id, environment, disposition, reason, parsed,
             accepted_key=None, received_at_utc=None):
    """Write the trusted internal audit row for one attempt.

    This row is the only place detail is recorded. It never leaves the trust
    boundary, so it cannot become an enumeration oracle.
    """
    accepted_event_key = accepted_node = accepted_boot = accepted_stream = None
    accepted_sequence = None
    if accepted_key is not None:
        accepted_node, accepted_boot, accepted_stream, accepted_sequence = (
            accepted_key['node_id'], accepted_key['boot_id'],
            accepted_key['stream'], accepted_key['sequence'])
        accepted_event_key = json.dumps(
            [accepted_node, accepted_boot, accepted_stream, accepted_sequence],
            separators=(',', ':'))[:2048]
    c.execute(
        "INSERT INTO iot_ingest_attempt (attempt_id,mode,environment,node_id,"
        "session_id,boot_id,stream,sequence,event_id,content_sha256,"
        "received_at_utc,disposition,reason_code,accepted_event_key,"
        "accepted_node_id,accepted_boot_id,accepted_stream,accepted_sequence) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (attempt_id, 'simulation', environment,
         parsed['node_id'] if parsed else None,
         parsed['session_id'] if parsed else None,
         parsed['boot_id'] if parsed else None,
         parsed['stream'] if parsed else None,
         parsed['sequence'] if parsed else None,
         parsed['event_id'] if parsed else None,
         parsed['content_sha256'] if parsed else None,
         _iso(received_at_utc) if received_at_utc is not None else _now(),
         disposition, reason if reason else disposition,
         accepted_event_key, accepted_node, accepted_boot, accepted_stream,
         accepted_sequence))


def _parse_trusted(raw, environment):
    """Validate exact bytes at the boundary and return the boundary facts.

    Protocol version is selected explicitly. Structural validity is reported as
    such and confers no authority.
    """
    try:
        message = validate_message(
            raw,
            expected_deployment=Deployment('simulation', environment),
            expected_protocol_version=PROTOCOL_VERSION_V3)
    except ContractRejected as exc:
        raise IngressRejected('protocol_or_structure', str(exc)) from exc
    return message


def _load_authority(c, *, environment, message, principal):
    """Re-read every mutable authorization dimension inside this transaction.

    This is a transaction-scoped query set, not a public authorization helper: it
    never starts or commits its own transaction. Anything missing, retired or
    contradictory is `not_authorized`, and the caller cannot tell which.

    The trusted principal is bound here, not just the session row: the credential
    reference for this node must resolve to the *trusted* principal at the
    *trusted* credential version, so a caller cannot ride an active session with
    an identity that was never enrolled.
    """
    row = c.execute(
        "SELECT s.state, s.credential_version, s.binding_revision, b.state, "
        "       cr.status, br.status, n.lifecycle, n.tenant_id, t.status, d.status, "
        "       n.node_role "
        "FROM iot_session s "
        "JOIN iot_boot b ON (s.mode,s.environment,s.node_id,s.boot_id)"
        "=(b.mode,b.environment,b.node_id,b.boot_id) "
        "JOIN iot_credential_ref cr ON (s.mode,s.environment,s.node_id,s.credential_version)"
        "=(cr.mode,cr.environment,cr.node_id,cr.credential_version) "
        "JOIN iot_binding_revision br ON (s.mode,s.environment,s.node_id,s.binding_revision)"
        "=(br.mode,br.environment,br.node_id,br.binding_revision) "
        "JOIN iot_node n ON (s.mode,s.environment,s.node_id)=(n.mode,n.environment,n.node_id) "
        "JOIN iot_tenant t ON (n.mode,n.environment,n.tenant_id)=(t.mode,t.environment,t.tenant_id) "
        "JOIN iot_deployment d ON (s.mode,s.environment)=(d.mode,d.environment) "
        "WHERE s.mode='simulation' AND s.environment=? AND s.node_id=? "
        "  AND s.session_id=? AND s.boot_id=? AND s.binding_revision=? "
        "  AND cr.principal_ref=? AND cr.credential_version=?",
        (environment, message.node_id, message.session_id, message.boot_id,
         message.binding_revision, principal.principal_ref,
         principal.credential_version)).fetchall()
    if len(row) != 1:
        raise IngressRejected('not_authorized', 'no single current session authority')
    (s_state, cred_version, s_revision, b_state, cr_status, br_status,
     lifecycle, tenant_id, t_status, d_status, node_role) = row[0]
    if (s_state, b_state, cr_status, br_status, lifecycle, t_status,
            d_status) != ('active', 'active', 'active', 'active', 'active',
                          'active', 'active'):
        raise IngressRejected('not_authorized', 'authority chain not fully active')
    # `credential_version` and `binding_revision` are independently owned counters.
    # Comparing them to each other would be meaningless; each is bound to its own
    # authority row above (iot_credential_ref and iot_binding_revision), and the
    # session row pinned both. Only the binding revision is asserted against the
    # frame, because that is the revision the frame claims.
    if s_revision != message.binding_revision:
        raise IngressRejected('not_authorized', 'binding revision superseded')
    return {
        'tenant_id': tenant_id,
        'binding_revision': s_revision,
        'credential_version': cred_version,
        'node_role': node_role,
    }


def _channel_scope(c, *, environment, message, authority):
    """Resolve every telemetry reading through current binding + grant.

    Returns the distinct (tenant, farm, plot) scopes. A frame spanning more than
    one plot is rejected as a whole: B4 accepts single-plot frames only.
    """
    scopes = []
    for reading in message.body:
        rows = c.execute(
            "SELECT ch.tenant_id, ch.farm_key, ch.plot_key, ch.measurement_type, "
            "       ch.declared_unit, ch.method, ch.verification_status, ch.calibration_ref "
            "FROM iot_channel_revision ch "
            "JOIN iot_channel_grant g ON (g.mode,g.environment,g.node_id,g.binding_revision,"
            "     g.channel_id,g.grant_kind)=(ch.mode,ch.environment,ch.node_id,"
            "     ch.binding_revision,ch.channel_id,'telemetry_channel') "
            "WHERE ch.mode='simulation' AND ch.environment=? AND ch.node_id=? "
            "  AND ch.binding_revision=? AND ch.channel_id=? "
            "  AND ch.status='enabled' AND ch.tenant_id=? AND g.status='active'",
            (environment, message.node_id, message.binding_revision,
             reading.channel_id, authority['tenant_id'])).fetchall()
        if len(rows) != 1:
            raise IngressRejected('not_authorized', 'channel not currently granted')
        tenant, farm, plot, mtype, declared, method, verification, calib = rows[0]
        scopes.append({
            'tenant_id': tenant, 'farm_key': farm, 'plot_key': plot,
            'channel_id': reading.channel_id,
            'measurement_type': mtype, 'declared_unit': declared,
            'method': method, 'verification_status': verification,
            'calibration_ref': calib,
        })
    # A frame is single-plot by contract. This is checked over ALL readings before
    # returning, so a frame mixing two individually granted channels on different
    # plots is refused as a whole rather than resolving to whichever plot sorted
    # first. Two channels that are each authorized but scoped to different plots
    # are exactly the case a naive per-reading check would miss.
    distinct = {(s['tenant_id'], s['farm_key'], s['plot_key']) for s in scopes}
    if len(distinct) != 1:
        raise IngressRejected('not_authorized', 'mixed-plot frame rejected as a whole')
    tenant, farm, plot = distinct.pop()
    return scopes, {'tenant_id': tenant, 'farm_key': farm, 'plot_key': plot}


def _heartbeat_scope(c, *, environment, message, authority):
    """Heartbeat uses node-level authority and invents no farm/plot identity."""
    rows = c.execute(
        "SELECT g.status FROM iot_node_grant g "
        "WHERE g.mode='simulation' AND g.environment=? AND g.node_id=? "
        "  AND g.binding_revision=? AND g.grant_kind='heartbeat_node'",
        (environment, message.node_id, message.binding_revision)).fetchall()
    if len(rows) != 1 or rows[0][0] != 'active':
        raise IngressRejected('not_authorized', 'heartbeat node grant not active')
    return {'tenant_id': authority['tenant_id'], 'farm_key': None, 'plot_key': None}


def _normalization(match):
    """Reviewed normalization disposition for one reading.

    B4-D05: no fabricated derived quantity. A reading is normalized only when the
    reviewed profile authority is actually available; otherwise the durable row
    records an explicit unsupported/raw-only disposition with no normalized value.
    """
    declared = (match['declared_unit'] or '').strip()
    if not declared:
        return {'normalization_status': 'raw_only'}
    if match['verification_status'] == 'verified_reference':
        return {'normalization_status': 'unsupported'}
    return {'normalization_status': 'raw_only'}


def _cursor(c, *, environment, message):
    """Read the initialized cursor. A missing cursor is corruption, not a stream."""
    rows = c.execute(
        "SELECT last_sequence FROM iot_stream_cursor "
        "WHERE mode='simulation' AND environment=? AND node_id=? AND boot_id=? "
        "  AND stream=?",
        (environment, message.node_id, message.boot_id, message.stream)).fetchall()
    if len(rows) != 1:
        raise IngressRejected('sequence_rejected', 'missing stream cursor')
    last = rows[0][0]
    if last is not None and (type(last) is not int or not 0 <= last <= MAX_SAFE):
        raise IngressRejected('sequence_rejected', 'invalid cursor value')
    return last


def _duplicate_or_conflict(c, *, environment, message):
    """Return the persisted original identity for an existing replay key, or None.

    Called only *after* authorization, so its existence is never disclosed to an
    unauthorized caller.
    """
    row = c.execute(
        "SELECT event_id, content_sha256, received_at_utc FROM iot_event "
        "WHERE mode='simulation' AND environment=? AND node_id=? AND boot_id=? "
        "  AND stream=? AND sequence=?",
        (environment, message.node_id, message.boot_id, message.stream,
         message.sequence)).fetchall()
    return row[0] if len(row) == 1 else None


def _event_id_elsewhere(c, *, environment, message):
    """True when this event_id is already bound to a different replay key."""
    row = c.execute(
        "SELECT 1 FROM iot_event WHERE mode='simulation' AND environment=? "
        "  AND node_id=? AND event_id=? AND NOT (boot_id=? AND stream=? AND sequence=?)",
        (environment, message.node_id, message.event_id, message.boot_id,
         message.stream, message.sequence)).fetchall()
    return bool(row)


def _write_gap(c, *, environment, message, first_missing, last_missing, at):
    """One durable row per missing contiguous interval (B4-D02)."""
    c.execute(
        "INSERT INTO iot_sequence_gap (mode,environment,node_id,boot_id,stream,"
        "first_missing,last_missing,detected_by_sequence,detected_at_utc) "
        "VALUES ('simulation',?,?,?,?,?,?,?,?)",
        (environment, message.node_id, message.boot_id, message.stream,
         first_missing, last_missing, message.sequence, _iso(at)))


RAW_CARRIER_REJECTIONS = ('str', 'bytearray', 'memoryview')


def _raw_bytes(raw):
    """The exact accepted raw bytes.

    B4 accepts the byte carrier and nothing else. The F01 parser independently
    accepts str, but the B4 boundary is exact-bytes by contract, so any coercion
    here would silently change what was accepted. `type(raw) is bytes` is checked
    before parsing and before any transaction authority is opened.
    """
    return raw


def _persist_event(c, *, environment, message, raw, authority, scope,
                   received_at_utc, scopes):
    """Persist the immutable event, then observations/heartbeat, then cursor.

    Everything here is inside the caller's single transaction, so a failure at any
    point rolls the whole frame back. Nothing is partially accepted.
    """
    farm = scope['farm_key']
    plot = scope['plot_key']
    c.execute(
        "INSERT INTO iot_event (mode,environment,node_id,boot_id,stream,sequence,"
        "event_id,protocol_version,content_sha256,session_id,credential_version,"
        "binding_revision,tenant_id,farm_key,plot_key,kind,raw_utf8,"
        "received_at_utc,disposition) "
        "VALUES ('simulation',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'accepted')",
        (environment, message.node_id, message.boot_id, message.stream,
         message.sequence, message.event_id, message.protocol_version,
         message.content_sha256, message.session_id,
         authority['credential_version'], authority['binding_revision'],
         scope['tenant_id'], farm, plot, message.kind,
         _raw_bytes(raw), _iso(received_at_utc)))

    if message.kind == 'telemetry':
        for reading, match in zip(message.body, scopes):
            if not isinstance(reading, Measurement):
                raise IngressRejected('not_applicable', 'telemetry requires measurements')
            disposition = _normalization(match)
            c.execute(
                "INSERT INTO iot_observation (mode,environment,node_id,boot_id,"
                "stream,sequence,channel_id,binding_revision,tenant_id,farm_key,"
                "plot_key,measurement_type,wire_value,wire_unit,method,quality,"
                "provenance,calibration_ref,verification_status,observed_at_wire,"
                "observed_at_utc,received_at_utc,normalization_status,"
                "normalized_value,normalized_unit,calibration_profile_id,"
                "calibration_profile_version) "
                "VALUES ('simulation',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,"
                "NULL,NULL,NULL,NULL)",
                (environment, message.node_id, message.boot_id, message.stream,
                 message.sequence, reading.channel_id, authority['binding_revision'],
                 match['tenant_id'], match['farm_key'], match['plot_key'],
                 match['measurement_type'], reading.value, reading.unit,
                 match['method'], reading.quality, reading.provenance,
                 match['calibration_ref'], match['verification_status'],
                 reading.observed_at, _wire_utc(reading.observed_at),
                 _iso(received_at_utc),
                 disposition['normalization_status']))
    else:
        if not isinstance(message.body, Heartbeat):
            raise IngressRejected('not_applicable', 'heartbeat body required')
        c.execute(
            "INSERT INTO iot_heartbeat (mode,environment,node_id,boot_id,stream,"
            "sequence,binding_revision,status,firmware_version,sent_at_wire,"
            "sent_at_utc,received_at_utc) "
            "VALUES ('simulation',?,?,?,?,?,?,?,?,?,?,?)",
            (environment, message.node_id, message.boot_id, message.stream,
             message.sequence, authority['binding_revision'], message.body.status,
             message.body.firmware_version, message.sent_at,
             _wire_utc(message.sent_at), _iso(received_at_utc)))

    c.execute(
        "UPDATE iot_stream_cursor SET last_sequence=? "
        "WHERE mode='simulation' AND environment=? AND node_id=? AND boot_id=? "
        "  AND stream=?",
        (message.sequence, environment, message.node_id, message.boot_id,
         message.stream))
    if c.execute('SELECT changes()').fetchone()[0] != 1:
        raise IngressRejected('sequence_rejected', 'cursor advancement failed')


def _consume(*, lease, environment, principal, raw):
    """Run one documented ingress attempt inside the caller's managed lease.

    The lease is the existing `ManagedSimulation`. This function acquires the
    transaction, re-reads authority, decides replay, persists atomically and
    commits. It is called on the lease's owning thread only.

    Order matters and is deliberate: carrier type, then principal, then structure,
    and only then transaction authority. A frame of the wrong carrier type never
    reaches the parser, so the exact accepted bytes are provably the exact bytes
    that were validated.
    """
    # B4-D03/F03: the exact-bytes carrier is enforced before anything else.
    if type(raw) is not bytes:
        raise IngressRejected('protocol_or_structure',
                              'ingress requires the exact byte carrier')
    if type(principal) is not SyntheticPrincipal:
        raise IngressRejected('not_authorized', 'trusted synthetic principal required')
    if principal.environment != environment:
        raise IngressRejected('not_authorized', 'principal environment mismatch')

    c = lease._owned_connection()
    if c.in_transaction:
        raise ProvisioningError('no pre-existing transaction at the ingress boundary')

    attempt_id = uuid.uuid4().hex
    # Structural validation happens before any transaction so a malformed frame
    # never opens write authority.
    try:
        message = _parse_trusted(raw, environment)
    except IngressRejected:
        raise

    if message.kind not in INGRESS_KINDS:
        raise IngressRejected('not_applicable', 'kind not accepted at this boundary')

    try:
        c.execute('BEGIN IMMEDIATE')
        validate_extension(c, required=True)
        validate_boundary(c, required=True)
        validate_replay(c, environment=environment)

        # B4-C: authorization strictly before any replay disclosure.
        authority = _load_authority(c, environment=environment,
                                    message=message, principal=principal)
        if message.kind == 'telemetry':
            scopes, scope = _channel_scope(
                c, environment=environment, message=message, authority=authority)
        else:
            scopes, scope = [], _heartbeat_scope(
                c, environment=environment, message=message, authority=authority)

        # B4-D03: capture the trusted receipt instant exactly once, from the
        # reviewed server-owned clock, and only now that the frame is authorized.
        # No caller-supplied timestamp reaches this point.
        received_at_utc = _CLOCK()

        existing = _duplicate_or_conflict(c, environment=environment, message=message)
        if existing is not None:
            event_id, digest, original_received = existing
            if event_id == message.event_id and hmac.compare_digest(
                    str(digest), str(message.content_sha256)):
                # Exact authorized duplicate: return the ORIGINAL immutable
                # receipt. Neither time nor identity is refreshed.
                _attempt(c, attempt_id=attempt_id, environment=environment,
                         disposition='duplicate', reason=None,
                         parsed={
                             'node_id': message.node_id,
                             'session_id': message.session_id,
                             'boot_id': message.boot_id,
                             'stream': message.stream,
                             'sequence': message.sequence,
                             'event_id': message.event_id,
                             'content_sha256': message.content_sha256,
                         },
                         accepted_key={'node_id': message.node_id,
                                       'boot_id': message.boot_id,
                                       'stream': message.stream,
                                       'sequence': message.sequence},
                         received_at_utc=received_at_utc)
                validate_boundary(c, required=True)
                validate_replay(c, environment=environment)
                lease._commit()
                return IngressOutcome(
                    disposition='duplicate', reason='',
                    receipt=DurableReceipt(
                        event_id=event_id, mode='simulation',
                        environment=environment, node_id=message.node_id,
                        boot_id=message.boot_id, stream=message.stream,
                        sequence=message.sequence,
                        content_sha256=str(digest),
                        received_at_utc=str(original_received)),
                    attempt_id=attempt_id)
            # Same key, different identity or digest.
            _attempt(c, attempt_id=attempt_id, environment=environment,
                     disposition='conflict', reason='identity_or_digest_conflict',
                     parsed={'node_id': message.node_id,
                             'session_id': message.session_id,
                             'boot_id': message.boot_id, 'stream': message.stream,
                             'sequence': message.sequence,
                             'event_id': message.event_id,
                             'content_sha256': message.content_sha256},
                     received_at_utc=received_at_utc)
            validate_boundary(c, required=True)
            validate_replay(c, environment=environment)
            lease._commit()
            raise _AuditedRefusal(
                IngressRejected('replay_conflict', 'replay key already accepted'))

        if _event_id_elsewhere(c, environment=environment, message=message):
            _attempt(c, attempt_id=attempt_id, environment=environment,
                     disposition='conflict', reason='event_id_reused_under_other_key',
                     parsed={'node_id': message.node_id,
                             'session_id': message.session_id,
                             'boot_id': message.boot_id, 'stream': message.stream,
                             'sequence': message.sequence,
                             'event_id': message.event_id,
                             'content_sha256': message.content_sha256},
                     received_at_utc=received_at_utc)
            validate_boundary(c, required=True)
            validate_replay(c, environment=environment)
            lease._commit()
            raise _AuditedRefusal(
                IngressRejected('replay_conflict', 'event id bound to another key'))

        cursor = _cursor(c, environment=environment, message=message)
        if message.sequence == MAX_SAFE and cursor == MAX_SAFE:
            raise IngressRejected('sequence_rejected', 'sequence exhausted')
        if cursor is not None and message.sequence <= cursor:
            _attempt(c, attempt_id=attempt_id, environment=environment,
                     disposition='out_of_order', reason='at_or_below_cursor',
                     parsed={'node_id': message.node_id,
                             'session_id': message.session_id,
                             'boot_id': message.boot_id, 'stream': message.stream,
                             'sequence': message.sequence,
                             'event_id': message.event_id,
                             'content_sha256': message.content_sha256},
                     received_at_utc=received_at_utc)
            validate_boundary(c, required=True)
            validate_replay(c, environment=environment)
            lease._commit()
            raise _AuditedRefusal(
                IngressRejected('sequence_rejected', 'sequence at or below cursor'))

        gap_recorded = False
        if cursor is None:
            # B4-D01: first sequence may be anywhere in [0, MAX_SAFE]; anything
            # above zero records the missing interval starting at zero.
            if message.sequence > 0:
                _write_gap(c, environment=environment, message=message,
                           first_missing=0, last_missing=message.sequence - 1,
                           at=received_at_utc)
                gap_recorded = True
        elif message.sequence > cursor + 1:
            _write_gap(c, environment=environment, message=message,
                       first_missing=cursor + 1, last_missing=message.sequence - 1,
                       at=received_at_utc)
            gap_recorded = True

        _persist_event(c, environment=environment, message=message, raw=raw,
                       authority=authority, scope=scope,
                       received_at_utc=received_at_utc, scopes=scopes)

        _attempt(c, attempt_id=attempt_id, environment=environment,
                 disposition='accepted', reason=None,
                 parsed={'node_id': message.node_id,
                         'session_id': message.session_id,
                         'boot_id': message.boot_id, 'stream': message.stream,
                         'sequence': message.sequence,
                         'event_id': message.event_id,
                         'content_sha256': message.content_sha256},
                 accepted_key={'node_id': message.node_id,
                               'boot_id': message.boot_id,
                               'stream': message.stream,
                               'sequence': message.sequence},
                 received_at_utc=received_at_utc)

        validate_boundary(c, required=True)
        validate_replay(c, environment=environment)
        # Durable receipt exists only now that the commit succeeded.
        lease._commit()
        return IngressOutcome(
            disposition='accepted', reason='',
            receipt=DurableReceipt(
                event_id=message.event_id, mode='simulation',
                environment=environment, node_id=message.node_id,
                boot_id=message.boot_id, stream=message.stream,
                sequence=message.sequence,
                content_sha256=message.content_sha256,
                received_at_utc=_iso(received_at_utc)),
            attempt_id=attempt_id, gap_recorded=gap_recorded)
    except _AuditedRefusal as audited:
        # The attempt row was committed deliberately; the transaction is already
        # settled, so there is nothing to roll back.
        if c.in_transaction:
            lease._rollback()
        raise audited.rejected from None
    except BaseException:
        if c.in_transaction:
            lease._rollback()
        raise


class IngressSession:
    """One trusted in-process ingress session over an existing managed lease.

    Deliberately small: exact raw bytes plus a trusted synthetic principal in, a
    bounded outcome out. No SQL, no callbacks, no caller-chosen dispatch.

    Refusals do NOT propagate as exceptions across the lease boundary. The managed
    lease intentionally fails closed when any exception escapes its block, leaving
    an active/uncertain marker that requires reviewed recovery. A business refusal
    is therefore reported as an outcome so that a rejected frame leaves the lease
    cleanly published and the runtime restartable.
    """

    def __init__(self, *, lease, environment: str):
        if not isinstance(environment, str) or not environment:
            raise ProvisioningError('environment required')
        self._lease = lease
        self._environment = environment

    def accept(self, raw: bytes, *, principal: SyntheticPrincipal) -> IngressOutcome:
        """Accept one exact byte frame from the trusted synthetic principal.

        There is deliberately no receipt-time parameter: receipt time is
        server-owned and is read from the reviewed clock seam inside the
        transaction.
        """
        try:
            return _consume(lease=self._lease, environment=self._environment,
                            principal=principal, raw=raw)
        except IngressRejected as rejected:
            # Bounded, non-enumerating refusal with no durable side effect on
            # accepted history and no exception crossing the lease boundary.
            return IngressOutcome(disposition='rejected', reason=rejected.reason,
                                  receipt=None, attempt_id='',
                                  gap_recorded=False)
