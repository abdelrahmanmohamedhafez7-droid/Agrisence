"""Repeated actual Paho loss/reconnect controls; preserve DUP and accounting assertions."""
import pytest
from test_f04_normal_receiver_reconcile import _normal_run


@pytest.mark.parametrize('iteration', range(6))
def test_qos_lost_puback_reconnect_trace(tmp_path, f04_plugin_path, iteration):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, measurement=True, lost_puback_stop=True)


def test_paho_message_state_mutation_reproduces_dup_false_without_application_resend(tmp_path,f04_plugin_path,capsys):
    import json
    import paho.mqtt.client as mqtt
    def mutate(client):
        with client._out_message_mutex:
            assert len(client._out_messages)==1
            message=next(iter(client._out_messages.values()))
            assert message.state==mqtt.mqtt_ms_wait_for_puback and not message.dup
            # Intentional test-only state mutation, not a claim about the prior failure.
            message.state=mqtt.mqtt_ms_publish
    with pytest.raises(AssertionError):
        _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,
                    lost_puback_stop=True,qos_before_reconnect=mutate)
    output=capsys.readouterr().out
    wire=json.loads(next(line for line in output.splitlines() if line.startswith('D38_QOS_WIRE ')).split(' ',1)[1])
    trace=json.loads(next(line for line in output.splitlines() if line.startswith('D38_QOS_TRACE ')).split(' ',1)[1])
    assert len(wire)==2 and not wire[0]['dup'] and not wire[1]['dup']
    assert wire[0]['mid']==wire[1]['mid'] and all(x['matches_application_payload'] for x in wire)
    assert sum(event['event']=='application_publish_enter' for event in trace)==1
    assert any(event['event']=='test_only_mutation' for event in trace)
    print('D38_QOS_CAUSAL_STATE_MUTATION',json.dumps({'wire':wire,'trace':trace},sort_keys=True))


@pytest.mark.parametrize('iteration',range(4))
def test_qos_control_fault_after_publish_return_has_dup(tmp_path,f04_plugin_path,iteration):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,
                lost_puback_stop=True,qos_fault_mode='after_return')


@pytest.mark.parametrize('iteration',range(4))
def test_qos_control_fault_before_publish_return_reproduces_wire_dup_false(tmp_path,f04_plugin_path,capsys,iteration):
    import json
    with pytest.raises(AssertionError):
        _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,
                    lost_puback_stop=True,qos_fault_mode='before_return',qos_defer_failure=True)
    output=capsys.readouterr().out
    wire=json.loads(next(line for line in output.splitlines() if line.startswith('D38_QOS_WIRE ')).split(' ',1)[1])
    trace=json.loads(next(line for line in output.splitlines() if line.startswith('D38_QOS_TRACE ')).split(' ',1)[1])
    accounting=json.loads(next(line for line in output.splitlines() if line.startswith('D32_ACCOUNTING_EVIDENCE ')).split(' ',1)[1])
    assert len(wire)==2 and wire[0]['mid']==wire[1]['mid'] and all(x['matches_application_payload'] for x in wire)
    assert not wire[0]['dup'] and not wire[1]['dup'] and wire[0]['frame_sha256']==wire[1]['frame_sha256']
    assert sum(e['event']=='application_publish_enter' for e in trace)==1
    assert any(e['event']=='before_publish_return_barrier_released' for e in trace)
    assert any(e['event']=='send_publish_return' and e['generation']==0 and e.get('rc')==4 for e in trace)
    assert accounting['accounting_delta_ml']==140.0
    print('D38_QOS_FORCED_RACE',json.dumps({'wire':wire,'trace':trace,'accounting':accounting},sort_keys=True))
