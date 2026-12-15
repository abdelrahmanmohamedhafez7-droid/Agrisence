"""Disposable bindings for the real supervised F04 gateway control."""
from iot.f04_domain_reconciliation import domains_for, pump_domain
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation
from test_f04_pump_connected import _fresh_tank


def domains(holder, config, clock):
    if config.get('stall_marker'):
        # Fault injection wraps the actual Paho call; no packet or broker ACK is
        # fabricated. The gateway process remains inside the real handoff.
        import paho.mqtt.client as mqtt
        import threading
        from pathlib import Path
        original = mqtt.Client.publish
        def stall_after_actual_publish(client, *args, **kwargs):
            result = original(client, *args, **kwargs)
            Path(config['stall_marker']).write_text('actual publish returned')
            threading.Event().wait(30)
            return result
        mqtt.Client.publish = stall_after_actual_publish
    return domains_for(pump_domain(service=PumpSimulation(GreenhouseStore(config['owner_db'])),
                                  farm='farm-1', plot='plot-1', water_source=_fresh_tank))
