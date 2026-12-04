"""F02-C scoped internal read contract.

No HTTP route is defined here and none is authorised in this checkpoint. This is an
internal interface for trusted callers inside the simulation boundary. A caller
supplies an explicit, already-validated scope; a caller-supplied tenant string is
not authentication and this module does not pretend otherwise.

Scope resolution belongs to the trusted caller. This module enforces that the
requested scope is *entirely* inside the scope the caller was granted, and refuses
non-disclosingly otherwise.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

MODE = 'simulation'
INTERNAL_READ_CONTRACT_VERSION = 'f02c-internal-read/1'


class ScopeRefused(PermissionError):
    """Non-disclosing refusal: the caller cannot tell which element failed."""


@dataclass(frozen=True)
class ReadScope:
    """The scope a trusted caller has already been authorised to read.

    ``tenant_ids`` is the authoritative set. Farm/plot narrow a result only after the
    tenant has been resolved; they can never widen it.
    """

    tenant_ids: frozenset
    environment: str
    farm_key: str | None = None
    plot_key: str | None = None

    def __post_init__(self):
        if not isinstance(self.tenant_ids, frozenset) or not self.tenant_ids:
            raise ScopeRefused('scope refused')
        if not isinstance(self.environment, str) or not self.environment:
            raise ScopeRefused('scope refused')


def _refuse():
    raise ScopeRefused('scope refused')


def node_status(conn: sqlite3.Connection, *, scope: ReadScope, node_id: str) -> dict:
    """Liveness for one node, or a non-disclosing refusal."""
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

    claim = conn.execute(
        "SELECT claimed_value, authority, source_boot_id, receipt_timestamp "
        "FROM f02c_device_claim WHERE mode=? AND environment=? AND node_id=? "
        "  AND claim_kind='liveness'", (MODE, scope.environment, node_id)).fetchall()

    return {
        'contract': INTERNAL_READ_CONTRACT_VERSION,
        'node_id': node_id,
        'tenant_id': tenant_id,
        'liveness': {
            'state': liveness,
            'reason_code': reason,
            'last_accepted_receipt_at_utc': receipt,
            'last_accepted_event_id': event_id,
            'evaluated_at_utc': evaluated_at,
        },
        'authority': {'session_id': session_id, 'boot_id': boot_id,
                      'binding_revision': revision},
        # A device claim is never merged into the verdict. It is labelled.
        'last_claimed_status': ({
            'value': claim[0][0], 'authority': claim[0][1],
            'source_event_identity': claim[0][2], 'receipt_timestamp': claim[0][3],
        } if claim else None),
        'policy': {'policy_id': policy_id, 'policy_version': policy_version,
                   'production_thresholds_approved': False},
    }


def channel_status(conn: sqlite3.Connection, *, scope: ReadScope,
                   node_id: str) -> list[dict]:
    """Per-channel freshness for a node, filtered to the authorised scope."""
    params = [MODE, scope.environment, node_id]
    sql = ("SELECT channel_id, tenant_id, farm_key, plot_key, measurement_type, "
           "       freshness, reason_code, selected_observed_at_utc, "
           "       selected_received_at_utc, selected_normalized_value, "
           "       selected_normalized_unit, last_known_observed_at_utc, "
           "       last_known_normalized_value, last_known_normalized_unit, "
           "       last_attempt_normalization, evaluated_at_utc "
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
    for row in conn.execute(sql, params).fetchall():
        (channel_id, tenant_id, farm_key, plot_key, mtype, freshness, reason,
         sel_observed, sel_receipt, sel_value, sel_unit, known_observed,
         known_value, known_unit, attempt_norm, evaluated) = row
        if tenant_id not in scope.tenant_ids:
            # Never disclose a row outside the authorised tenant set.
            continue
        out.append({
            'channel_id': channel_id,
            'scope': {'tenant_id': tenant_id, 'farm_key': farm_key,
                      'plot_key': plot_key},
            'measurement_type': mtype,
            'freshness': freshness,
            'reason_code': reason,
            # Current value availability is distinct from the historical one.
            'current_value': ({
                'available': freshness in ('FRESH', 'STALE') and sel_value is not None,
                'observed_at_utc': sel_observed,
                'received_at_utc': sel_receipt,
                'normalized_value': sel_value,
                'normalized_unit': sel_unit,
            }),
            'historical_last_known': ({
                'observed_at_utc': known_observed,
                'normalized_value': known_value,
                'normalized_unit': known_unit,
            } if known_observed is not None else None),
            'last_attempt': {'normalization_status': attempt_norm},
            'evaluated_at_utc': evaluated,
        })
    if not out:
        # An empty result is legitimate (no channels in scope); it is not a refusal.
        return []
    return out


def node_view(conn: sqlite3.Connection, *, scope: ReadScope, node_id: str) -> dict:
    """Combined internal view. Liveness is node-level; freshness is plot-level."""
    view = node_status(conn, scope=scope, node_id=node_id)
    view['channels'] = channel_status(conn, scope=scope, node_id=node_id)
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
            'liveness.reason_code': 'bounded reason code',
            'last_claimed_status': 'device claim, authority=device_claim',
            'channels[].freshness': 'FRESH|STALE|UNAVAILABLE|UNKNOWN',
            'channels[].current_value': 'availability + time + normalized value',
            'channels[].historical_last_known': 'explicitly historical context',
            'policy.production_thresholds_approved': 'false in this milestone',
            'physical_state': 'NOT_DETERMINED — never a physical inference',
        },
        'prohibitions': [
            'no client-supplied tenant may select scope',
            'no farm/plot/node/credential/adapter token is tenant authentication',
            'no OFFLINE -> physically stopped inference',
        ],
    }
