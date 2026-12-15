"""Assignment-bound cooperative sender fence for F04 gateway commands.

This is not an isolation boundary against malicious same-process Python or an
uncooperative broker client. The F03 lock remains the cross-process exclusion;
this registry excludes other supported transport instances sharing that owner.
A binding remains until confirmed transport close. It is never released on a
send timeout or merely because a caller gave up waiting for an ACK.
"""
from __future__ import annotations

import os
import threading

from iot.f04_transport import TransportUnavailable

_guard = threading.RLock()
_bindings = {}


def _key(holder):
    return (str(holder.assignment.root), holder.assignment.identity, holder.assignment.environment)


def authorize(transport, adapter, frame):
    """Check the active gateway/outbox send and bind its admitted F03 owner."""
    from iot.f03_schema import require_live_owned_handle
    from iot.f04_gateway import Gateway, _OutboxTransportAdapter
    from iot.f04_mqtt_adapter import MqttTransport
    if type(transport) is not MqttTransport or type(adapter) is not _OutboxTransportAdapter:
        raise TransportUnavailable('effecting publication requires the supported gateway adapter')
    gateway = adapter._gateway
    if (type(gateway) is not Gateway or gateway._active_outbox_adapter is not adapter or
            gateway._transport is not transport or gateway._ledger_conn is not adapter._conn or
            adapter._transport is not transport or adapter._effecting_frame is not frame or
            frame.delivery_kind != 'command' or frame.topic != adapter._topic):
        raise TransportUnavailable('effecting publication is outside the active gateway handoff')
    if (transport._network_owner is None or not transport._connect_finished.is_set()
            or transport._closed or not transport._connected):
        raise TransportUnavailable('effecting transport is not connected and owned')
    holder = require_live_owned_handle(adapter._conn, consumer='F04 effecting sender')
    if holder._owner_pid != os.getpid():
        raise TransportUnavailable('effecting sender cannot use an inherited owner handle')
    key = _key(holder)
    with _guard:
        if holder._closed or transport._closed:
            raise TransportUnavailable('sender or owner is closing')
        existing = _bindings.get(key)
        if existing is None:
            if transport._closed:
                raise TransportUnavailable('effecting transport is closed')
            from iot.f03_schema import OwnershipRecordError
            try:
                holder.bind_lifetime_consumer(transport)
            except OwnershipRecordError as exc:
                raise TransportUnavailable(str(exc)) from exc
            _bindings[key] = (holder, transport, os.getpid())
        elif existing != (holder, transport, os.getpid()):
            raise TransportUnavailable('another effecting transport owns this assignment')
    return holder


def is_bound(transport):
    with _guard:
        return any(binding[1] is transport for binding in _bindings.values())


def release_after_closed(transport):
    """Only called after the network owner has actually terminated."""
    with _guard:
        for key, binding in list(_bindings.items()):
            if binding[1] is transport:
                if binding[2] != os.getpid():
                    raise TransportUnavailable('inherited transport cannot release sender ownership')
                binding[0].release_lifetime_consumer(transport)
                del _bindings[key]
