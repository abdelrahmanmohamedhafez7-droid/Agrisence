"""Raw wire outcomes remain durable while verdict interpretation uses F03 vocabulary."""

import pytest

from iot.f03_contracts import ResultEvidenceIdentity
from iot.f03_inbox import _result_payload, _verdict_for


def _result(outcome, quality):
    return ResultEvidenceIdentity(
        command_id='cmd', command_sha256='a' * 64, outcome=outcome,
        observed_at_utc='2026-12-04T00:00:00Z', evidence_source='device',
        evidence_quality=quality, reported_state=None, provenance='unverified',
        synthetic=None)


@pytest.mark.parametrize(('outcome', 'expected'), [
    ('completed', 'REPORTED_SUCCEEDED'), ('succeeded', 'REPORTED_SUCCEEDED'),
    ('failed', 'REPORTED_FAILED'), ('unknown', 'REPORTED_UNKNOWN'),
])
def test_sc03_qualified_outcome_correspondence_without_rewriting_identity(outcome, expected):
    result = _result(outcome, 'qualified')
    before = (result.receipt_id, _result_payload(result))
    assert _verdict_for(result) == expected
    assert (result.receipt_id, _result_payload(result)) == before
    assert before[1]['outcome'] == outcome


@pytest.mark.parametrize('quality', ['ok', 'good', 'fault', 'stale', 'unknown', 'unverified'])
def test_sc03_wire_quality_alone_cannot_qualify_a_report(quality):
    result = _result('completed', quality)
    assert _result_payload(result)['quality'] == quality
    assert _verdict_for(result) == 'REPORTED_UNKNOWN'
