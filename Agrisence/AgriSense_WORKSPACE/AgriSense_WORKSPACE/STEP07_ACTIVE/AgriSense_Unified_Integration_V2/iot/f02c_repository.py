"""F02-C evidence reads and projection writes inside a managed transaction.

Every function here takes a connection the caller already owns through
``ManagedSimulation``. Nothing opens a path, nothing starts its own transaction, and
nothing writes outside ``f02c_*`` tables.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from iot.f02c_contracts import MeasurementCandidate, parse_instant

MODE = 'simulation'


@dataclass(frozen=True)
class NodeAuthority:
    node_id: str
    tenant_id: str
    active: bool
    session_id: str | None
    boot_id: str | None
    binding_revision: int | None


@dataclass(frozen=True)
class ChannelSubject:
    channel_id: str
    tenant_id: str
    farm_key: str
    plot_key: str
    measurement_type: str | None
    binding_revision: int
    authority_active: bool


class EvidenceError(RuntimeError):
    """Durable evidence is inconsistent with the accepted contracts."""


def _iso(value) -> str:
    from iot.f02_ingest import _iso as ingest_iso
    return ingest_iso(value)


# --------------------------------------------------------------------------- #
# Authority (read-only; the worker never creates or alters authority)
#
# C01: authority is not a node-wide fact. Evidence is eligible only while the
# session, boot, credential version and binding revision that *produced* it are
# still the current ones. A receipt from a superseded session is retained history,
# never proof that a new session is live.
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class NodeAuthority:
    node_id: str
    tenant_id: str
    lifecycle: str
    node_role: str
    deployment_active: bool
    tenant_active: bool
    enrolled: bool
    # Present only when a currently active session exists. ``session_id is None``
    # means "enrolled but not currently live", which is a legitimate state and is
    # explicitly *not* a permissive predicate.
    session_id: str | None
    boot_id: str | None
    credential_version: int | None
    binding_revision: int | None
    session_active: bool
    boot_active: bool
    credential_active: bool
    binding_active: bool
    # Heartbeat eligibility needs an applicable node grant. Absent grant -> False.
    heartbeat_grant_active: bool

    @property
    def eligible_for_evidence(self) -> bool:
        """True only when the *whole* current chain is active.

        Every conjunct must hold. There is no "absence means permissive" branch.
        """
        return (self.deployment_active and self.tenant_active and self.enrolled
                and self.session_active and self.boot_active
                and self.credential_active and self.binding_active)


@dataclass(frozen=True)
class ChannelSubject:
    channel_id: str
    tenant_id: str
    farm_key: str
    plot_key: str
    plot_status: str
    measurement_type: str | None
    binding_revision: int
    revision_status: str
    grant_status: str | None

    @property
    def eligible(self) -> bool:
        """Current eligibility for a channel to be presented as present truth.

        Requires an enabled channel revision, an active grant, and an active plot.
        A suspended channel or retired plot is not "freshly unavailable"; it simply
        is not a current subject.
        """
        return (self.revision_status == 'enabled' and self.grant_status == 'active'
                and self.plot_status == 'active')


class EvidenceError(RuntimeError):
    """Durable evidence is inconsistent with the accepted contracts."""


def _iso(value) -> str:
    from iot.f02_ingest import _iso as ingest_iso
    return ingest_iso(value)


_AUTHORITY_SQL = """
SELECT n.node_id, n.tenant_id, n.lifecycle, n.node_role,
       d.status, t.status,
       s.session_id, s.boot_id, s.credential_version, s.binding_revision,
       s.state, b.state, cr.status, br.status,
       (SELECT status FROM iot_node_grant g
         WHERE g.mode=n.mode AND g.environment=n.environment
           AND g.node_id=n.node_id AND g.grant_kind='heartbeat_node'
           AND g.binding_revision = s.binding_revision)
FROM iot_node n
JOIN iot_deployment d
  ON d.mode = n.mode AND d.environment = n.environment
JOIN iot_tenant t
  ON t.mode = n.mode AND t.environment = n.environment AND t.tenant_id = n.tenant_id
LEFT JOIN iot_session s
  ON s.mode = n.mode AND s.environment = n.environment AND s.node_id = n.node_id
 AND s.state = 'active'
LEFT JOIN iot_boot b
  ON b.mode = s.mode AND b.environment = s.environment AND b.node_id = s.node_id
 AND b.boot_id = s.boot_id
LEFT JOIN iot_credential_ref cr
  ON cr.mode = s.mode AND cr.environment = s.environment AND cr.node_id = s.node_id
 AND cr.credential_version = s.credential_version
