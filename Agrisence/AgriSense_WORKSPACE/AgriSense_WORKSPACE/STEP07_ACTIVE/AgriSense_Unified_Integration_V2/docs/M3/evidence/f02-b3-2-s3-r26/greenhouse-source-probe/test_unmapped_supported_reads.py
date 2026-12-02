"""Historical focused observation, not a permanent completeness assertion.

A future correction can map these request fields; retain this probe only as
an attributed observation of the committed candidate on which it ran.
"""
import pytest
from iot.sensor_math_reference import Quantity
from preprocessing.feature_compatibility import EvidenceNotEligible
from rules.backend_adapter import evaluate_request


def test_actual_supported_request_reads_currently_unmapped_but_rejected():
    cases = [
        ('api_version',), ('mode',), ('request_id',),
        ('context', 'environment'), ('context', 'farm'), ('context', 'plot'),
    ]
    for parts in cases:
        evidence = Quantity('soil_ph', 6, 'pH', 'decoded', 'synthetic')
        request = {'api_version': '1.0', 'mode': 'greenhouse_monitoring', 'context': {}}
        target = request
        for key in parts[:-1]:
            target = target[key]
        target[parts[-1]] = evidence
        with pytest.raises(EvidenceNotEligible) as caught:
            evaluate_request(request)
        assert caught.value.path == 'args[0].' + '.'.join(parts)
        assert caught.value.decision.consumer_feature == 'greenhouse_request.unmapped_input'
        assert caught.value.decision.evidence is evidence
        assert not caught.value.decision.physical_model_eligible
        assert not caught.value.decision.actuator_authorized
