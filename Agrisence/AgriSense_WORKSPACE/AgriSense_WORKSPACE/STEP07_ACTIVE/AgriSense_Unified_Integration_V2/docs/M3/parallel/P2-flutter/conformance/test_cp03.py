#!/usr/bin/env python3
"""pytest wrapper for the CP03 handoff qualification.

    python -m pytest conformance/test_cp03.py -q

Three things must be true for a green CP03 run to mean anything:

* every control passes on the shipped package (a handoff guide that fails its own contract is not a
  handoff guide);
* every negative control fails on the mutated corpus with **exactly** its expected control id, so the
  controls are demonstrably able to fail;
* the exit-code contract holds and the package identity is what the documents claim.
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
VALIDATOR = HERE / 'validate_cp03.py'


def load_validator():
    spec = importlib.util.spec_from_file_location('validate_cp03', VALIDATOR)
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
    assert document['control_count'] == 25
    assert document['control_pass_count'] == 25


def test_negative_controls_are_negative(validator, corpus):
    results = validator.run_negative_controls(copy.deepcopy(corpus))
    assert len(results) == 12
    for result in results:
        assert result['result'] == 'PASS', result
        assert result['observed'] == [result['expected']], result


def test_verdict_and_flags(validator, corpus):
    document = validator.run(corpus)
    assert document['verdict'] == 'CP03_QUALIFIED'
    assert document['production_approved'] is False
    assert document['implemented_flutter_application_claimed'] is False
    assert document['checkpoint'] == 'P2_CP03_FINAL_TEAM_HANDOFF'
    assert document['package_version'] == '0.1.0'


def test_cli_exit_codes(tmp_path):
    report = tmp_path / 'cp03.json'
    process = subprocess.run([sys.executable, str(VALIDATOR), '--json', str(report)],
                             capture_output=True, text=True)
    assert process.returncode == 0, process.stdout[-2000:] + process.stderr[-2000:]
    document = json.loads(report.read_text(encoding='utf-8'))
    assert document['verdict'] == 'CP03_QUALIFIED'
    assert document['control_fail_count'] == 0
    assert document['negative_control_pass_count'] == document['negative_control_count'] == 12


def test_contract_manifest_mirror(tmp_path):
    process = subprocess.run([sys.executable, str(HERE / 'build_contract_manifest.py'), '--check'],
                             capture_output=True, text=True)
    assert process.returncode == 0, process.stdout + process.stderr


def test_guide_covers_the_required_surface(corpus):
    guide = corpus['guide']
    for index in range(1, 18):
        assert f'### M{index} —' in guide, f'milestone M{index} missing'
    for code in ('INVALID_INPUT', 'SESSION_EXPIRED', 'DUPLICATE_OPERATION'):
        assert code in guide
    assert corpus['root']['contract_categories']['development_candidate_routes']['flutter_consumable'] == 23