LEFT JOIN iot_binding_revision br
  ON br.mode = s.mode AND br.environment = s.environment AND br.node_id = s.node_id
 AND br.binding_revision = s.binding_revision
WHERE n.mode = ? AND n.environment = ? AND n.node_id = ?
"""


def node_authority(conn: sqlite3.Connection, *, environment: str,
                   node_id: str) -> NodeAuthority:
    """Read the complete current authority chain for one node.

    Every element is measured, never assumed. A missing session leaves the session
    fields ``None`` and every session-derived conjunct False, so an enrolled but
    silent node cannot produce ONLINE merely because it exists.
    """
    rows = conn.execute(_AUTHORITY_SQL, (MODE, environment, node_id)).fetchall()
    if len(rows) != 1:
        raise EvidenceError('authority projection is not single-valued')
    (_node, tenant_id, lifecycle, node_role, d_status, t_status,
     session_id, boot_id, cred_version, revision,
     s_state, b_state, cr_status, br_status, hb_grant) = rows[0]

    has_session = session_id is not None
    return NodeAuthority(
        node_id=node_id, tenant_id=tenant_id,
        lifecycle=lifecycle, node_role=node_role,
        deployment_active=(d_status == 'active'),
        tenant_active=(t_status == 'active'),
        enrolled=(lifecycle == 'active'),
        session_id=session_id, boot_id=boot_id,
        credential_version=cred_version, binding_revision=revision,
        session_active=has_session and s_state == 'active',
        boot_active=has_session and b_state == 'active',
        credential_active=has_session and cr_status == 'active',
        binding_active=has_session and br_status == 'active',
        heartbeat_grant_active=(hb_grant == 'active'),
    )


# --------------------------------------------------------------------------- #
# Node liveness evidence (C01)
# --------------------------------------------------------------------------- #

def eligible_node_liveness_evidence(conn: sqlite3.Connection, *, environment: str,
                                    node_id: str, authority: NodeAuthority,
                                    stream: str) -> dict | None:
    """Newest accepted receipt that is eligible under the *current* chain.

    An accepted event is admissible only when the session, boot, credential version
    and binding revision recorded on that very event still match the current ones.
    ``iot_event`` carries all four, so this is a direct comparison rather than a
    reconstruction from timestamps or sequence numbers.

    The stream's own authority requirement is applied too: telemetry needs the
    binding chain, heartbeat additionally needs an applicable node grant.
    """
    if not authority.eligible_for_evidence:
        return None
    if stream == 'heartbeat' and not authority.heartbeat_grant_active:
        return None
    # R3/C: a telemetry event is admissible only while the authority that admitted it
    # still holds. The session/boot/credential/binding match below is necessary but not
    # sufficient: the frozen B4 ingress also required the channel itself to be enabled,
    # to carry an active ``telemetry_channel`` grant, and to sit on an active plot. An
    # older accepted telemetry event must not keep establishing current liveness after
    # the grant behind it was withdrawn.
    rows = conn.execute(
        "SELECT received_at_utc, event_id, boot_id, stream, sequence, session_id, "
        "       credential_version, binding_revision "
        "FROM iot_event "
        "WHERE mode=? AND environment=? AND node_id=? AND stream=? "
        "  AND session_id=? AND boot_id=? AND credential_version=? "
        "  AND binding_revision=? AND disposition='accepted'",
        (MODE, environment, node_id, stream, authority.session_id,
         authority.boot_id, authority.credential_version,
         authority.binding_revision)).fetchall()
    if not rows:
        return None
    # F02-C R4/A01: per-event authority, not subject-level authority.
    #
    # R3/C resolved "is some channel under this node currently granted" once, for the
    # whole node, and then selected the newest receipt from a pool that carried no
    # channel identity at all. Two consequences made the answer wrong:
    #
    #   1. An unrelated channel that is still granted satisfied the gate for every
    #      candidate, so a telemetry stream whose only observation came from a channel
    #      whose grant was withdrawn continued to establish liveness.
    #   2. Because selection happened after the gate, the newest receipt could be one
    #      whose *own* originating channel was no longer authorized, while an older,
    #      still-authorized receipt existed.
    #
    # The fix resolves each candidate's own originating observations and asks the
    # frozen B4 ingress predicate about those channels, before any selection. An event
    # is eligible only when at least one of its own observations still satisfies the
    # ingress channel-authority predicate.
    if stream == 'telemetry':
        rows = [r for r in rows if _event_telemetry_authority(
            conn, environment=environment, node_id=node_id, event=r)]
        if not rows:
            return None
    # Parsed comparison only: accepted receipt text is not fixed width.
    best = max(rows, key=lambda r: (parse_instant(r[0]), r[2], r[3], r[4]))
    return {'received_at_utc': best[0], 'event_id': best[1], 'boot_id': best[2],
            'stream': best[3], 'sequence': best[4], 'session_id': best[5],
            'credential_version': best[6], 'binding_revision': best[7]}


def _event_telemetry_authority(conn: sqlite3.Connection, *, environment: str,
                               node_id: str, event) -> bool:
    """Does this telemetry event still hold the channel authority that admitted it?

    ``event`` is a row of ``(received_at_utc, event_id, boot_id, stream, sequence,
    session_id, credential_version, binding_revision)``. The originating observations
    are the immutable ``iot_observation`` rows keyed by that event identity
    ``(mode, environment, node_id, boot_id, stream, sequence)`` -- the event id is not
    repeated on the observation, so the key tuple is the exact link.

    Multi-observation rule: an event may carry several channel readings in one frame.
    The frame is admissible while **at least one** of its own observations still
    satisfies the B4 ingress predicate. It is not admissible merely because some
    *other* channel on the node is granted -- that was the R3/C defect -- and it is not
    refused when a co-reported channel has been withdrawn, because the frozen ingress
    admitted the frame on the strength of each reading separately.

    The predicate is copied from ``f02_ingest._channel_scope`` (frozen B4): channel
    enabled, an active ``telemetry_channel`` grant on the same binding revision, and an
    active plot in the channel's own tenant/farm/plot scope. It is applied per
    originating channel, so the resource scope stays channel-scoped.
    """
    observations = conn.execute(
        "SELECT o.channel_id, o.tenant_id, o.farm_key, o.plot_key "
        "FROM iot_observation o "
        "WHERE o.mode=? AND o.environment=? AND o.node_id=? AND o.boot_id=? "
        "  AND o.stream=? AND o.sequence=?",
        (MODE, environment, node_id, event[2], event[3], event[4])).fetchall()
    if not observations:
        # A telemetry event with no observation carries no telemetry authority to
        # resolve. It cannot establish liveness on the strength of the node alone.
        return False
    for channel_id, tenant_id, farm_key, plot_key in observations:
        gates = conn.execute(
            "SELECT COUNT(*) FROM iot_channel_revision ch "
            "JOIN iot_channel_grant g ON (g.mode,g.environment,g.node_id,"
            "     g.binding_revision,g.channel_id,g.grant_kind)=(ch.mode,ch.environment,"
            "     ch.node_id,ch.binding_revision,ch.channel_id,'telemetry_channel') "
            "JOIN iot_plot p ON p.mode=ch.mode AND p.environment=ch.environment "
            "  AND p.tenant_id=ch.tenant_id AND p.farm_key=ch.farm_key "
            "  AND p.plot_key=ch.plot_key "
            "WHERE ch.mode=? AND ch.environment=? AND ch.node_id=? "
            "  AND ch.binding_revision=? AND ch.channel_id=? "
            "  AND ch.tenant_id=? AND ch.farm_key=? AND ch.plot_key=? "
            "  AND ch.status='enabled' AND g.status='active' AND p.status='active'",
            (MODE, environment, node_id, event[7], channel_id,
             tenant_id, farm_key, plot_key)).fetchone()
        if gates and gates[0] > 0:
            return True
    return False


LIVENESS_STREAMS = ('telemetry', 'heartbeat')


@dataclass(frozen=True)
class ProjectionOrigin:
    """The authority an existing projection row was actually produced under.

    R03. Read back from the *originating* ``iot_event`` rather than from the row's
    denormalised copies, so a projection cannot be re-scoped by editing a display
    column. ``None`` fields mean "no originating evidence to compare", which is not
    the same as "current".
    """
    found: bool
    event_id: str | None
    session_id: str | None
    boot_id: str | None
    credential_version: int | None
    binding_revision: int | None
    tenant_id: str | None
    farm_key: str | None
    plot_key: str | None
    stream: str | None


def projection_origin(conn: sqlite3.Connection, *, environment: str, node_id: str,
                      event_id: str | None) -> ProjectionOrigin:
    """Resolve the originating event of a stored projection selection."""
    empty = ProjectionOrigin(False, event_id, None, None, None, None, None, None,
                             None, None)
    if not event_id:
        return empty
    row = conn.execute(
        "SELECT event_id, session_id, boot_id, credential_version, "
        "       binding_revision, tenant_id, farm_key, plot_key, stream "
        "FROM iot_event WHERE mode=? AND environment=? AND node_id=? AND event_id=?",
        (MODE, environment, node_id, event_id)).fetchone()
    if row is None:
        return empty
    return ProjectionOrigin(True, *row)


def select_liveness_evidence(conn: sqlite3.Connection, *, environment: str,
                             node_id: str, authority: NodeAuthority) -> dict | None:
    """Latest eligible receipt across *both* liveness streams.

    R01 correction. The previous worker asked for telemetry first and only consulted
    heartbeat when telemetry was entirely absent, so an older telemetry receipt could
    suppress a newer heartbeat indefinitely. Both streams are now resolved
    independently and compared.

    Ordering is by parsed ``received_at_utc`` only. ``sequence`` is a per-boot counter
    and is never used to imply chronology, least of all across two streams. Ties on the
    receipt instant are broken deterministically by content that does not encode time:
    the stream name, then the event's own identity. That keeps the result independent of
    SQLite row order and of which stream happened to be queried first.

    Message-kind authority is applied per candidate before selection: a stream whose
    current grant is withdrawn contributes nothing, so it can neither be selected nor
    win a tie. This is authority applied *before* selection, not a filter applied to a
    winner chosen without it.
    """
    if not authority.eligible_for_evidence:
        return None
    candidates = []
    for stream in LIVENESS_STREAMS:
        if stream == 'heartbeat' and not authority.heartbeat_grant_active:
            continue
        evidence = eligible_node_liveness_evidence(
            conn, environment=environment, node_id=node_id,
            authority=authority, stream=stream)
        if evidence is not None:
            candidates.append(evidence)
    if not candidates:
        return None
    # Deterministic, order-independent maximum. max() would otherwise depend on the
    # scan order for exact ties.
    return max(candidates,
               key=lambda e: (parse_instant(e['received_at_utc']),
                              e['stream'], e['event_id']))


def latest_accepted_receipt(conn: sqlite3.Connection, *, environment: str,
                            node_id: str,
                            authority: NodeAuthority | None = None):
    """Backwards-compatible wrapper returning ``(receipt, event_id)``.

    Without an authority it reports *any* accepted receipt, which is history, not
    eligibility. Callers that decide liveness must pass the authority.
    """
    if authority is not None:
        best = None
        for stream in ('telemetry', 'heartbeat'):
            item = eligible_node_liveness_evidence(
                conn, environment=environment, node_id=node_id,
                authority=authority, stream=stream)
            if item is None:
                continue
            if best is None or parse_instant(item['received_at_utc']) > parse_instant(
                    best['received_at_utc']):
                best = item
        return (best['received_at_utc'], best['event_id']) if best else None
    rows = conn.execute(
        "SELECT received_at_utc, event_id, boot_id, stream, sequence "
        "FROM iot_event WHERE mode=? AND environment=? AND node_id=?", 
        (MODE, environment, node_id)).fetchall()
    if not rows:
        return None
    best = max(rows, key=lambda r: (parse_instant(r[0]), r[2], r[3], r[4]))
    return (best[0], best[1])


def counted_device_claims(conn: sqlite3.Connection, *, environment: str,
                          node_id: str, authority: NodeAuthority) -> dict:
    """Current authoritative device claim, or an explicit invalidated marker.

    A claim belongs to the session that produced it. If that session is no longer
    current, the claim is retained as history but must not be presented as the
    present assertion of a live device.
    """
    rows = conn.execute(
        "SELECT claimed_value, source_boot_id, source_sequence, receipt_timestamp, "
        "       session_id, credential_version "
        "FROM f02c_device_claim WHERE mode=? AND environment=? AND node_id=? "
        "  AND claim_kind='liveness'", (MODE, environment, node_id)).fetchall()
    if not rows:
        return {'authoritative': False, 'claim': None,
                'disposition': 'NO_CLAIM_RECORDED'}
    row = rows[0]
    current = (authority.eligible_for_evidence
               and row[4] == authority.session_id
               and row[5] == authority.credential_version)
    return {
        'authoritative': bool(current),
        'disposition': 'CURRENT' if current else 'INVALIDATED_SUPERSEDED_SESSION',
        'claim': {'claimed_value': row[0], 'source_boot_id': row[1],
                  'source_sequence': row[2], 'receipt_timestamp': row[3],
                  'session_id': row[4], 'credential_version': row[5]},
    }


# --------------------------------------------------------------------------- #
# Channel subjects and current measurement evidence (C01)
# --------------------------------------------------------------------------- #

def channel_subjects(conn: sqlite3.Connection, *, environment: str,
                     node_id: str,
                     authority: NodeAuthority | None = None) -> list[ChannelSubject]:
    """Every channel of the node's single active binding revision.

    Plot status is resolved rather than assumed: a channel whose plot has been
    retired is not a current subject. ``eligible`` then additionally requires an
    enabled revision and an active grant, so suspended, revoked and superseded
    channels are visible as *ineligible* rather than silently absent.
    """
    rows = conn.execute(
        "SELECT cr.channel_id, cr.tenant_id, cr.farm_key, cr.plot_key, "
        "       cr.measurement_type, cr.binding_revision, cr.status, "
        "       p.status, "
        "       (SELECT status FROM iot_channel_grant g "
        "         WHERE g.mode=cr.mode AND g.environment=cr.environment "
        "           AND g.node_id=cr.node_id AND g.binding_revision=cr.binding_revision "
        "           AND g.channel_id=cr.channel_id "
        "           AND g.grant_kind='telemetry_channel') "
        "FROM iot_channel_revision cr "
        "JOIN iot_binding_revision br "
        "  ON br.mode=cr.mode AND br.environment=cr.environment "
        " AND br.node_id=cr.node_id AND br.binding_revision=cr.binding_revision "
        " AND br.status='active' "
        "LEFT JOIN iot_plot p "
        "  ON p.mode=cr.mode AND p.environment=cr.environment "
        " AND p.tenant_id=cr.tenant_id AND p.farm_key=cr.farm_key "
        " AND p.plot_key=cr.plot_key "
        "WHERE cr.mode=? AND cr.environment=? AND cr.node_id=? "
        "ORDER BY cr.channel_id", (MODE, environment, node_id)).fetchall()
    out: list[ChannelSubject] = []
    for (channel_id, tenant_id, farm_key, plot_key, measurement_type,
         revision, revision_status, plot_status, grant_status) in rows:
        out.append(ChannelSubject(
            channel_id=channel_id, tenant_id=tenant_id, farm_key=farm_key,
            plot_key=plot_key, plot_status=plot_status or 'unknown',
            measurement_type=measurement_type, binding_revision=revision,
            revision_status=revision_status, grant_status=grant_status))
    return out


_OBSERVATION_SQL = """
SELECT o.boot_id, o.sequence, o.channel_id, o.received_at_utc, o.observed_at_utc,
       o.normalization_status, o.normalized_value, o.normalized_unit,
       o.measurement_type, o.binding_revision, o.quality, o.verification_status,
       o.calibration_profile_id, o.calibration_profile_version,
       o.tenant_id, o.farm_key, o.plot_key,
       e.event_id, e.session_id, e.credential_version
