"""Bounded stop wire projection; F04 remains closed until owner integration."""
import pytest

from iot import f03_wire
from iot.f03_contracts import F03ContractError


def test_stop_projection_preserves_internal_parameters_and_rejects_unknown_fields():
    params = {'stop_operation_id': 'op-run', 'stop_operation_version': 3,
              'stop_run_command_id': 'cmd-run', 'stop_target_event_id': 'event-run'}
    original = dict(params)
    assert f03_wire.command_wire_parameters('pump_stop', params) == {}
    assert params == original
    with pytest.raises(F03ContractError, match='unknown parameter'):
        f03_wire.command_wire_parameters('pump_stop', {**params, 'extra': 'unsafe'})
    assert f03_wire.command_wire_parameters('pump_run', {'authorized_runtime_s': 30}) == {
        'authorized_runtime_s': 30}
