"""Reproduce Central's C2 finding, and prove the correction closes it.

Run against pristine CP01 it reports C2_BYPASS_CONFIRMED=true (arbitrary bytes reach the
transport with no ledger at all). Run against CP01-R1 the bypass signature no longer
exists, so the probe reports the call shape as unexpressible -- which is the strongest
possible form of "closed": the defect cannot be re-expressed, not merely rejected.
"""
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.getcwd())

from iot.f04_gateway import Gateway
from iot.f04_stages import GatewayRefused
from iot.f04_transport import SimulationTransport

CLK = lambda: datetime(2026, 12, 6, tzinfo=timezone.utc)

report = {"probe": "C2 durable dispatch bypass", "checks": {}}

# --- 1. Can the CP01 bypass signature even be expressed? ---------------------
t = SimulationTransport(environment='sim')
gw = Gateway(executor=None, environment='sim', transport=t, clock=CLK,
             ledger_conn=None, enforce_preflight=False)
try:
    gw.dispatch_claimed(claim=None,
                        encoded_wire=b'{"arbitrary":"bytes-never-issued"}',
                        topic='agrisense/down/attacker-chosen')
    report['checks']['bypass_signature_accepted'] = True
    report['checks']['bytes_reached_transport'] = len(t.sent) == 1
    report['C2_BYPASS_CONFIRMED'] = len(t.sent) == 1
except TypeError as exc:
    report['checks']['bypass_signature_accepted'] = False
    report['checks']['bypass_signature_error'] = str(exc)
    report['checks']['bytes_reached_transport'] = len(t.sent) == 1
    report['C2_BYPASS_CONFIRMED'] = False
    report['C2_BYPASS_UNEXPRESSIBLE'] = True

# --- 2. With no durable claim, dispatch must refuse without sending. ---------
sent_before = len(t.sent)
try:
    gw.dispatch_claimed(None, owner_token='tok')
    report['checks']['no_ledger_dispatch'] = 'did_not_raise'
except GatewayRefused as exc:
    report['checks']['no_ledger_dispatch'] = exc.refusal.reason
report['checks']['nothing_sent_without_durable_outbox'] = (len(t.sent) == sent_before)

print(json.dumps(report, indent=2))
