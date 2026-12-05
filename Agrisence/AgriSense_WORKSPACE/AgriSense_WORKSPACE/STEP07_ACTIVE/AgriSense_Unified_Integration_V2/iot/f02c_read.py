"""F02-C scoped internal read contract.

No HTTP route is defined here and none is authorised in this checkpoint. This is an
internal interface for trusted callers inside the simulation boundary. A caller
supplies an explicit, already-validated scope; a caller-supplied tenant string is
not authentication, and this module does not pretend otherwise.

C02 correction: a materialised projection row is *not* proof of present authority.
Every read revalidates the current source authority inside one snapshot and compares
it against the authority recorded when the projection was written. If authority
changed after the last evaluation, the projection is not presented as currently
authorised.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from iot.f02c_contracts import parse_instant
from iot.f02c_repository import (channel_subjects, node_authority, projection_origin,
                                _event_telemetry_authority)

MODE = 'simulation'
INTERNAL_READ_CONTRACT_VERSION = 'f02c-internal-read/2'


class ScopeRefused(PermissionError):
    """Non-disclosing refusal: the caller cannot tell which element failed."""


@dataclass(frozen=True)
class ReadScope:
    """The scope a trusted caller has already been authorised to read.

    ``tenant_ids`` is authoritative. Farm/plot narrow a result only after the tenant
    has been resolved; they can never widen it.
    """

    tenant_ids: frozenset
    environment: str
    farm_key: str | None = None
    plot_key: str | None = None
    # R03: node-wide views (liveness, device claim, other resources) are not implied
    # by a tenant or plot grant. A caller must hold node-level scope explicitly, so a
    # farm/plot-restricted caller cannot widen itself by naming a node.
    node_scope: bool = False
    # R03: historical values are a separate entitlement. Holding current scope does
    # not imply permission to read superseded history.
    historical: bool = False

    def __post_init__(self):
        if not isinstance(self.tenant_ids, frozenset) or not self.tenant_ids:
            raise ScopeRefused('scope refused')
        if not isinstance(self.environment, str) or not self.environment:
            raise ScopeRefused('scope refused')
        if not isinstance(self.node_scope, bool):
            raise ScopeRefused('scope refused')
        if not isinstance(self.historical, bool):
            raise ScopeRefused('scope refused')


def _refuse():
    raise ScopeRefused('scope refused')


def _in_scope(scope: ReadScope, tenant_id, farm_key, plot_key) -> bool:
    if tenant_id not in scope.tenant_ids:
        return False
    if scope.farm_key is not None and farm_key != scope.farm_key:
        return False
    if scope.plot_key is not None and plot_key != scope.plot_key:
        return False
    return True


def _authority_disposition(projected_session, projected_boot, projected_revision,
                           projected_tenant, authority, valid_from=None,
                           evaluated_at=None) -> tuple[bool, str]:
    """Is the projection still backed by the authority that produced it?

    Returns ``(presently_authorized, reason)``. The comparison uses the authority as
    it exists *now*, so a revocation, supersession or reboot after the last worker
    cycle makes the stored row stale rather than silently authoritative.
    """
    if authority is None:
        return False, 'AUTHORITY_UNRESOLVED'
    if not authority.eligible_for_evidence:
        return False, 'AUTHORITY_NOT_CURRENT'
    if projected_session != authority.session_id:
        return False, 'STALE_SUPERSEDED_SESSION'
    if projected_boot != authority.boot_id:
        return False, 'STALE_SUPERSEDED_BOOT'
    if projected_revision != authority.binding_revision:
        return False, 'STALE_SUPERSEDED_BINDING'
    if projected_tenant != authority.tenant_id:
        return False, 'STALE_TENANT_MISMATCH'
    if valid_from is not None and evaluated_at is not None:
        # The authority change instant must not be newer than the evaluation.
        try:
            if parse_instant(valid_from) > parse_instant(evaluated_at):
                return False, 'STALE_AUTHORITY_CHANGED_AFTER_EVALUATION'
        except Exception:                                # noqa: BLE001
            return False, 'STALE_UNDECIDABLE_ORDERING'
    return True, 'CURRENT'


def _claim_origin_disposition(conn, *, environment, node_id, claim, authority):
    """Is this device claim still backed by the authority that admitted it?

    F02-C R4/A03. The stored claim is a *device* statement (``authority='device_claim'``)
    and is never promoted to a server verdict. It nonetheless carries protected source
    identities -- a value, a source boot and a receipt instant -- that must not be
    disclosed once the evidence behind them is invalidated.

    The claim is validated on its own terms, not through the node's liveness:

      * the session recorded on the claim must be the current session;
      * the claim's source boot/sequence must resolve to an accepted event;
      * that event's message-kind authority must still hold, so a heartbeat-backed
        claim dies when the heartbeat grant is withdrawn.

    A still-live telemetry stream does not keep a withdrawn heartbeat claim current.
    ``claim`` is ``(claimed_value, authority, source_boot_id, receipt_timestamp,
    session_id)``.
    """
    if authority is None or not authority.eligible_for_evidence:
        return False, 'AUTHORITY_NOT_CURRENT'
    # (claimed_value, authority, source_boot_id, receipt_timestamp, session_id,
    #  source_sequence)
    source_boot, session_id, seq = claim[2], claim[4], claim[5]
    if session_id is None or session_id != authority.session_id:
        return False, 'CLAIM_SESSION_NOT_CURRENT'
    if source_boot is None or source_boot != authority.boot_id:
        return False, 'CLAIM_BOOT_NOT_CURRENT'
    if seq is None:
        return False, 'CLAIM_ORIGIN_UNRESOLVED'
    row = conn.execute(
        "SELECT stream, session_id, boot_id, credential_version, binding_revision "
        "FROM iot_event WHERE mode=? AND environment=? AND node_id=? "
        "  AND boot_id=? AND stream='heartbeat' AND sequence=? "
        "  AND disposition='accepted'",
        (MODE, environment, node_id, source_boot, seq)).fetchone()
    if row is None:
        # A claim whose originating heartbeat is not an accepted event of its own boot
        # has no evidence behind it.
        return False, 'CLAIM_ORIGIN_UNRESOLVED'
    _stream, ev_session, ev_boot, ev_credential, ev_revision = row
    if ev_session != authority.session_id:
        return False, 'CLAIM_SESSION_NOT_CURRENT'
    if ev_credential != authority.credential_version:
        return False, 'CLAIM_CREDENTIAL_NOT_CURRENT'
    if ev_revision != authority.binding_revision:
        return False, 'CLAIM_BINDING_NOT_CURRENT'
    # Message-kind authority: the heartbeat grant that admitted this claim must hold.
    if not authority.heartbeat_grant_active:
        return False, 'CLAIM_MESSAGE_KIND_NOT_CURRENT'
    return True, 'CURRENT'


def liveness_origin_telemetry_authorized(conn, *, environment, node_id, event_id,
                                         origin_boot=None, origin_stream=None,
                                         origin_sequence=None):
    """Is this liveness origin still backed by its **own** channel authority?

    F02-C R4/R5-A01. The accepted event-specific predicate lives in
    ``f02c_repository._event_telemetry_authority`` -- it resolves the event's *own*
    originating ``iot_observation`` rows and asks the frozen B4 ingress channel
    predicate about those channels. It is correct, and it is the only place that
    logic should exist, so this function delegates to it rather than restating it.

    What was missing was the *call*. The worker applied the predicate when selecting
    evidence; ``_liveness_origin_disposition`` revalidated the originating event's
    session/boot/credential/binding and the heartbeat grant, but for a telemetry origin
    it returned CURRENT without ever asking whether the channels behind that specific
    event still held their authority. A projection built from a telemetry event whose
    only channel grant had been withdrawn therefore still read as current, one full
    worker cycle before the next cycle would notice.

    The check is deliberately limited to telemetry origins. A heartbeat carries no
    channel observations, so the channel predicate would return False for a reason that
    does not apply; heartbeat authority is the node grant, which
    ``_liveness_origin_disposition`` already checks. Non-disclosure is preserved: this
    returns a yes/no answer only and never reveals which channel survived or which
    reading was withdrawn.

    Returns ``(authorized: bool, reason: str)``.
    """
    if event_id is None:
        return False, 'ORIGIN_UNRESOLVED'

    # Pin the exact originating event. Identity is the full key tuple; the displayed
    # event_id is only unique per node and a reboot may reuse it.
    if origin_boot is not None and origin_stream is not None \
            and origin_sequence is not None:
        picked = conn.execute(
            "SELECT received_at_utc, event_id, boot_id, stream, sequence, session_id, "
            "       credential_version, binding_revision "
            "FROM iot_event WHERE mode=? AND environment=? AND node_id=? "
            "  AND boot_id=? AND stream=? AND sequence=?",
            (MODE, environment, node_id, origin_boot, origin_stream,
             origin_sequence)).fetchall()
        if len(picked) != 1:
            return False, 'ORIGIN_AMBIGUOUS'
        event = picked[0]
    else:
        # No exact key available on the stored row. Fall back to event_id, but refuse
        # anything that does not resolve to exactly one event.
        rows = conn.execute(
            "SELECT received_at_utc, event_id, boot_id, stream, sequence, session_id, "
            "       credential_version, binding_revision "
            "FROM iot_event WHERE mode=? AND environment=? AND node_id=? AND event_id=?",
            (MODE, environment, node_id, event_id)).fetchall()
        if len(rows) != 1:
            return False, ('ORIGIN_UNRESOLVED' if not rows else 'ORIGIN_AMBIGUOUS')
        event = rows[0]

    if event[3] != 'telemetry':
        # Not a telemetry origin: its authority is the message-kind gate, which the
        # caller has already applied. Returning True here does not widen anything --
        # this function never establishes authority on its own.
        return True, 'NOT_A_TELEMETRY_ORIGIN'

    if _event_telemetry_authority(conn, environment=environment, node_id=node_id,
                                  event=event):
        return True, 'ORIGIN_CHANNEL_AUTHORITY_CURRENT'
    return False, 'TELEMETRY_ORIGIN_AUTHORITY_WITHDRAWN'


def _liveness_origin_disposition(conn, *, environment, node_id, event_id, authority,
                                 origin_boot=None):
    """Revalidate the originating liveness event and its message-kind authority.

    R3/A2. The stored liveness row records the session, boot and binding revision that
    produced it, but those are denormalised display columns. The authoritative answer
    is the originating ``iot_event``: its stream decides which message-kind authority
    applies, and that authority must still hold *now*.

    A heartbeat is admissible only while the node's heartbeat grant is active. If the
    grant has been withdrawn, an old heartbeat-backed projection is not current -- and
    neither is the device claim derived from it.
    """
    if event_id is None:
        return False, 'ORIGIN_UNRESOLVED'
    # F02-C R4/R5-A01: resolve the *exact* originating event, not an arbitrary row
    # that happens to share the displayed ``event_id``.
    #
    # ``iot_event`` is keyed by (mode, environment, node_id, boot_id, stream, sequence)
    # and merely UNIQUE on (node, event_id). A rebooting device may therefore present
    # the same event_id again, and a lookup by event_id alone can return the wrong
    # generation -- whose stream, session or binding revision then decides whether the
    # stored liveness row is current. The projection row records the origin's own
    # boot_id, so the origin is pinned exactly when that is available; when it is not,
    # an event_id that does not resolve to a single row is ambiguous and is refused
    # rather than guessed.
    origin = conn.execute(
        "SELECT stream, session_id, boot_id, credential_version, binding_revision "
        "FROM iot_event WHERE mode=? AND environment=? AND node_id=? AND event_id=?",
        (MODE, environment, node_id, event_id)).fetchall()
    if origin_boot is not None:
        origin = [r for r in origin if r[2] == origin_boot]
    if len(origin) != 1:
        # Zero rows: the evidence is gone and the verdict cannot be revalidated.
        # Several rows: two generations claim the same identity, so neither can be
        # shown to be the one that produced this row.
        return False, ('ORIGIN_UNRESOLVED' if not origin
                       else 'ORIGIN_AMBIGUOUS')
    stream, session, boot, credential, revision = origin[0]
    if stream not in ('telemetry', 'heartbeat'):
        return False, 'MESSAGE_KIND_NOT_CURRENT'
    # The originating event's own authority must still be the current one.
    if session != authority.session_id:
        return False, 'STALE_SUPERSEDED_SESSION'
    if boot != authority.boot_id:
        return False, 'STALE_SUPERSEDED_BOOT'
    if credential != authority.credential_version:
        return False, 'STALE_SUPERSEDED_CREDENTIAL'
    if revision != authority.binding_revision:
        return False, 'STALE_SUPERSEDED_BINDING'
    # Message-kind authority: a heartbeat needs the node grant to still be active.
    if stream == 'heartbeat' and not authority.heartbeat_grant_active:
        return False, 'HEARTBEAT_AUTHORITY_WITHDRAWN'
    # F02-C R4/R5-A01: the accepted event-specific telemetry predicate was applied by
    # the worker when it *selected* evidence, but not here, when an existing projection
    # row is *revalidated* between cycles. A telemetry-backed liveness row whose own
    # channel grant has since been withdrawn therefore read as CURRENT until the next
    # worker cycle replaced it -- a window in which an invalidated claim was presented
    # as current. Apply the same predicate to the same originating event.
    # Multi-observation rule is the accepted one: at least one of the event's own
    # observations must remain eligible. That does not authorize disclosing the other,
    # withdrawn observations, and this function returns no observation detail at all.
    if stream == 'telemetry':
        chan_ok, chan_reason = liveness_origin_telemetry_authorized(
            conn, environment=environment, node_id=node_id, event_id=event_id,
            origin_boot=boot)
        if not chan_ok:
            return False, chan_reason
    return True, 'CURRENT'


def node_status(conn: sqlite3.Connection, *, scope: ReadScope, node_id: str) -> dict:
    """Server liveness for one node, revalidated against current authority.

    F02-C R4/A03. This read is only meaningful inside a consistency boundary: the scope
    check, the node authority, the originating event, the device claim and the
    projections must all come from one database state.

    F02-C R4/R5-A01: this function previously took a ``_snapshot_owned`` flag and never
    inspected ``conn.in_transaction``. Its docstring promised to refuse autocommit; the
    flag only suppressed a check that did not exist. Called directly -- which is exactly
    what the standalone entrypoint does -- it silently read across several autocommit
    transactions, while ``node_view`` always passed ``_snapshot_owned=True`` and so never
    exposed the gap.

    The flag is gone. This function now behaves like ``channel_status``: it refuses to
    join a transaction somebody else opened, and otherwise owns, uses and closes one.
    Consistency is therefore a property of the call, not a claim the caller can assert.

    ``node_view`` does not use this entrypoint; it calls ``_node_status_in_snapshot``
    after opening its own boundary, so the combined view still spans ONE snapshot and
    does not open a nested one here.
    """
    if conn.in_transaction:
        raise RuntimeError('node_status requires snapshot ownership')
    conn.execute('BEGIN')
    try:
        result = _node_status_in_snapshot(conn, scope=scope, node_id=node_id)
    except BaseException:
        conn.execute('ROLLBACK')
        raise
    conn.execute('COMMIT')
    return result


def _node_status_in_snapshot(conn: sqlite3.Connection, *, scope: ReadScope,
                             node_id: str) -> dict:
    """Server liveness for one node, evaluated inside an existing read snapshot.

    Never call this on autocommit: every query below must observe one database state,
    which is the whole point of the revalidation. Public callers use ``node_status``,
    which owns and closes the boundary; ``node_view`` calls this directly because it
    already holds one.
    """
    rows = conn.execute(
        "SELECT tenant_id, liveness, reason_code, last_accepted_receipt_at_utc, "
        "       last_accepted_event_id, session_id, boot_id, binding_revision, "
        "       policy_id, policy_version, evaluated_at_utc "
        "FROM f02c_node_liveness "
        "WHERE mode=? AND environment=? AND node_id=?",
        (MODE, scope.environment, node_id)).fetchall()
    if len(rows) != 1:
        _refuse()
    (tenant_id, liveness, reason, receipt, event_id, session_id, boot_id,
     revision, policy_id, policy_version, evaluated_at) = rows[0]
    if tenant_id not in scope.tenant_ids:
        _refuse()
    # R03: node-wide liveness and the device claim are node-level facts. A caller
    # holding only a farm/plot slice must not receive them merely by naming the
    # node; the refusal is non-disclosing.
    if not scope.node_scope:
        _refuse()

    # C02: revalidate. Reading the stored row alone is not authorization.
    authority = node_authority(conn, environment=scope.environment, node_id=node_id)
    authorized, authority_reason = _authority_disposition(
        session_id, boot_id, revision, tenant_id, authority,
        evaluated_at=evaluated_at)

    # R3/A2: the stored row records a verdict; it is not itself the evidence. Revalidate
    # the actual originating liveness event and the message-kind authority applicable to
    # it. A heartbeat-backed projection whose grant has since been withdrawn must not
    # leave either the liveness verdict or the device claim represented as current.
    origin_ok, origin_reason = True, 'CURRENT'
    if authorized:
        origin_ok, origin_reason = _liveness_origin_disposition(
            conn, environment=scope.environment, node_id=node_id,
            event_id=event_id, authority=authority, origin_boot=boot_id)
        if not origin_ok:
            authorized = False
            authority_reason = origin_reason

    claim = conn.execute(
        "SELECT claimed_value, authority, source_boot_id, receipt_timestamp, "
        "       session_id, source_sequence FROM f02c_device_claim "
        "WHERE mode=? AND environment=? AND node_id=? AND claim_kind='liveness' "
        "  AND channel_id=''", (MODE, scope.environment, node_id)).fetchall()
    claim_view = None
    if claim:
        c = claim[0]
        # F02-C R4/A03: the claim carries its own authority.
        #
        # R3/A2 validated the claim against the *liveness* verdict. That let telemetry
        # liveness authorize an invalidated heartbeat claim: a claim whose own
        # originating evidence had been withdrawn stayed CURRENT because some unrelated
        # telemetry event still made the node look live.
        #
        # The claim is revalidated on its own originating boot/sequence and on the
        # message-kind authority that admitted it, independently of the liveness verdict.
        claim_ok, claim_reason = _claim_origin_disposition(
            conn, environment=scope.environment, node_id=node_id, claim=c,
            authority=authority)
        claim_current = bool(claim_ok)
        if claim_current:
            claim_view = {
                'value': c[0], 'authority': c[1],
                'source_boot_id': c[2], 'receipt_timestamp': c[3],
                'session_id': c[4],
                'disposition': 'CURRENT',
            }
        else:
            # R3/A2: an invalidated claim is not historical context. Its value, its
            # source boot and its receipt instant are protected source identities, so
            # the payload states the disposition without carrying any of them.
            claim_view = {
                'value': None, 'authority': c[1],
                'source_boot_id': None, 'receipt_timestamp': None,
                'session_id': None,
                'disposition': 'INVALIDATED_NOT_CURRENT',
            }

    if authorized:
        liveness_view = {
            'state': liveness,
            'projected_state': liveness,
            'reason_code': reason,
            'last_accepted_receipt_at_utc': receipt,
            'last_accepted_event_id': event_id,
            'evaluated_at_utc': evaluated_at,
        }
        authority_view = {'session_id': session_id, 'boot_id': boot_id,
                          'binding_revision': revision}
    else:
        # R3/A2: an invalidated projection is not "historical context". The originating
        # event identity, its receipt instant and the superseded authority tuple are
        # protected source identities and are withheld rather than merely relabelled.
        liveness_view = {
            'state': 'UNKNOWN',
            'projected_state': None,
            'reason_code': authority_reason,
            'last_accepted_receipt_at_utc': None,
            'last_accepted_event_id': None,
            'evaluated_at_utc': None,
        }
        authority_view = {'session_id': None, 'boot_id': None,
                          'binding_revision': None}

    return {
        'contract': INTERNAL_READ_CONTRACT_VERSION,
        'node_id': node_id,
        'tenant_id': tenant_id,
        'presently_authorized': bool(authorized),
        'authority_disposition': authority_reason,
        'liveness': liveness_view,
        'authority': authority_view,
        'last_claimed_status': claim_view,
        'policy': {'policy_id': policy_id, 'policy_version': policy_version,
                   'production_thresholds_approved': False},
    }


def _authorize_projection(conn, *, environment, node_id, tenant_id, farm_key,
                          plot_key, event_id, subject, authority):
    """Decide whether a stored selection may still be presented, and why.

    R03. The previous version passed the *current* authority's own session, boot and
    revision as the "projected" side of the comparison, so it compared current
    authority with itself and could never detect that a projection had been produced
    under authority that has since gone. Here the comparison is against the authority
    of the projection's actual originating event, resolved from ``iot_event``.
    """
    if authority is None:
        return False, 'AUTHORITY_UNRESOLVED'
    if not authority.eligible_for_evidence:
        return False, 'AUTHORITY_NOT_CURRENT'
    if subject is None:
        return False, 'SUBJECT_NO_LONGER_CURRENT'
    if not subject.eligible:
        return False, 'SUBJECT_NOT_CURRENT'

    origin = projection_origin(conn, environment=environment, node_id=node_id,
                               event_id=event_id)
    if not origin.found:
        return False, 'ORIGIN_UNRESOLVED'
    if origin.session_id != authority.session_id:
        return False, 'STALE_SUPERSEDED_SESSION'
    if origin.boot_id != authority.boot_id:
        return False, 'STALE_SUPERSEDED_BOOT'
    if origin.credential_version != authority.credential_version:
        return False, 'STALE_SUPERSEDED_CREDENTIAL'
    if origin.binding_revision != authority.binding_revision:
        return False, 'STALE_SUPERSEDED_BINDING'
    if origin.tenant_id != authority.tenant_id:
        return False, 'STALE_TENANT_MISMATCH'
    # The row's own presented scope must still be the subject's current scope: a
    # channel that moved plot or farm does not remain readable through the old one.
    if subject.tenant_id != tenant_id:
        return False, 'STALE_TENANT_MISMATCH'
    if subject.farm_key != farm_key or subject.plot_key != plot_key:
        return False, 'SCOPE_MOVED'
    if origin.farm_key != farm_key or origin.plot_key != plot_key:
        return False, 'SCOPE_MOVED'
    if subject.measurement_type is None:
        return False, 'SUBJECT_NOT_CURRENT'
    # The originating event must still be the kind of message that can carry this
    # channel's evidence, under the current subject.
    if origin.stream != 'telemetry':
        return False, 'MESSAGE_KIND_NOT_CURRENT'
    return True, 'CURRENT'


def _historical_entitlement(conn, *, environment, node_id, channel_id, tenant_id,
                            farm_key, plot_key, subject, authority,
                            known_observed=None, known_value=None, known_unit=None,
                            origin_boot=None, origin_sequence=None):
    """Whether this caller may see the channel's superseded historical value.

    R3/A1. Current-value authorization is a verdict about the *current* selection. The
    last-known value may come from a different, older observation -- a different event,
    a different boot, possibly a different binding revision. Reusing the current
    verdict for it would disclose a resource the caller was never entitled to.

    The stored ``last_known_*`` columns record only a value, a unit and an instant.
    They carry **no** originating event identity, so their originating resource cannot
    be resolved. Where that identity cannot be established, the value is withheld: this
    function returns a reason rather than guessing, and the caller emits no value.

    The immutable rows in ``iot_observation`` are never deleted by a refusal here.
    """
    # The historical resource is only readable while the authority that governs it is
    # still current. A revoked credential or binding withdraws *all* disclosure for the
    # resource, history included: otherwise an explicit historical flag would be a
    # side channel that outlives revocation.
    if authority is None or not authority.eligible_for_evidence:
        return False, 'AUTHORITY_NOT_CURRENT'
    if subject is None:
        return False, 'SUBJECT_NO_LONGER_CURRENT'
    if not subject.eligible:
        return False, 'SUBJECT_NOT_CURRENT'
    # The historical resource is scoped by its own recorded tenant/farm/plot. A channel
    # that moved plot is not readable through the scope it used to live in.
    if subject.tenant_id != tenant_id:
        return False, 'STALE_TENANT_MISMATCH'
    if subject.farm_key != farm_key or subject.plot_key != plot_key:
        return False, 'SCOPE_MOVED'
    # F02-C R4/A02: resolve the *exact* originating observation of the retained value.
    #
    # R3/A1 joined ``iot_observation`` to the projection on
    # ``o.observed_at_utc = f.last_known_observed_at_utc`` and took ``fetchone()``.
    # Two accepted observations can legitimately share an observed instant -- the wire
    # carries whole-second or coarser stamps, and two events in one boot may report the
    # same second -- so that join does not identify which observation produced the
    # retained value. Whichever row SQLite happened to return first then supplied the
    # event identity that the authority comparison below was performed against. An
    # unrelated but currently authorized observation could therefore authorize the
    # retained value of a different, invalidated origin.
    #
    # The retained origin columns are authoritative when present: they were written by
    # the same worker cycle that wrote last_known_*, so they identify the observation by
    # its real key rather than by a timestamp coincidence. A timestamp join is never used
    # to *choose* an origin; it may only confirm uniqueness, and a match that is not
    # unique is refused rather than resolved arbitrarily.
    origin = None
    selected_boot = origin_boot
    selected_seq = origin_sequence
    if selected_boot is not None and selected_seq is not None:
        origin = conn.execute(
            "SELECT e.event_id, o.boot_id, o.sequence, o.observed_at_utc, "
            "       o.normalized_value, o.normalized_unit "
            "FROM iot_observation o "
            "JOIN iot_event e ON e.mode=o.mode AND e.environment=o.environment "
            "  AND e.node_id=o.node_id AND e.boot_id=o.boot_id "
            "  AND e.stream=o.stream AND e.sequence=o.sequence "
            "WHERE o.mode=? AND o.environment=? AND o.node_id=? AND o.channel_id=? "
            "  AND o.boot_id=? AND o.sequence=? AND e.disposition='accepted'",
            (MODE, environment, node_id, channel_id,
             selected_boot, selected_seq)).fetchone()
        if origin is None:
            return False, 'HISTORICAL_ORIGIN_UNAVAILABLE'
        # The identity is exact, but the stored value must still be the one this
        # observation reported. A mismatch means the retained columns and the recorded
        # origin disagree; the origin is then not established and nothing is disclosed.
        if not _same_value(origin[4], known_value) or origin[5] != known_unit:
            return False, 'HISTORICAL_ORIGIN_UNAVAILABLE'
    else:
        # No retained origin identity was recorded. Resolve it only when the observed
        # instant identifies exactly one accepted observation for this channel. Two or
        # more matches is ambiguous, and ambiguity is refused -- never broken by taking
        # whichever row the scan returned first.
        matches = conn.execute(
            "SELECT e.event_id, o.boot_id, o.sequence, o.observed_at_utc, "
            "       o.normalized_value, o.normalized_unit "
            "FROM iot_observation o "
            "JOIN iot_event e ON e.mode=o.mode AND e.environment=o.environment "
            "  AND e.node_id=o.node_id AND e.boot_id=o.boot_id "
            "  AND e.stream=o.stream AND e.sequence=o.sequence "
            "WHERE o.mode=? AND o.environment=? AND o.node_id=? AND o.channel_id=? "
            "  AND o.observed_at_utc=? AND e.disposition='accepted'",
            (MODE, environment, node_id, channel_id, known_observed)).fetchall()
        if len(matches) > 1:
            return False, 'HISTORICAL_ORIGIN_AMBIGUOUS'
        if not matches:
            return False, 'HISTORICAL_ORIGIN_UNAVAILABLE'
        origin = matches[0]
        if not _same_value(origin[4], known_value) or origin[5] != known_unit:
            return False, 'HISTORICAL_ORIGIN_UNAVAILABLE'
    event_id = origin[0]
    found = conn.execute(
        "SELECT 1 FROM iot_event WHERE mode=? AND environment=? AND node_id=? "
        "  AND event_id=? AND disposition='accepted'",
        (MODE, environment, node_id, event_id)).fetchone()
    if found is None:
        return False, 'HISTORICAL_ORIGIN_UNAVAILABLE'
    # The originating event's own authority must still be the current one. This is a
    # fresh comparison against the historical resource's identity, not the current
    # selection's verdict reused.
    origin_auth = conn.execute(
        "SELECT session_id, boot_id, credential_version, binding_revision "
        "FROM iot_event WHERE mode=? AND environment=? AND node_id=? AND event_id=?",
        (MODE, environment, node_id, event_id)).fetchone()
    if origin_auth is None:
        return False, 'HISTORICAL_ORIGIN_UNAVAILABLE'
    if origin_auth[0] != authority.session_id:
        return False, 'AUTHORITY_CHANGED_AFTER_OBSERVATION'
    if origin_auth[1] != authority.boot_id:
        return False, 'AUTHORITY_CHANGED_AFTER_OBSERVATION'
    if origin_auth[2] != authority.credential_version:
        return False, 'AUTHORITY_CHANGED_AFTER_OBSERVATION'
    if origin_auth[3] != authority.binding_revision:
        return False, 'AUTHORITY_CHANGED_AFTER_OBSERVATION'
    # The originating channel itself must still hold the frozen-ingress telemetry
    # authority: the historical entitlement is a statement about *this* resource, and a
    # retired channel has no present read entitlement however current the event's
    # session happens to be.
    if not _channel_still_authorized(conn, environment=environment, node_id=node_id,
                                     binding_revision=origin_auth[3],
                                     channel_id=channel_id, tenant_id=tenant_id,
                                     farm_key=farm_key, plot_key=plot_key):
        return False, 'HISTORICAL_CHANNEL_NOT_AUTHORIZED'
    return True, 'AUTHORIZED_HISTORICAL_CONTEXT'


def _same_value(a, b) -> bool:
    """Exact numeric equality for a retained normalized value.

    ``None`` never equals a stored value: an absent retained value is not evidence that
    some observation produced it.
    """
    if a is None or b is None:
        return False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return float(a) == float(b)
    return a == b


def _channel_still_authorized(conn, *, environment, node_id, binding_revision,
                              channel_id, tenant_id, farm_key, plot_key) -> bool:
    """The frozen B4 ingress telemetry predicate, applied to the originating channel."""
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
        (MODE, environment, node_id, binding_revision, channel_id,
         tenant_id, farm_key, plot_key)).fetchone()
    return bool(gates and gates[0] > 0)


def channel_status(conn: sqlite3.Connection, *, scope: ReadScope,
                   node_id: str, _snapshot_owned: bool = False) -> list[dict]:
    """Per-channel freshness, revalidated against current authority and scope.

    Non-disclosure: when a current value is not presently authorised the payload
    carries no normalized value, no unit, and no provenance identity. A caller that
    is not entitled to the value does not receive it together with an
    ``available: False`` label, and cannot infer it from an accompanying field.
    """
    # R3/B: the snapshot must exist before the FIRST relevant query. Previously
    # authority and the subject inventory were read on autocommit and only then did
    # BEGIN run, so the transaction covered the projection rows alone. The claim of a
    # single consistent read was therefore not true of the implementation.
    #
    # A caller-owned transaction is refused rather than silently joined: this function
    # will not report a consistency guarantee it does not own.
    if conn.in_transaction and not _snapshot_owned:
        raise RuntimeError('channel_status requires snapshot ownership')
    # F02-C R4/A03: join node_view's snapshot instead of opening a competing one.
    owned = not _snapshot_owned
    if owned:
        conn.execute('BEGIN')
    try:
        authority = node_authority(conn, environment=scope.environment,
                                   node_id=node_id)
        subjects = {s.channel_id: s for s in channel_subjects(
            conn, environment=scope.environment, node_id=node_id)}
    except BaseException:
        conn.execute('ROLLBACK')
        raise

    params = [MODE, scope.environment, node_id]
    sql = ("SELECT channel_id, tenant_id, farm_key, plot_key, measurement_type, "
           "       freshness, reason_code, selected_observed_at_utc, "
           "       selected_received_at_utc, selected_normalized_value, "
           "       selected_normalized_unit, last_known_observed_at_utc, "
           "       last_known_normalized_value, last_known_normalized_unit, "
           "       last_attempt_normalization, evaluated_at_utc, "
             "       last_known_boot_id, last_known_sequence, "
           "       selected_event_id, selected_event_identity, selected_quality, "
           "       selected_profile_id, selected_profile_version, current_available "
           "FROM f02c_channel_freshness "
           "WHERE mode=? AND environment=? AND node_id=? ")
    if scope.farm_key is not None:
        sql += "AND farm_key=? "
        params.append(scope.farm_key)
    if scope.plot_key is not None:
        sql += "AND plot_key=? "
        params.append(scope.plot_key)
    sql += "ORDER BY farm_key, plot_key, channel_id"

    out = []
    try:
        for row in conn.execute(sql, params).fetchall():
            (channel_id, tenant_id, farm_key, plot_key, mtype, freshness, reason,
             sel_observed, sel_receipt, sel_value, sel_unit, known_observed,
             known_value, known_unit, attempt_norm, evaluated,
             origin_boot, origin_sequence, event_id,
             event_identity, quality, profile_id, profile_version,
             current_available) = row
            if not _in_scope(scope, tenant_id, farm_key, plot_key):
                continue

            subject = subjects.get(channel_id)
            authorized, auth_reason = _authorize_projection(
                conn, environment=scope.environment, node_id=node_id,
                tenant_id=tenant_id, farm_key=farm_key, plot_key=plot_key,
                event_id=event_id, subject=subject, authority=authority)


            # R04: only an authorized FRESH selection is a *current* value. A STALE
            # measurement is historical context even when it is authoritative.
            current_ok = bool(authorized and current_available and freshness == 'FRESH')
            effective_state = freshness if authorized else 'UNAVAILABLE'
            effective_reason = reason if authorized else auth_reason

            if current_ok:
                current_value = {
                    'available': True,
                    'observed_at_utc': sel_observed,
                    'received_at_utc': sel_receipt,
                    'normalized_value': sel_value,
                    'normalized_unit': sel_unit,
                }
                provenance = {
                    'event_id': event_id,
                    'event_identity': event_identity,
                    'device_quality': quality,
                    'calibration_profile_id': profile_id,
                    'calibration_profile_version': profile_version,
                }
            else:
                # Redacted, not merely labelled unavailable.
                current_value = {
                    'available': False,
                    'observed_at_utc': None,
                    'received_at_utc': None,
                    'normalized_value': None,
                    'normalized_unit': None,
                }
                provenance = None

            # Historical context is a separate, explicitly-gated surface. R3/A1: the
            # stored row's tenant/farm/plot plus a caller-held Boolean do not establish
            # authorization over a *different* historical observation. The entitlement
            # is resolved against the actual originating resource, and where that cannot
            # be resolved the value is withheld rather than inferred.
            historical = None
            historical_reason = None
            if known_observed is not None:
                if not scope.historical:
                    historical_reason = 'NO_HISTORICAL_ENTITLEMENT'
                else:
                    hist_ok, historical_reason = _historical_entitlement(
                        conn, environment=scope.environment, node_id=node_id,
                        channel_id=channel_id, tenant_id=tenant_id,
                        farm_key=farm_key, plot_key=plot_key,
                        subject=subject, authority=authority,
                        known_observed=known_observed, known_value=known_value,
                        known_unit=known_unit, origin_boot=origin_boot,
                        origin_sequence=origin_sequence)
                    if hist_ok:
                        historical = {
                            'observed_at_utc': known_observed,
                            'normalized_value': known_value,
                            'normalized_unit': known_unit,
                        }

            out.append({
                'channel_id': channel_id,
                'scope': {'tenant_id': tenant_id, 'farm_key': farm_key,
                          'plot_key': plot_key},
                'measurement_type': mtype,
                'freshness': effective_state,
                'projected_freshness': freshness,
                'reason_code': effective_reason,
                'presently_authorized': bool(authorized),
                'current_value': current_value,
                'historical_last_known': historical,
                'historical_disposition': (historical_reason if historical is None
                                           else 'AUTHORIZED_HISTORICAL_CONTEXT'),
                'last_attempt': {'normalization_status': attempt_norm},
                'provenance': provenance,
                'evaluated_at_utc': evaluated,
            })
    finally:
        if owned:
            conn.execute('COMMIT')
    return out


def node_view(conn: sqlite3.Connection, *, scope: ReadScope, node_id: str) -> dict:
    """Combined internal view.

    Farm/plot-restricted callers see only their own slice; a multi-plot node is never
    collapsed onto an invented single plot.

    R03: a node-wide view requires explicit node scope. Without it the caller receives
    only the channel slice it is entitled to, and no node-level liveness, device claim
    or authority information at all -- not a populated view with fields blanked out.
    """
    # F02-C R4/A03: one consistency boundary for the whole view.
    #
    # ``node_view`` used to call ``node_status`` and then ``channel_status``. Each took
    # its own transaction, so a writer committing between them could produce a view
    # whose node-level facts and channel rows came from different database states --
    # while the payload still asserted one coherent account. Scope resolution, node
    # authority, the originating event, the device claim, the channel subject
    # inventory, the projection rows and the historical entitlement are now all read
    # inside this one transaction, and the sub-reads join it rather than competing.
    if conn.in_transaction:
        raise RuntimeError('node_view requires snapshot ownership')
    conn.execute('BEGIN')
    try:
        result = _node_view_in_snapshot(conn, scope=scope, node_id=node_id)
    except BaseException:
        conn.execute('ROLLBACK')
        raise
    conn.execute('COMMIT')
    return result


def _node_view_in_snapshot(conn, *, scope: ReadScope, node_id: str) -> dict:
    """The body of :func:`node_view`, already inside its owned transaction."""
    if not scope.node_scope:
        # A tenant that holds no authority over this node is refused outright, even
        # for the slice view. Returning an empty slice would be a disclosure that the
        # node exists and that the caller's scope is merely narrow.
        rows = conn.execute(
            "SELECT tenant_id FROM iot_node WHERE mode=? AND environment=? "
            "AND node_id=?", (MODE, scope.environment, node_id)).fetchone()
        if rows is None or rows[0] not in scope.tenant_ids:
            _refuse()
        channels = channel_status(conn, scope=scope, node_id=node_id,
                                  _snapshot_owned=True)
        return {
            'contract': INTERNAL_READ_CONTRACT_VERSION,
            'node_id': None,
            'tenant_id': None,
            'presently_authorized': True,
            'authority_disposition': 'SCOPE_CHANNEL_SLICE_ONLY',
            'liveness': None,
            'authority': None,
            'last_claimed_status': None,
            'policy': None,
            'channels': channels,
            'channel_count_in_scope': len(channels),
            'physical_state': 'NOT_DETERMINED',
        }
    view = _node_status_in_snapshot(conn, scope=scope, node_id=node_id)
    channels = channel_status(conn, scope=scope, node_id=node_id,
                                  _snapshot_owned=True)
    view['channels'] = channels
    view['channel_count_in_scope'] = len(channels)
    # Nothing physical is inferred or exposed.
    view['physical_state'] = 'NOT_DETERMINED'
    return view


def published_http_contract() -> dict:
    """The versioned HTTP response contract proposed for G01 / M4 integration.

    Published for review only. No route exists in this checkpoint.
    """
    return {
        'proposed_path': 'GET /api/v1/iot/status/{node_id}',
        'status': 'DEFERRED_TO_G01',
        'authorization': 'REQUIRES_GENERAL_TENANT_READ_AUTHORITY_OWNED_BY_G01',
        'contract_version': INTERNAL_READ_CONTRACT_VERSION,
        'fields': {
            'liveness.state': 'ONLINE|DEGRADED|OFFLINE|UNKNOWN (server verdict)',
            'liveness.reason_code': 'bounded reason code, STALE_PROJECTION when '
                                    'authority changed after evaluation',
            'presently_authorized': 'whether current authority backs this view',
            'last_claimed_status': 'device claim, authority=device_claim',
            'channels[].freshness': 'FRESH|STALE|UNAVAILABLE|UNKNOWN',
            'channels[].current_value': 'availability + time + normalized value',
            'channels[].historical_last_known': 'explicitly historical context',
            'channels[].provenance': 'originating event id and profile identity',
            'policy.production_thresholds_approved': 'false in this milestone',
            'physical_state': 'NOT_DETERMINED — never a physical inference',
        },
        'prohibitions': [
            'no client-supplied tenant may select scope',
            'no farm/plot/node/credential/adapter token is tenant authentication',
            'no OFFLINE -> physically stopped inference',
        ],
    }
