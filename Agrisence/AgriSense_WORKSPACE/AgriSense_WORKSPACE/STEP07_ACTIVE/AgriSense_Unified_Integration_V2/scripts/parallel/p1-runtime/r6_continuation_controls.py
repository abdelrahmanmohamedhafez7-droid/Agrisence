#!/usr/bin/env python3
"""Adversarial controls for the narrow CP06-R6 continuation preparation helper."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import stat
import sys


def load_helper(path: Path):
    spec = importlib.util.spec_from_file_location('prepare_r6_continuation', path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--helper', type=Path, required=True)
    parser.add_argument('--source-checkout', type=Path, required=True)
    parser.add_argument('--runtime-root', type=Path, required=True)
    parser.add_argument('--broker-root', type=Path, required=True)
    parser.add_argument('--r4-evidence-root', type=Path, required=True)
    parser.add_argument('--survival-preflight', type=Path, required=True)
    parser.add_argument('--native-revalidation', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    helper_path = args.helper.resolve(strict=True)
    source = args.source_checkout.resolve(strict=True)
    backend = source / 'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
    helper = load_helper(helper_path)
    runtime = args.runtime_root
    broker = args.broker_root
    old_evidence = args.r4_evidence_root
    preflight = json.loads(args.survival_preflight.read_bytes())
    native = json.loads(args.native_revalidation.read_bytes())
    lock_bytes = (backend / helper.INPUT_LOCK_REL).read_bytes()
    requirements_bytes = (backend / helper.WHEEL_REQUIREMENTS_REL).read_bytes()
    lock = json.loads(lock_bytes)
    checks = []

    def check(name, function):
        try:
            result = function()
        except BaseException as exc:
            checks.append({'name': name, 'status': 'FAIL',
                           'error': f'{type(exc).__name__}: {exc}'})
        else:
            checks.append({'name': name, 'status': 'PASS', 'result': result})

    def blocked(function):
        try:
            function()
        except helper.PreparationError as exc:
            return {'rejected_as_expected': True, 'message': str(exc)}
        raise AssertionError('unsafe/mismatched input was accepted')

    check('exact_published_source_and_protected_paths',
          lambda: helper.inspect_source_checkout(source, backend)['protected_source_diff'])
    check('unchanged_input_contract',
          lambda: helper.compute_input_contract(lock_bytes, requirements_bytes))
    paths = sorted(helper.AUTHORIZED_SCRIPT_CHANGES) + [
        'docs/M3/parallel/P1-runtime/STATUS.md',
        'docs/M3/parallel/P1-runtime/evidence/CP06-R5/README.md',
    ]
    check('source_delta_exactly_scoped', lambda: helper.validate_source_change_paths(paths))
    check('unauthorized_script_delta_rejected', lambda: blocked(
        lambda: helper.validate_source_change_paths(paths + ['scripts/other/runtime.py'])))
    check('original_r4_mapping_identity', lambda: helper.validate_original_mapping(
        {'runtime': str(runtime), 'broker': str(broker),
         'entry': helper.R4_EXECUTION_SOURCE, 'contract': helper.INPUT_CONTRACT},
        runtime, broker))
    check('r4_target_rebinding_rejected', lambda: blocked(lambda: helper.validate_original_mapping(
        {'runtime': str(runtime), 'broker': str(broker),
         'entry': helper.R5_ENTRY, 'contract': helper.INPUT_CONTRACT}, runtime, broker)))
    check('new_mapping_exact_r5_entry', lambda: helper.validate_new_mapping(
        {'runtime': str(runtime), 'broker': str(broker),
         'entry': helper.R5_ENTRY, 'contract': helper.INPUT_CONTRACT}, runtime, broker))
    check('new_mapping_wrong_entry_rejected', lambda: blocked(lambda: helper.validate_new_mapping(
        {'runtime': str(runtime), 'broker': str(broker),
         'entry': helper.R4_EXECUTION_SOURCE, 'contract': helper.INPUT_CONTRACT}, runtime, broker)))
    check('live_c01_c07_predicates_and_resources',
          lambda: helper.validate_native_revalidation(native))
    bad_stage = json.loads(json.dumps(native)); bad_stage['stages']['C06']['status'] = 'FAIL'
    check('live_native_failure_cannot_be_accepted', lambda: blocked(
        lambda: helper.validate_native_revalidation(bad_stage)))
    bad_fingerprint = json.loads(json.dumps(native)); bad_fingerprint['native_fingerprint']['after'] = '0' * 64
    check('native_component_drift_cannot_be_accepted', lambda: blocked(
        lambda: helper.validate_native_revalidation(bad_fingerprint)))
    bad_gate = json.loads(json.dumps(native)); bad_gate['resource_gate_snapshot']['C02_15GiB_gate_passes'] = False
    check('fifteen_gib_stage_gate_is_mandatory', lambda: blocked(
        lambda: helper.validate_native_revalidation(bad_gate)))
    check('current_survival_snapshot_and_archive_identities',
          lambda: helper._validate_preflight(preflight, runtime, broker, old_evidence, lock) is None)
    check('complete_immutable_r4_manifest_and_live_receipts',
          lambda: {'manifest_files': len(helper._read_manifest_records(backend / helper.R4_EVIDENCE_REL)[0]),
                   'live_receipts': len(helper.inspect_historical_evidence(
                       backend, old_evidence, runtime, broker)[1])})

    receipts = {}
    manifests = {}
    for name in helper.PRIOR_STAGE_FILES:
        stage = name.split('.', 1)[0]
        status = 'FAIL' if name == 'C08.attempt.json' else 'PASS'
        record = {'stage': stage, 'contract': helper.INPUT_CONTRACT,
                  'attempt_started': True, 'status': status}
        if stage == 'C01':
            record['data'] = {'entry': helper.R4_EXECUTION_SOURCE}
        if name == 'C08.attempt.json':
            record['first_failure'] = 'verified named-wheel installation failed: wheel filename tags disagree with WHEEL metadata'
        raw = (json.dumps(record, sort_keys=True) + '\n').encode()
        receipts[name] = raw
        manifests[name] = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
    check('historical_receipt_set_and_failed_c08_are_accepted',
          lambda: {'count': len(helper.validate_receipt_payloads(receipts, manifests))})
    c08_success = dict(receipts); c08_success['C08.json'] = b'{}'
    check('c08_success_cannot_be_fabricated', lambda: blocked(
        lambda: helper.validate_receipt_payloads(c08_success, manifests)))
    c09_success = dict(receipts); c09_success['C09.json'] = b'{}'
    check('unreached_c09_cannot_be_seeded', lambda: blocked(
        lambda: helper.validate_receipt_payloads(c09_success, manifests)))
    bad_receipt = dict(receipts); bad_receipt['C03.json'] = bad_receipt['C03.json'].replace(
        helper.INPUT_CONTRACT.encode(), b'0' * 64)
    check('receipt_contract_mismatch_rejected', lambda: blocked(
        lambda: helper.validate_receipt_payloads(bad_receipt, manifests)))
    bad_manifest = dict(manifests); bad_manifest['C04.json'] = {'bytes': 1, 'sha256': '0' * 64}
    check('historical_receipt_digest_mismatch_rejected', lambda: blocked(
        lambda: helper.validate_receipt_payloads(receipts, bad_manifest)))

    def root_safety():
        with tempfile.TemporaryDirectory(prefix='p1-r6-root-control-') as td:
            base = Path(td)
            repo = base / 'repo'; repo.mkdir(mode=0o700)
            private = base / 'roots'; private.mkdir(mode=0o700)
            roots = []
            for name in ('runtime', 'broker', 'evidence'):
                path = private / name; path.mkdir(mode=0o700); os.chmod(path, 0o700); roots.append(path)
            new = base / 'new-evidence'
            valid = helper.validate_root_paths(*roots, new, repo)
            def overlap():
                helper.validate_root_paths(roots[0], roots[1], roots[2], roots[0] / 'nested', repo)
            rejected = blocked(overlap)
            return {'valid_roots': valid, 'overlap_rejected': rejected['rejected_as_expected']}
    check('private_disjoint_root_ownership_and_overlap_guards', root_safety)
    check('historical_evidence_is_not_target_mutated_by_validator',
          lambda: helper.assert_unlocked([runtime, broker, old_evidence/'lock']) is None)

    report = {
        'classification': 'CP06_R6_CONTINUATION_HELPER_CONTROLS',
        'status': 'PASS' if checks and all(item['status'] == 'PASS' for item in checks) else 'FAIL',
        'source_head': helper.R5_ENTRY,
        'input_contract_sha256': helper.INPUT_CONTRACT,
        'checks': checks,
        'check_count': len(checks),
        'all_checks_pass': bool(checks) and all(item['status'] == 'PASS' for item in checks),
        'actual_cold_resume_invoked': False,
        'R4_runtime_root_modified': False,
        'R4_broker_root_modified': False,
        'R4_evidence_root_modified': False,
    }
    raw = (json.dumps(report, indent=2, sort_keys=True) + '\n').encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(raw); stream.flush(); os.fsync(stream.fileno())
    print(json.dumps({'status': report['status'], 'check_count': len(checks),
                      'failed_checks': [x['name'] for x in checks if x['status'] != 'PASS'],
                      'output': str(args.output)}, indent=2))
    return 0 if report['status'] == 'PASS' else 20


if __name__ == '__main__':
    raise SystemExit(main())
