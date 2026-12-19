"""Operational sensor inputs for scheduled climate work.

Central's CP05 finding: caller-supplied simulated readings and arbitrary profile files
are not sensor authority. A scheduled climate occurrence therefore does not accept
readings in its payload at all. It reads the *accepted* F02-C projection, through the
accepted scoped read contract, and it reads the vent state projection through the
accepted ``VentSimulation`` projection — both read-only, both on a managed connection,
both attributable.

What this module refuses to do:

* it never writes telemetry, never fabricates a reading and never "fills in" a missing
  channel;
* it does not treat a projected row as present authority — ``iot.f02c_read`` revalidates
  the current source authority inside one snapshot, and this module propagates its
  refusal rather than reading the projection tables directly;
* it does not own the F02 database: the read is a short managed read, and the
  single-owner execution lease stays with the accepted F02-C worker.
"""
from __future__ import annotations

#: measurement_type -> (channel suffix candidates, vent unit)
MEASUREMENT_TYPES = {"temperature": "°C", "humidity": "%RH"}


class SensorUnavailable(RuntimeError):
    """No authoritative reading exists for this scope. Never a fabricated value."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


def f02_database(root: str) -> str | None:
    import os

    try:
        from iot.f02_database import DB_NAME
    except Exception:                                          # noqa: BLE001
        DB_NAME = "f02.sqlite3"
    path = os.path.join(str(root), DB_NAME)
    return path if os.path.isfile(path) else None


def node_view(root: str, environment: str, *, tenant_id: str, farm: str | None,
              plot: str | None, node_id: str, opener=None) -> dict:
    """The accepted node view: liveness, channels, freshness, provenance."""
    from iot.f02c_read import ReadScope, ScopeRefused, node_view as read_node_view
    from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener
    from services.g02.store import OP_VENT_READ

    path = f02_database(root)
    if path is None:
        raise SensorUnavailable("SENSOR_STORE_ABSENT",
                                f"no F02 database in {root}; there is no sensor authority")
    if not tenant_id:
        raise SensorUnavailable("SENSOR_SCOPE_INCOMPLETE",
                                "the schedule carries no tenant identity")
    scope = ReadScope(tenant_ids=frozenset({tenant_id}), environment=environment,
                      farm_key=farm, plot_key=plot, node_scope=True)
    ledger = opener or ManagedSqliteOpener(campaign_id="g02-sensor-read")
    try:
        with ledger.managed_connection(path, operation_id=OP_VENT_READ,
                                       isolation_level=None,
                                       commit_on_success=False) as connection:
            return read_node_view(connection, scope=scope, node_id=node_id)
    except ScopeRefused as exc:
        raise SensorUnavailable("SENSOR_SCOPE_REFUSED", str(exc)) from exc


def reading_for(view: dict, measurement_type: str) -> dict:
    """Extract one authorised current reading, or refuse with a precise reason.

    A channel that is not FRESH, not presently authorised, or has no current value is a
    refusal — 'stale' is an answer, never a value to be reused.
    """
    if not isinstance(view, dict) or not view.get("presently_authorized", False):
        raise SensorUnavailable("SENSOR_NOT_AUTHORIZED",
                                "the projection is not presently authorised")
    matches = [channel for channel in (view.get("channels") or [])
               if channel.get("measurement_type") == measurement_type]
    if not matches:
        raise SensorUnavailable("SENSOR_CHANNEL_ABSENT",
                                f"no projected channel of type {measurement_type!r}")
    channel = matches[0]
    current = channel.get("current_value") or {}
    if channel.get("freshness") != "FRESH" or not current.get("available"):
        raise SensorUnavailable(
            f"SENSOR_{str(channel.get('freshness') or 'UNKNOWN')}",
            f"{measurement_type}: {channel.get('reason_code') or 'no current value'}")
    value = current.get("value")
    unit = current.get("unit")
    if value is None or not isinstance(unit, str) or not unit:
        raise SensorUnavailable("SENSOR_VALUE_ABSENT",
                                f"{measurement_type}: the projection carries no value")
    return {"measurement_type": measurement_type, "value": value, "unit": unit,
            "observed_at": current.get("observed_at_utc"),
            "quality": channel.get("quality") or "ok",
            "node_id": view.get("node_id"), "channel_id": channel.get("channel_id"),
            "freshness": channel.get("freshness"),
            "provenance": channel.get("provenance") or {}}
