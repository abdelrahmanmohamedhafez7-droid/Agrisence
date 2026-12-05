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
from iot.f02c_repository import channel_subjects, node_authority, projection_origin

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


def node_status(conn: sqlite3.Connection, *, scope: ReadScope, node_id: str) -> dict:
    """Server liveness for one node, revalidated against current authority."""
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

    claim = conn.execute(
        "SELECT claimed_value, authority, source_boot_id, receipt_timestamp, "
        "       session_id FROM f02c_device_claim "
        "WHERE mode=? AND environment=? AND node_id=? AND claim_kind='liveness' "
        "  AND channel_id=''", (MODE, scope.environment, node_id)).fetchall()
    claim_view = None
    if claim:
        c = claim[0]
        claim_current = (authorized and c[4] == authority.session_id)
        claim_view = {
            'value': c[0], 'authority': c[1],
            'source_boot_id': c[2], 'receipt_timestamp': c[3],
            'session_id': c[4],
            'disposition': 'CURRENT' if claim_current
                           else 'INVALIDATED_NOT_CURRENT',
        }

    return {
        'contract': INTERNAL_READ_CONTRACT_VERSION,
        'node_id': node_id,
        'tenant_id': tenant_id,
        'presently_authorized': bool(authorized),
        'authority_disposition': authority_reason,
        'liveness': {
            'state': liveness if authorized else 'UNKNOWN',
            'projected_state': liveness,
            'reason_code': reason if authorized else 'STALE_PROJECTION',
            'last_accepted_receipt_at_utc': receipt,
            'last_accepted_event_id': event_id,
            'evaluated_at_utc': evaluated_at,
        },
        'authority': {'session_id': session_id, 'boot_id': boot_id,
                      'binding_revision': revision},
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


def channel_status(conn: sqlite3.Connection, *, scope: ReadScope,
                   node_id: str) -> list[dict]:
    """Per-channel freshness, revalidated against current authority and scope.

    Non-disclosure: when a current value is not presently authorised the payload
    carries no normalized value, no unit, and no provenance identity. A caller that
    is not entitled to the value does not receive it together with an
    ``available: False`` label, and cannot infer it from an accompanying field.
    """
    authority = node_authority(conn, environment=scope.environment, node_id=node_id)
    subjects = {s.channel_id: s for s in channel_subjects(
        conn, environment=scope.environment, node_id=node_id)}

    # One read transaction, so authority, subject inventory and projection rows are
    # all observed at the same point. A sequence of autocommitted SELECTs is not a
    # snapshot and is not claimed as one.
    if conn.in_transaction:
        raise RuntimeError('channel_status requires snapshot ownership')
    conn.execute('BEGIN')

    params = [MODE, scope.environment, node_id]
    sql = ("SELECT channel_id, tenant_id, farm_key, plot_key, measurement_type, "
           "       freshness, reason_code, selected_observed_at_utc, "
           "       selected_received_at_utc, selected_normalized_value, "
           "       selected_normalized_unit, last_known_observed_at_utc, "
           "       last_known_normalized_value, last_known_normalized_unit, "
           "       last_attempt_normalization, evaluated_at_utc, "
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
             known_value, known_unit, attempt_norm, evaluated, event_id,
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

            # Historical context is a separate, explicitly-gated surface. It requires
            # both a currently-authorized scope *and* the caller's separate historical
            # entitlement; it is never a side channel to a refused current value.
            historical = None
            if scope.historical and known_observed is not None:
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
                'last_attempt': {'normalization_status': attempt_norm},
                'provenance': provenance,
                'evaluated_at_utc': evaluated,
            })
    finally:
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
    if not scope.node_scope:
        # A tenant that holds no authority over this node is refused outright, even
        # for the slice view. Returning an empty slice would be a disclosure that the
        # node exists and that the caller's scope is merely narrow.
        rows = conn.execute(
            "SELECT tenant_id FROM iot_node WHERE mode=? AND environment=? "
            "AND node_id=?", (MODE, scope.environment, node_id)).fetchone()
        if rows is None or rows[0] not in scope.tenant_ids:
            _refuse()
        channels = channel_status(conn, scope=scope, node_id=node_id)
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
    view = node_status(conn, scope=scope, node_id=node_id)
    channels = channel_status(conn, scope=scope, node_id=node_id)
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
