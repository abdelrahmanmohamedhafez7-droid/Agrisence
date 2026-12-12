#!/usr/bin/env python3
"""pytest wrapper for the CP02B-R3 qualification (one supported command).

    python -m pytest conformance/test_cp02b_r3.py -q

The tests here do not re-implement any check. They drive ``validate_cp02b_r3.py`` through its public
surface and assert three things a green run must actually mean:

* every one of the twenty controls passes on the shipped corpus;
* every one of the twelve negative controls fails *on the mutated corpus* and names the control it
  was meant to trip (a validator that cannot fail is not a validator);
* the exit-code contract holds: 0 qualified, 1 failed.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
VALIDATOR = HERE / 'validate_cp02b_r3.py'


def load_validator():
    spec = importlib.util.spec_from_file_location('validate_cp02b_r3', VALIDATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope='module')
def validator():
    return load_validator()


@pytest.fixture(scope='module')
def corpus(validator):
    return validator.build_corpus()


def test_every_control_passes(validator, corpus):
    document = validator.run(corpus)
    failed = [item for item in document['controls'] if item['result'] != 'PASS']
    assert not failed, failed
    assert document['control_count'] == 20
    assert document['control_pass_count'] == 20


def test_negative_controls_are_actually_negative(validator, corpus):
    results = validator.run_negative_controls(copy.deepcopy(corpus))
    assert len(results) == 12
    for result in results:
        assert result['result'] == 'PASS', result
        assert result['observed'] == [result['expected']], result


def test_verdict_line_is_the_documented_token(validator, corpus):
    document = validator.run(corpus)
    assert document['verdict'] == 'R3_QUALIFIED'
    assert document['production_approved'] is False
    assert document['actual_backend_implementation_claim'] is False


def test_cli_exit_codes(tmp_path):
    report = tmp_path / 'r3.json'
    passed = subprocess.run([sys.executable, str(VALIDATOR), '--json', str(report)],
                            capture_output=True, text=True)
    assert passed.returncode == 0, passed.stdout[-2000:] + passed.stderr[-2000:]
    document = json.loads(report.read_text(encoding='utf-8'))
    assert document['verdict'] == 'R3_QUALIFIED'
    assert document['control_fail_count'] == 0
    assert document['negative_control_pass_count'] == document['negative_control_count'] == 12


def test_supplementary_refusals_keep_their_documented_codes(corpus):
    examples = corpus['examples']['supplementary_examples']
    assert len(examples) == 13
    for item in examples:
        assert item['status'] == item['expected_status'], item
        if item.get('expected_code'):
            assert item['error_code'] == item['expected_code'], item


def test_example_pack_is_current(corpus):
    examples = corpus['examples']
    assert examples['journey_results']['step_failures'] == 0
    assert examples['statistics']['supplementary_failures'] == 0
    assert examples['checkpoint'] == 'P2_CP02B_R3_INTEGRATION_QUALIFICATION'
    assert examples['classification'] == 'MOCK_ONLY'
    assert examples['production_approved'] is False
