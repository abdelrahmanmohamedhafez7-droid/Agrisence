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
# --------------------------------------------------------------------------- #

_AUTHORITY_SQL = """
SELECT n.node_id, n.tenant_id, n.lifecycle, t.status, d.status,
       s.session_id, s.boot_id, s.state, s.binding_revision,
       b.state, cr.status, br.status, n.node_role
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
    """Read the current authority chain for one node.

    A node is *active* only when the whole accepted chain is active: deployment,
    tenant, node lifecycle, an active boot, an active credential reference, an
    active binding revision, and (when a session row exists) an active session.
    Absent session rows are tolerated here because a node may be enrolled and
    silent; the session merely contributes identity when present.
    """
    rows = conn.execute(_AUTHORITY_SQL, (MODE, environment, node_id)).fetchall()
    if len(rows) != 1:
        raise EvidenceError('authority projection is not single-valued')
    (_node, tenant_id, lifecycle, t_status, d_status, session_id, boot_id,
     s_state, s_revision, b_state, cr_status, br_status, node_role) = rows[0]
    chain_ok = (lifecycle == 'active' and t_status == 'active'
                and d_status == 'active')
    if session_id is not None:
        chain_ok = chain_ok and (s_state, b_state, cr_status, br_status) == (
            'active', 'active', 'active', 'active')
    return NodeAuthority(node_id=node_id, tenant_id=tenant_id, active=bool(chain_ok),
                         session_id=session_id if chain_ok else None,
                         boot_id=boot_id if chain_ok else None,
                         binding_revision=(s_revision if chain_ok else None))


def channel_subjects(conn: sqlite3.Connection, *, environment: str,
                     node_id: str) -> list[ChannelSubject]:
    """Current channel subjects at the node's single active binding revision.

    ``iot_channel`` carries only channel identity; the binding-scoped truth lives in
    ``iot_channel_revision``. Only the revision named by the *active*
    ``iot_binding_revision`` row is a current subject, so superseding a binding
    revokes present eligibility without deleting any history.
    """
    rows = conn.execute(
        "SELECT cr.channel_id, cr.tenant_id, cr.farm_key, cr.plot_key, "
        "       cr.measurement_type, cr.binding_revision, "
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
        "WHERE cr.mode=? AND cr.environment=? AND cr.node_id=? "
        "  AND cr.status='enabled' "
        "ORDER BY cr.channel_id", (MODE, environment, node_id)).fetchall()
    out: list[ChannelSubject] = []
    for (channel_id, tenant_id, farm_key, plot_key, measurement_type,
         revision, grant_status) in rows:
        out.append(ChannelSubject(
            channel_id=channel_id, tenant_id=tenant_id, farm_key=farm_key,
            plot_key=plot_key, measurement_type=measurement_type,
            binding_revision=revision,
            authority_active=(grant_status == 'active')))
    return out


# --------------------------------------------------------------------------- #
# Evidence reads
# --------------------------------------------------------------------------- #

def latest_accepted_receipt(conn: sqlite3.Connection, *, environment: str,
                            node_id: str) -> tuple[str, str] | None:
    """Newest accepted receipt instant and its event identity.

    Ordering is by the trusted receipt instant, then by the accepted event identity
    so equal instants stay deterministic. ``received_at_utc`` comes only from the
    frozen B4 ingest; this function never derives a receipt time.
    """
    rows = conn.execute(
        "SELECT received_at_utc, event_id, boot_id, stream, sequence "
        "FROM iot_event WHERE mode=? AND environment=? AND node_id=?",
        (MODE, environment, node_id)).fetchall()
    if not rows:
        return None
    # Instants are ranked by parsed value: receipt text is variable width, so an
    # ORDER BY on it would rank 00.5s as older than 00s.
    best = max(rows, key=lambda r: (parse_instant(r[0]), r[2], r[3], r[4]))
    return (best[0], best[1])


def measurement_candidates(conn: sqlite3.Connection, *, environment: str,
                           node_id: str, channel_id: str,
                           binding_revision: int) -> list[MeasurementCandidate]:
    """Accepted observations for a channel at the current binding revision."""
    rows = conn.execute(
        "SELECT boot_id, sequence, channel_id, received_at_utc, observed_at_utc, "
        "       normalization_status, normalized_value, normalized_unit, "
        "       measurement_type, binding_revision "
        "FROM iot_observation "
        "WHERE mode=? AND environment=? AND node_id=? AND channel_id=? "
        "  AND binding_revision=? "
        # Iteration order only. Every chronology decision is made in Python from
        # parsed instants by project_freshness/_source_order, never here.
        "ORDER BY boot_id, sequence",
        (MODE, environment, node_id, channel_id, binding_revision)).fetchall()
    return [MeasurementCandidate(
        boot_id=r[0], sequence=r[1], channel_id=r[2], received_at_utc=r[3],
        observed_at_utc=r[4], normalization_status=r[5], normalized_value=r[6],
        normalized_unit=r[7], measurement_type=r[8],
        binding_revision=r[9]) for r in rows]


def latest_device_claim(conn: sqlite3.Connection, *, environment: str,
                        node_id: str) -> tuple[str, str, str] | None:
    """Newest device-claimed liveness. A claim, never a verdict."""
    rows = conn.execute(
        "SELECT status, received_at_utc, boot_id || ':' || CAST(sequence AS TEXT) "
        "FROM iot_heartbeat WHERE mode=? AND environment=? AND node_id=?",
        (MODE, environment, node_id)).fetchall()
    if not rows:
        return None
    return max(rows, key=lambda r: parse_instant(r[1]))


# --------------------------------------------------------------------------- #
# Projection writes
#
# Every write uses explicit read-then-decide inside the same BEGIN IMMEDIATE
# snapshot, rather than a SQL ON CONFLICT ... WHERE guard. The predicate is the
# reviewed one and it is legible:
#
#   * evidence identity and policy identity unchanged  -> no rewrite;
#   * stored receipt strictly newer than incoming      -> not displaced;
#   * otherwise                                        -> write.
#
# Only *evidence* ordering blocks a write. State labels are never ordered, so
# legitimate degradation from elapsed time and legitimate recovery after a clock
# correction both still occur. Instants are compared by parsed value via
# ``newer_than``; SQLite text collation is never used for that decision.
# --------------------------------------------------------------------------- #

def _row(conn, sql, params) -> tuple | None:
    return conn.execute(sql, params).fetchone()


_LIVENESS_COLS = (
    'tenant_id', 'liveness', 'reason_code', 'last_accepted_receipt_at_utc',
    'last_accepted_event_id', 'session_id', 'boot_id', 'binding_revision',
    'policy_id', 'policy_version',
)


def decide_liveness_write(conn: sqlite3.Connection, row: dict) -> str:
    """Return the enabled effect: ``insert``, ``update`` or ``skip``."""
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
    # A stale worker in another process may hold older evidence; never let it
    # displace a strictly newer receipt.
    if newer_than(stored['last_accepted_receipt_at_utc'],
                  row['last_accepted_receipt_at_utc']):
        return 'skip'
    return 'update'


def newer_than(left, right) -> bool:
    """True only when *left* is a strictly newer instant; None orders lowest."""
    if left is None:
        return False
    if right is None:
        return True
    return parse_instant(left) > parse_instant(right)


def write_liveness(conn: sqlite3.Connection, row: dict) -> str:
    effect = decide_liveness_write(conn, row)
    params = (row['mode'], row['environment'], row['node_id'], row['tenant_id'],
              row['liveness'], row['reason_code'],
              row['last_accepted_receipt_at_utc'], row['last_accepted_event_id'],
              row['session_id'], row['boot_id'], row['binding_revision'],
              row['policy_id'], row['policy_version'], row['evaluated_at_utc'])
    if effect == 'insert':
        conn.execute(
            "INSERT INTO f02c_node_liveness "
            "(mode,environment,node_id,tenant_id,liveness,reason_code,"
            " last_accepted_receipt_at_utc,last_accepted_event_id,session_id,"
            " boot_id,binding_revision,policy_id,policy_version,evaluated_at_utc) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", params)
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


_FRESHNESS_COLS = (
    'tenant_id', 'farm_key', 'plot_key', 'measurement_type', 'freshness',
    'reason_code', 'selected_boot_id', 'selected_sequence', 'selected_event_id',
    'selected_received_at_utc', 'selected_observed_at_utc',
    'selected_normalized_value', 'selected_normalized_unit',
    'selected_binding_revision', 'last_known_observed_at_utc',
    'last_known_normalized_value', 'last_known_normalized_unit',
    'last_attempt_normalization', 'last_attempt_received_at_utc',
    'policy_id', 'policy_version',
)


def decide_freshness_write(conn: sqlite3.Connection, row: dict) -> str:
    cols = ', '.join(_FRESHNESS_COLS)
    cursor = conn.execute(
        f"SELECT {cols} FROM f02c_channel_freshness "
        "WHERE mode=? AND environment=? AND node_id=? AND channel_id=?",
        (row['mode'], row['environment'], row['node_id'], row['channel_id']))
    current = cursor.fetchone()
    if current is None:
        return 'insert'
    # Named lookup: positional indices silently drift if the column order changes,
    # and the columns here mix instants with opaque event identities.
    stored = dict(zip(_FRESHNESS_COLS, current))
    if all(row[c] == stored[c] for c in _FRESHNESS_COLS):
        return 'skip'
    # Displacement is only meaningful between two present selections. An incoming
    # row with no selection is a *withdrawal* — authority lost, grant revoked, or
    # the only eligible evidence became raw-only — and must be allowed to clear the
    # stored value. Treating "no incoming selection" as "stale evidence" would
    # freeze a channel FRESH forever once any value had been seen.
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


def write_claim(conn: sqlite3.Connection, row: dict) -> str:
    current = _row(conn, (
        "SELECT receipt_timestamp FROM f02c_device_claim WHERE mode=? AND "
        "environment=? AND node_id=? AND claim_kind=? AND channel_id IS ?"),
        (row['mode'], row['environment'], row['node_id'], row['claim_kind'],
         row['channel_id']))
    if current is None:
        effect = 'insert'
        conn.execute(
            "INSERT INTO f02c_device_claim "
            "(mode,environment,node_id,claim_kind,channel_id,claimed_value,authority,"
            " source_boot_id,source_sequence,source_timestamp,receipt_timestamp) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (row['mode'], row['environment'], row['node_id'], row['claim_kind'],
             row['channel_id'], row['claimed_value'], 'device_claim',
             row['source_boot_id'], row['source_sequence'], row['source_timestamp'],
             row['receipt_timestamp']))
    elif newer_than(row['receipt_timestamp'], current[0]):
        effect = 'update'
        conn.execute(
            "UPDATE f02c_device_claim SET claimed_value=?, source_boot_id=?, "
            " source_sequence=?, source_timestamp=?, receipt_timestamp=? "
            "WHERE mode=? AND environment=? AND node_id=? AND claim_kind=? "
            "  AND channel_id IS ?",
            (row['claimed_value'], row['source_boot_id'], row['source_sequence'],
             row['source_timestamp'], row['receipt_timestamp'], row['mode'],
             row['environment'], row['node_id'], row['claim_kind'],
             row['channel_id']))
    else:
        effect = 'skip'
    return effect


def read_clock_high_water(conn: sqlite3.Connection) -> str | None:
    row = _row(conn, "SELECT clock_high_water_utc FROM f02c_projection_meta "
                     "WHERE component='f02c_projection'", ())
    return row[0] if row else None


def advance_clock_high_water(conn: sqlite3.Connection, instant: str) -> None:
    """Monotone high-water. Never moves backwards, so anomaly detection survives.

    The guard is enforced in SQL as well as in Python: the update is conditional on
    the stored value being strictly older, so no caller that forgets to pre-check can
    lower the durable boundary.
    """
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