FROM iot_observation o
JOIN iot_event e
  ON e.mode=o.mode AND e.environment=o.environment AND e.node_id=o.node_id
 AND e.boot_id=o.boot_id AND e.stream=o.stream AND e.sequence=o.sequence
WHERE o.mode=? AND o.environment=? AND o.node_id=? AND o.channel_id=?
  AND o.binding_revision=?
"""


def measurement_candidates(conn: sqlite3.Connection, *, environment: str,
                           node_id: str, channel_id: str,
                           binding_revision: int,
                           authority: NodeAuthority | None = None,
                           subject: ChannelSubject | None = None
                           ) -> list[MeasurementCandidate]:
    """Accepted observations for a channel, with complete originating provenance.

    ``iot_observation`` itself does not record the session or credential version, so
    the originating ``iot_event`` is joined on the accepted event identity
    ``(boot_id, stream, sequence)``. That is the real link, not a reconstruction.

    Iteration order is irrelevant to correctness: every chronology decision is made
    in Python from parsed instants.
    """
    if authority is not None and subject is not None and not subject.eligible:
        # An ineligible channel contributes no current evidence at all. Its history
        # remains in iot_observation untouched.
        return []
    if authority is not None and not authority.eligible_for_evidence:
        return []
    rows = conn.execute(
        _OBSERVATION_SQL + "ORDER BY o.boot_id, o.sequence",
        (MODE, environment, node_id, channel_id, binding_revision)).fetchall()
    out: list[MeasurementCandidate] = []
    for r in rows:
        candidate = MeasurementCandidate(
            boot_id=r[0], sequence=r[1], channel_id=r[2], received_at_utc=r[3],
            observed_at_utc=r[4], normalization_status=r[5], normalized_value=r[6],
            normalized_unit=r[7], measurement_type=r[8], binding_revision=r[9],
            quality=r[10], verification_status=r[11],
            calibration_profile_id=r[12], calibration_profile_version=r[13],
            tenant_id=r[14], farm_key=r[15], plot_key=r[16],
            event_id=r[17], session_id=r[18], credential_version=r[19])
        if authority is not None:
            # Eligibility is per originating event, so a replayed or superseded
            # producer cannot contribute to the current session's verdict.
            if (candidate.session_id != authority.session_id
                    or candidate.credential_version != authority.credential_version
                    or candidate.boot_id != authority.boot_id):
                continue
        out.append(candidate)
    return out


# --------------------------------------------------------------------------- #
# Projection writes
#
# Explicit read-then-decide inside the same BEGIN IMMEDIATE snapshot. Only
# *evidence* ordering blocks a write; state labels are never ordered, so legitimate
# degradation and legitimate recovery both still occur. All instants are compared by
# parsed value, never by SQLite text collation.
# --------------------------------------------------------------------------- #

_LIVENESS_COLS = (
    'tenant_id', 'liveness', 'reason_code', 'last_accepted_receipt_at_utc',
    'last_accepted_event_id', 'session_id', 'boot_id', 'binding_revision',
    'policy_id', 'policy_version',
)
_FRESHNESS_COLS = (
    'tenant_id', 'farm_key', 'plot_key', 'measurement_type', 'freshness',
    'reason_code', 'selected_boot_id', 'selected_sequence', 'selected_event_id',
    'selected_received_at_utc', 'selected_observed_at_utc',
    'selected_normalized_value', 'selected_normalized_unit',
    'selected_binding_revision', 'selected_event_identity', 'selected_quality',
    'selected_verification_status', 'selected_profile_id',
    'selected_profile_version', 'current_available',
    'last_known_observed_at_utc',
    'last_known_normalized_value', 'last_known_normalized_unit',
    'last_known_boot_id', 'last_known_sequence',
    'last_attempt_normalization', 'last_attempt_received_at_utc',
    'policy_id', 'policy_version',
)


def _row(conn, sql, params) -> tuple | None:
    return conn.execute(sql, params).fetchone()


def newer_than(left, right) -> bool:
    """True only when *left* is a strictly newer instant; None orders lowest."""
    if left is None:
        return False
    if right is None:
        return True
    return parse_instant(left) > parse_instant(right)


def decide_liveness_write(conn: sqlite3.Connection, row: dict) -> str:
    cols = ', '.join(_LIVENESS_COLS)
    current = _row(conn, (
        f"SELECT {cols} FROM f02c_node_liveness "
        "WHERE mode=? AND environment=? AND node_id=?"),
        (row['mode'], row['environment'], row['node_id']))
    if current is None:
        return 'insert'
    stored = dict(zip(_LIVENESS_COLS, current))
    if all(row[c] == stored[c] for c in _LIVENESS_COLS):
        return 'skip'
    # Displacement is only meaningful between two present receipts. An incoming row
    # with no eligible receipt is a *withdrawal* — authority lost, session
    # superseded, credential revoked — and must be allowed to clear the stored
    # evidence. Treating "no incoming receipt" as "stale evidence" would leave a
    # superseded session reported ONLINE forever.
    if row['last_accepted_receipt_at_utc'] is not None:
        if newer_than(stored['last_accepted_receipt_at_utc'],
                      row['last_accepted_receipt_at_utc']):
            return 'skip'
    return 'update'


def write_liveness(conn: sqlite3.Connection, row: dict) -> str:
    effect = decide_liveness_write(conn, row)
    if effect == 'insert':
        conn.execute(
            "INSERT INTO f02c_node_liveness "
            "(mode,environment,node_id,tenant_id,liveness,reason_code,"
            " last_accepted_receipt_at_utc,last_accepted_event_id,session_id,"
            " boot_id,binding_revision,policy_id,policy_version,evaluated_at_utc) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (row['mode'], row['environment'], row['node_id'], row['tenant_id'],
             row['liveness'], row['reason_code'],
             row['last_accepted_receipt_at_utc'], row['last_accepted_event_id'],
             row['session_id'], row['boot_id'], row['binding_revision'],
             row['policy_id'], row['policy_version'], row['evaluated_at_utc']))
    elif effect == 'update':
        conn.execute(
            "UPDATE f02c_node_liveness SET tenant_id=?, liveness=?, reason_code=?, "
            " last_accepted_receipt_at_utc=?, last_accepted_event_id=?, "
            " session_id=?, boot_id=?, binding_revision=?, policy_id=?, "
            " policy_version=?, evaluated_at_utc=? "
            "WHERE mode=? AND environment=? AND node_id=?",
            (row['tenant_id'], row['liveness'], row['reason_code'],
             row['last_accepted_receipt_at_utc'], row['last_accepted_event_id'],
             row['session_id'], row['boot_id'], row['binding_revision'],
             row['policy_id'], row['policy_version'], row['evaluated_at_utc'],
             row['mode'], row['environment'], row['node_id']))
    return effect


def decide_freshness_write(conn: sqlite3.Connection, row: dict) -> str:
    cols = ', '.join(_FRESHNESS_COLS)
    cursor = conn.execute(
        f"SELECT {cols} FROM f02c_channel_freshness "
        "WHERE mode=? AND environment=? AND node_id=? AND channel_id=?",
        (row['mode'], row['environment'], row['node_id'], row['channel_id']))
    current = cursor.fetchone()
    if current is None:
        return 'insert'
    stored = dict(zip(_FRESHNESS_COLS, current))
    if all(row[c] == stored[c] for c in _FRESHNESS_COLS):
        return 'skip'
    # Displacement is only meaningful between two present selections. An incoming
    # row with no selection is a *withdrawal* and must be allowed to clear.
    if row['selected_observed_at_utc'] is not None:
        if newer_than(stored['selected_observed_at_utc'],
                      row['selected_observed_at_utc']):
            return 'skip'
        if (stored['selected_observed_at_utc'] == row['selected_observed_at_utc']
                and newer_than(stored['selected_received_at_utc'],
                               row['selected_received_at_utc'])):
            return 'skip'
    return 'update'


def write_freshness(conn: sqlite3.Connection, row: dict) -> str:
    effect = decide_freshness_write(conn, row)
    if effect == 'insert':
        cols = ('mode', 'environment', 'node_id', 'channel_id') + _FRESHNESS_COLS
        conn.execute(
            f"INSERT INTO f02c_channel_freshness ({', '.join(cols)},evaluated_at_utc) "
            f"VALUES ({','.join('?' * (len(cols) + 1))})",
            tuple(row[c] for c in cols) + (row['evaluated_at_utc'],))
    elif effect == 'update':
        assignments = ', '.join(f'{c}=?' for c in _FRESHNESS_COLS)
        conn.execute(
            f"UPDATE f02c_channel_freshness SET {assignments}, evaluated_at_utc=? "
            "WHERE mode=? AND environment=? AND node_id=? AND channel_id=?",
            tuple(row[c] for c in _FRESHNESS_COLS)
            + (row['evaluated_at_utc'], row['mode'], row['environment'],
               row['node_id'], row['channel_id']))
    return effect


def withdraw_channel(conn: sqlite3.Connection, *, environment: str, node_id: str,
                     channel_id: str, reason: str,
                     state: str = 'UNKNOWN') -> int:
    """Make one channel row explicitly non-permissive, keeping its history.

    R02. Used when trusted time itself is inconsistent: the channel cannot be
    presented as currently available, but nothing about the measurement is known to
    be wrong. The selected value stays in its own columns and is re-derived from
    durable evidence when the clock recovers -- this function never edits a source
    timestamp or invents a new receipt.

    ``current_available`` is cleared and the disposition is recorded. ``last_known_*``
    is untouched precisely so historical context survives.
    """
    if state not in ('UNKNOWN', 'UNAVAILABLE'):
        raise ValueError('withdrawal state must be UNKNOWN or UNAVAILABLE')
    # The *current* selection columns are cleared, because a withdrawn channel must
    # not carry a value that a reader could present as current. ``last_known_*`` is
    # deliberately untouched: that is the historical record, and it is what makes a
    # legitimate recovery possible once authority or time is trustworthy again.
    cursor = conn.execute(
        "UPDATE f02c_channel_freshness SET freshness=?, reason_code=?, "
        " current_available=0, "
        " selected_event_id=NULL, selected_observed_at_utc=NULL, "
        " selected_received_at_utc=NULL, selected_normalized_value=NULL, "
        " selected_normalized_unit=NULL, selected_boot_id=NULL, "
        " selected_sequence=NULL, selected_binding_revision=NULL, "
        " selected_event_identity=NULL, selected_quality=NULL, "
        " selected_verification_status=NULL, selected_profile_id=NULL, "
        " selected_profile_version=NULL "
        "WHERE mode=? AND environment=? AND node_id=? AND channel_id=? "
        "  AND NOT (freshness=? AND reason_code=?)",
        (state, reason, MODE, environment, node_id, channel_id, state, reason))
    return cursor.rowcount


def withdraw_absent_subjects(conn: sqlite3.Connection, *, environment: str,
                             node_id: str, present_channels: list[str]) -> int:
    """Withdraw projection rows for channels that are no longer current subjects.

    A row materialised while a channel was eligible is not proof of present
    eligibility. A channel that disappeared from the active inventory — disabled,
    removed, revoked or superseded — must not keep presenting a current value.
    Rows are *withdrawn in place*, never deleted, so history is preserved.
    """
    rows = conn.execute(
        "SELECT channel_id, freshness FROM f02c_channel_freshness "
        "WHERE mode=? AND environment=? AND node_id=?",
        (MODE, environment, node_id)).fetchall()
    withdrawn = 0
    keep = set(present_channels)
    for channel_id, freshness in rows:
        if channel_id in keep:
            continue
        if freshness == 'UNAVAILABLE':
            continue
        conn.execute(
            "UPDATE f02c_channel_freshness SET freshness='UNAVAILABLE', "
            " reason_code='SUBJECT_NO_LONGER_CURRENT', "
            " selected_boot_id=NULL, selected_sequence=NULL, selected_event_id=NULL, "
            " selected_received_at_utc=NULL, selected_observed_at_utc=NULL, "
            " selected_normalized_value=NULL, selected_normalized_unit=NULL, "
            " selected_binding_revision=NULL "
            "WHERE mode=? AND environment=? AND node_id=? AND channel_id=?",
            (MODE, environment, node_id, channel_id))
        withdrawn += 1
    return withdrawn


def write_claim(conn: sqlite3.Connection, row: dict) -> str:
    current = _row(conn, (
        "SELECT receipt_timestamp, claimed_value FROM f02c_device_claim "
        "WHERE mode=? AND environment=? AND node_id=? AND claim_kind='liveness' "
        "  AND channel_id=''"),
        (row['mode'], row['environment'], row['node_id']))
    if current is None:
        conn.execute(
            "INSERT INTO f02c_device_claim "
            "(mode,environment,node_id,claim_kind,channel_id,claimed_value,authority,"
            " source_boot_id,source_sequence,source_timestamp,receipt_timestamp,"
            " session_id,credential_version) "
            "VALUES (?,?,?,'liveness','',?,'device_claim',?,?,?,?,?,?)",
            (row['mode'], row['environment'], row['node_id'], row['claimed_value'],
             row['source_boot_id'], row['source_sequence'], row['source_timestamp'],
             row['receipt_timestamp'], row['session_id'],
             row['credential_version']))
        return 'insert'
    if current[1] == row['claimed_value'] and newer_than(
            current[0], row['receipt_timestamp']):
        return 'skip'
    if row['receipt_timestamp'] == current[0] and current[1] == row['claimed_value']:
        return 'skip'
    conn.execute(
        "UPDATE f02c_device_claim SET claimed_value=?, source_boot_id=?, "
        " source_sequence=?, source_timestamp=?, receipt_timestamp=?, "
        " session_id=?, credential_version=? "
        "WHERE mode=? AND environment=? AND node_id=? AND claim_kind='liveness'",
        (row['claimed_value'], row['source_boot_id'], row['source_sequence'],
         row['source_timestamp'], row['receipt_timestamp'], row['session_id'],
         row['credential_version'], row['mode'], row['environment'],
         row['node_id']))
    return 'update'


def read_clock_high_water(conn: sqlite3.Connection) -> str | None:
    row = _row(conn, "SELECT clock_high_water_utc FROM f02c_projection_meta "
                     "WHERE component='f02c_projection'", ())
    return row[0] if row else None


def advance_clock_high_water(conn: sqlite3.Connection, instant: str) -> None:
    """Monotone high-water. Never moves backwards, so anomaly detection survives."""
    conn.execute(
        "UPDATE f02c_projection_meta SET clock_high_water_utc=? "
        "WHERE component='f02c_projection' "
        "  AND (clock_high_water_utc IS NULL OR clock_high_water_utc < ?)",
        (instant, instant))


def write_cycle(conn: sqlite3.Connection, row: dict) -> None:
    conn.execute(
        "INSERT INTO f02c_evaluation_cycle "
        "(cycle_id,mode,environment,started_at_utc,finished_at_utc,outcome,reason_code,"
        " nodes_evaluated,channels_evaluated,clock_regressed,policy_id,policy_version) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (row['cycle_id'], MODE, row['environment'], row['started_at_utc'],
         row.get('finished_at_utc'), row['outcome'], row.get('reason_code'),
         row.get('nodes_evaluated', 0), row.get('channels_evaluated', 0),
         row.get('clock_regressed', 0), row.get('policy_id'),
         row.get('policy_version')))
