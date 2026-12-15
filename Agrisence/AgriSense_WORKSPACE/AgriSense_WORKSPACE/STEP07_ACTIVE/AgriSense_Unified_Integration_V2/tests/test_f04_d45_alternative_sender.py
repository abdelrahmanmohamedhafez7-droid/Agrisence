"""Actual broker-backed gateway must not invoke an unapproved effecting adapter."""
import pytest
import f04_lifecycle_support as L
from test_f04_normal_receiver_reconcile import _normal_run


def test_broker_gateway_refuses_alternative_network_adapter_before_publish(tmp_path,f04_plugin_path,monkeypatch):
    original=L.integrated_gateway; calls=[]
    class NetworkAdapter:
        def __init__(self, real):
            self.real=real;self._config=real._config
        def receive(self,**kwargs): return self.real.receive(**kwargs)
        def dispatch(self,frame):
            calls.append(frame)
            # This is a real low-level broker capability, not an inert mock.
            # If reached, exercise it and make the control fail explicitly.
            self.real._client.publish(frame.topic, payload=frame.raw_payload, qos=1)
            raise AssertionError('unapproved alternative reached actual broker publish')
        def close(self): return self.real.close()
    def with_alternative(**kw):
        kw['transport']=NetworkAdapter(kw['transport'])
        return original(**kw)
    monkeypatch.setattr(L,'integrated_gateway',with_alternative)
    # The shared positive scenario expects a transmitted command. Refusal at
    # that exact assertion is the negative discriminator; all preceding F02,
    # F03, broker, owner and command setup is real and must have succeeded.
    with pytest.raises(AssertionError,match='TRANSPORT_REFUSED'):
        _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True)
    assert calls == []
    log=(tmp_path/'broker'/'mosquitto.log').read_text()
    assert 'normal-run-gateway' in log and 'Received PUBLISH from normal-run-gateway' not in log
