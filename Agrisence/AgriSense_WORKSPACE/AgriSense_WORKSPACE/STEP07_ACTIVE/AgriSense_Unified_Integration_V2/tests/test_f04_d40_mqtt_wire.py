"""Actual D40 transport candidate lost-PUBACK controls using real TLS/MQTT."""
import pytest
from test_f04_normal_receiver_reconcile import _normal_run


@pytest.mark.parametrize('iteration', range(10))
def test_q02_real_early_puback_loss_during_publish(tmp_path, f04_plugin_path, iteration):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, measurement=True,
                lost_puback_stop=True, qos_fault_mode='d40_external_early')


@pytest.mark.parametrize('iteration', range(10))
def test_q01_real_late_puback_loss_after_publish(tmp_path, f04_plugin_path, iteration):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, measurement=True,
                lost_puback_stop=True, qos_fault_mode='d40_external_late')
