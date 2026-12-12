#!/usr/bin/env python3
"""Prepare a source-bound CP06-R6 resume without rewriting any R4 evidence.

This narrow helper validates the authenticated R5 checkout, the original R4
mapping and receipts, the immutable input contract, current native revalidation,
and private/disjoint roots. It then creates a new evidence root containing exact
R4 receipts as driver priors and a new R5-bound target.json. It does not run the
recovery driver, declare a stage successful, or mutate R4 runtime/broker/evidence.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from datetime import datetime, timezone

R4_EXECUTION_SOURCE = '80566961087b781c12fe86725f4d2ade1109ed22'
R5_ENTRY = 'bf8be024da552d4455674273b5379ebc194d198a'
R5_TREE = '9ac95716668364dabe51be9fa28deec92fffca0a'
R5_PARENT = '3ce20934f233f597e012716e7cbadc412b8ae3c3'
C01_BASE = '0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f'
INPUT_CONTRACT = '52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a'
RUNTIME_REL = 'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
R4_EVIDENCE_REL = 'docs/M3/parallel/P1-runtime/evidence/CP06-R4'
INPUT_LOCK_REL = 'docs/M3/parallel/P1-runtime/RECOVERY_INPUT_LOCK.json'
WHEEL_REQUIREMENTS_REL = 'docs/M3/parallel/P1-runtime/RECOVERY_WHEELS.requirements.txt'

PRIOR_STAGE_FILES = tuple(
    f'C{stage:02}{suffix}'
    for stage in range(1, 8)
    for suffix in ('.attempt.json', '.json')
) + ('C08.attempt.json',)
PRIOR_SNAPSHOT_FILES = PRIOR_STAGE_FILES + (
    'target.json',
    'C08-install-progress.json',
    'C09-C13-not-reached.json',
    'evidence-manifest.json',
)
R4_ROOT_FILES = set(PRIOR_STAGE_FILES) | {'target.json', 'lock'}
C02_REQUIRED_BYTES = 15 * 1024**3
C08_REQUIRED_BYTES = 11 * 1024**3
AUTHORIZED_SCRIPT_CHANGES = {
    'scripts/parallel/p1-runtime/verified_wheels.py',
    'scripts/parallel/p1-runtime/wheel_controls.py',
    'scripts/parallel/p1-runtime/lightgbm_exception_controls.py',
}


class PreparationError(RuntimeError):
    """A continuation precondition failed; no target mapping may be created."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise PreparationError(message)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def compute_input_contract(lock_bytes: bytes, requirements_bytes: bytes) -> str:
    contract = sha256_bytes(lock_bytes + requirements_bytes)
    _need(contract == INPUT_CONTRACT, f'input contract mismatch: {contract}')
    return contract


def validate_original_mapping(mapping: dict, runtime: Path, broker: Path,
                              contract: str = INPUT_CONTRACT) -> dict:
    expected = {
        'runtime': str(runtime),
        'broker': str(broker),
        'entry': R4_EXECUTION_SOURCE,
        'contract': contract,
    }
    _need(mapping == expected, 'original R4 target mapping mismatch')
    return expected


def validate_new_mapping(mapping: dict, runtime: Path, broker: Path,
                         contract: str = INPUT_CONTRACT) -> dict:
    expected = {
        'runtime': str(runtime),
        'broker': str(broker),
        'entry': R5_ENTRY,
        'contract': contract,
    }
    _need(mapping == expected, 'new R5 continuation target mapping mismatch')
    return expected


def validate_source_facts(facts: dict) -> dict:
    expected = {
        'head': R5_ENTRY,
        'tree': R5_TREE,
        'parent': R5_PARENT,
        'clean': True,
        'c01_base_ancestor': True,
        'r4_execution_source_ancestor': True,
        'input_contract': INPUT_CONTRACT,
    }
    for name, value in expected.items():
        _need(facts.get(name) == value, f'published source fact mismatch: {name}')
    return expected


def validate_source_change_paths(changed_paths) -> dict:
    paths = {Path(p).as_posix().lstrip('./') for p in changed_paths}
    script_paths = {p for p in paths if p.startswith('scripts/')}
    other_paths = paths - script_paths
    _need(all(p.startswith('docs/M3/parallel/P1-runtime/') for p in other_paths),
          'unexpected source change outside P1 runtime documentation')
    _need(script_paths == AUTHORIZED_SCRIPT_CHANGES,
          f'unexpected functional source difference: {sorted(script_paths ^ AUTHORIZED_SCRIPT_CHANGES)}')
    _need(INPUT_LOCK_REL not in paths and WHEEL_REQUIREMENTS_REL not in paths,
          'immutable package input changed')
    return {'changed_path_count': len(paths),
            'authorized_script_changes': sorted(script_paths),
            'all_other_changes_confined_to_P1_runtime_docs': True}


def validate_native_revalidation(report: dict) -> dict:
    _need(report.get('classification') == 'CP06_R6_LIVE_C01_C07_PRECONTINUATION_REVALIDATION',
          'live C01-C07 revalidation report classification mismatch')
    _need(report.get('status') == 'PASS', 'live C01-C07 revalidation did not pass')
    _need(report.get('source_head') == R5_ENTRY, 'live revalidation used the wrong source')
    _need(report.get('input_contract_sha256') == INPUT_CONTRACT,
          'live revalidation used the wrong input contract')
    stages = report.get('stages')
    _need(isinstance(stages, dict), 'live revalidation stage results are missing')
    for stage in (f'C{i:02}' for i in range(1, 8)):
        _need(stages.get(stage, {}).get('status') == 'PASS',
              f'live revalidation failed or omitted {stage}')
    _need(report.get('critical_fingerprint_pre_post_equal') is True,
          'native component content changed during live revalidation')
    _need(report.get('R4_runtime_root_modified') is False,
          'live revalidation left a persistent change in the R4 runtime root')
    _need(report.get('R4_broker_root_modified') is False,
          'live revalidation modified the R4 broker root')
    _need(report.get('R4_evidence_root_modified') is False,
          'live revalidation modified the R4 evidence root')
    _need(report.get('C08_partial_inventory_consistent') is True,
          'partial C08 inventory differs from the historical R4 state')
    resources = report.get('resource_gate_snapshot', {})
    _need(resources.get('C02_15GiB_gate_passes') is True,
          'current C02 15-GiB stage gate is not met')
    _need(resources.get('C08_11GiB_gate_passes') is True,
          'current C08 11-GiB initial gate is not met')
    fingerprints = report.get('native_fingerprint', {})
    _need(fingerprints.get('before') and fingerprints.get('before') == fingerprints.get('after'),
          'native fingerprint is missing or changed across the probes')
    _need(report.get('r4_evidence_fingerprint_pre_post_equal') is True,
          'historical R4 evidence bytes changed during live probes')
    return {'status': 'PASS', 'stages': {k: stages[k]['status']
                                         for k in (f'C{i:02}' for i in range(1, 8))},
            'critical_fingerprint_pre_post_equal': True,
            'native_fingerprint': fingerprints['before']}


def validate_controls_report(report: dict) -> dict:
    _need(report.get('classification') == 'CP06_R6_CONTINUATION_HELPER_CONTROLS',
          'continuation-helper control report classification mismatch')
    _need(report.get('status') == 'PASS', 'continuation-helper controls did not pass')
    checks = report.get('checks')
    _need(isinstance(checks, list) and len(checks) >= 10,
          'continuation-helper control report has too few checks')
    failed = [item.get('name', '<unnamed>') for item in checks
              if not isinstance(item, dict) or item.get('status') != 'PASS']
    _need(not failed, f'continuation-helper control failures: {failed}')
    return {'status': 'PASS', 'check_count': len(checks),
            'all_checks_pass': True}


def validate_receipt_payloads(receipts: dict[str, bytes], manifest_records: dict,
                              contract: str = INPUT_CONTRACT) -> list[dict]:
    missing = sorted(set(PRIOR_STAGE_FILES) - set(receipts))
    _need(not missing, f'missing historical R4 receipt: {missing[0] if missing else ""}')
    _need('C08.json' not in receipts, 'unexpected C08 success receipt')
    for stage in range(9, 14):
        _need(f'C{stage:02}.json' not in receipts
              and f'C{stage:02}.attempt.json' not in receipts,
              f'unexpected C{stage:02} receipt in historical prior set')
    result = []
    for name in PRIOR_STAGE_FILES:
        raw = receipts[name]
        manifest = manifest_records.get(name)
        _need(isinstance(manifest, dict), f'R4 evidence manifest omits {name}')
        _need(manifest.get('bytes') == len(raw)
              and manifest.get('sha256') == sha256_bytes(raw),
              f'historical receipt bytes/digest mismatch: {name}')
        try:
            record = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PreparationError(f'historical receipt is not valid JSON: {name}') from exc
        stage = name.split('.', 1)[0]
        _need(record.get('stage') == stage, f'historical receipt stage mismatch: {name}')
        _need(record.get('contract') == contract, f'historical receipt contract mismatch: {name}')
        _need(record.get('attempt_started') is True,
              f'historical receipt lacks actual attempt provenance: {name}')
        expected_status = 'FAIL' if name == 'C08.attempt.json' else 'PASS'
        _need(record.get('status') == expected_status,
              f'historical receipt status mismatch: {name}')
        if stage == 'C01':
            _need(record.get('data', {}).get('entry') == R4_EXECUTION_SOURCE,
                  f'historical C01 entry mismatch: {name}')
        if name == 'C08.attempt.json':
            _need('wheel filename tags disagree with WHEEL metadata'
                  in record.get('first_failure', ''),
                  'historical C08 failure does not match the recorded LightGBM blocker')
        result.append({'path': name, 'bytes': len(raw),
                       'sha256': sha256_bytes(raw), 'status': expected_status})
    return result


def validate_root_paths(runtime: Path, broker: Path, old_evidence: Path,
                        new_evidence: Path, repo: Path, uid: int | None = None) -> dict:
    uid = os.getuid() if uid is None else uid
    repo = repo.resolve(strict=True)
    roots = {'runtime': runtime, 'broker': broker, 'old_evidence': old_evidence}
    for name, path in roots.items():
        _need(path.is_absolute() and path.resolve(strict=True) == path,
              f'unsafe or noncanonical {name} root')
        st = path.lstat()
        _need(stat.S_ISDIR(st.st_mode) and not path.is_symlink()
              and st.st_uid == uid and stat.S_IMODE(st.st_mode) == 0o700,
              f'{name} root is not a real owner-private 0700 directory')
    _need(new_evidence.is_absolute() and not new_evidence.exists()
          and not new_evidence.is_symlink(),
          'new evidence root must be an absent absolute path')
    parent = new_evidence.parent
    _need(parent.exists() and parent.resolve(strict=True) == parent,
          'new evidence root parent is unsafe')
    all_paths = list(roots.values()) + [new_evidence]
    for i, path in enumerate(all_paths):
        _need(path != repo and repo not in path.parents and path not in repo.parents,
              'a private root overlaps the source checkout')
        for other in all_paths[:i]:
            _need(path != other and path not in other.parents and other not in path.parents,
                  'private roots overlap')
    return {'private_roots_validated': True, 'roots_disjoint': True,
            'source_checkout_disjoint': True}


def assert_unlocked(paths: list[Path]) -> None:
    """Take/release nonblocking flock probes matching the published driver locks."""
    descriptors = []
    try:
        for path in paths:
            flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
            if path.is_dir():
                flags |= getattr(os, 'O_DIRECTORY', 0)
            fd = os.open(path, flags)
            descriptors.append(fd)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise PreparationError(f'active recovery lock: {path}') from exc
    finally:
        for fd in reversed(descriptors):
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)


def _processes_using_roots(roots: list[Path]) -> list[dict]:
    needles = ('recover_runtime.py', 'cold_recovery.py') + tuple(str(p) for p in roots)
    matches = []
    skip = {os.getpid(), os.getppid()}
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit() or int(proc.name) in skip:
            continue
        try:
            cmd = (proc / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace')
        except OSError:
            continue
        if any(needle in cmd for needle in needles):
            matches.append({'pid': int(proc.name), 'cmdline': cmd})
    return matches


def _git(repo: Path, *args: str) -> str:
    process = subprocess.run(['git', '-C', str(repo), *args],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if process.returncode:
        raise PreparationError(
            f'git {args!r} failed: {process.stderr.decode(errors="replace")[-1000:]}')
    return process.stdout.decode('utf-8').strip()


def inspect_source_checkout(repo: Path, backend: Path) -> dict:
    _need(repo.is_absolute() and repo.resolve(strict=True) == repo,
          'source checkout is not canonical')
    head = _git(repo, 'rev-parse', 'HEAD')
    tree = _git(repo, 'rev-parse', 'HEAD^{tree}')
    parent = _git(repo, 'rev-parse', 'HEAD^')
    status = _git(repo, 'status', '--porcelain', '--untracked-files=all')
    base_ancestor = subprocess.run(['git', '-C', str(repo), 'merge-base', '--is-ancestor',
                                    C01_BASE, head], check=False).returncode == 0
    r4_ancestor = subprocess.run(['git', '-C', str(repo), 'merge-base', '--is-ancestor',
                                  R4_EXECUTION_SOURCE, head], check=False).returncode == 0
    lock_bytes = (backend / INPUT_LOCK_REL).read_bytes()
    requirements_bytes = (backend / WHEEL_REQUIREMENTS_REL).read_bytes()
    contract = compute_input_contract(lock_bytes, requirements_bytes)
    changed = _git(repo, 'diff', '--name-only', R4_EXECUTION_SOURCE, head).splitlines()
    prefix = backend.relative_to(repo).as_posix() + '/'
    normalized = []
    for path in changed:
        _need(path.startswith(prefix), f'R4-to-R5 path outside backend: {path}')
        normalized.append(path[len(prefix):])
    delta = validate_source_change_paths(normalized)
    facts = {
        'head': head, 'tree': tree, 'parent': parent,
        'clean': not bool(status), 'c01_base_ancestor': base_ancestor,
        'r4_execution_source_ancestor': r4_ancestor,
        'input_contract': contract,
    }
    validate_source_facts(facts)
    # C01 protects the published CP06 lineage and immutable non-P1 implementation/input paths.
    protected = [
        'scripts/f02_b3_2_runtime', 'scripts/f04_broker', 'tests', 'artifacts',
        'models', 'agrisense', 'config', 'model_registry.json', 'requirements-unified.txt',
        'docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt',
        str(backend / INPUT_LOCK_REL), str(backend / WHEEL_REQUIREMENTS_REL),
    ]
    result = subprocess.run(['git', '-C', str(repo), 'diff', '--exit-code',
                            C01_BASE, head, '--', *protected],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    _need(result.returncode == 0,
          'C01 protected-source diff failed: '
          + result.stderr.decode(errors='replace')[-800:])
    return {
        'head': head, 'tree': tree, 'parent': parent, 'clean': True,
        'c01_base_ancestor': True, 'r4_execution_source_ancestor': True,
        'input_contract': contract, 'source_change_summary': delta,
        'changed_paths': normalized, 'protected_source_diff': 'PASS',
        'lock_sha256': sha256_bytes(lock_bytes),
        'wheel_requirements_sha256': sha256_bytes(requirements_bytes),
    }


def _read_manifest_records(directory: Path) -> tuple[dict, list[str]]:
    manifest_path = directory / 'evidence-manifest.json'
    manifest = json.loads(manifest_path.read_bytes())
    _need(manifest.get('evidence_set') == 'CP06-R4'
          and manifest.get('entry') == R4_EXECUTION_SOURCE,
          'CP06-R4 evidence manifest identity mismatch')
    items = manifest.get('files')
    _need(isinstance(items, list), 'CP06-R4 evidence manifest file set is missing')
    records = {}
    for item in items:
        name = item.get('path')
        _need(isinstance(name, str) and Path(name).name == name
              and name != 'evidence-manifest.json',
              f'unsafe path in historical evidence manifest: {name!r}')
        _need(name not in records, f'duplicate historical evidence manifest path: {name}')
        records[name] = item
    actual = set()
    for entry in directory.iterdir():
        _need(not entry.is_symlink(), f'symlink in immutable CP06-R4 evidence: {entry.name}')
        if entry.name == 'evidence-manifest.json':
            continue
        _need(entry.is_file(), f'non-file in immutable CP06-R4 evidence: {entry.name}')
        actual.add(entry.name)
    _need(set(records) == actual,
          f'CP06-R4 evidence manifest set mismatch: missing={sorted(actual-set(records))}, '
          f'extra={sorted(set(records)-actual)}')
    for name, record in records.items():
        path = directory / name
        raw = path.read_bytes()
        _need(record.get('bytes') == len(raw)
              and record.get('sha256') == sha256_bytes(raw),
              f'CP06-R4 evidence manifest content mismatch: {name}')
    return records, sorted(records)


def inspect_historical_evidence(source_backend: Path, old_evidence: Path,
                                runtime: Path, broker: Path) -> tuple[dict, list[dict]]:
    r4_dir = source_backend / R4_EVIDENCE_REL
    manifest_records, committed_names = _read_manifest_records(r4_dir)
    actual_names = set()
    for entry in old_evidence.iterdir():
        _need(not entry.is_symlink() and entry.is_file(),
              f'unsafe entry in live R4 evidence root: {entry.name}')
        actual_names.add(entry.name)
        st = entry.stat()
        _need(st.st_uid == os.getuid() and st.st_nlink == 1
              and stat.S_IMODE(st.st_mode) == 0o600,
              f'live R4 evidence file is not owner-private/single-link: {entry.name}')
    _need(actual_names == R4_ROOT_FILES,
          f'live R4 evidence-root set mismatch: missing={sorted(R4_ROOT_FILES-actual_names)}, '
          f'extra={sorted(actual_names-R4_ROOT_FILES)}')
    _need((old_evidence / 'lock').stat().st_size == 0,
          'R4 evidence lock file contains unexpected data')
    actual_receipts = {}
    for name in PRIOR_STAGE_FILES:
        actual = old_evidence / name
        durable = r4_dir / name
        _need(actual.is_file() and not actual.is_symlink(), f'missing actual R4 receipt: {name}')
        _need(durable.is_file() and not durable.is_symlink(), f'missing durable R4 receipt: {name}')
        actual_bytes = actual.read_bytes()
        durable_bytes = durable.read_bytes()
        _need(actual_bytes == durable_bytes, f'R4 receipt differs from committed evidence: {name}')
        actual_receipts[name] = actual_bytes
    entries = validate_receipt_payloads(actual_receipts, manifest_records)
    # Bind the original target mapping to committed R4 bytes and the original external E root.
    target_bytes = (old_evidence / 'target.json').read_bytes()
    _need(target_bytes == (r4_dir / 'target.json').read_bytes(),
          'actual R4 target.json differs from committed historical evidence')
    target = validate_original_mapping(json.loads(target_bytes), runtime, broker)
    _need('target.json' in manifest_records
          and manifest_records['target.json'].get('bytes') == len(target_bytes)
          and manifest_records['target.json'].get('sha256') == sha256_bytes(target_bytes),
          'historical target.json digest mismatch')
    for stage in range(9, 14):
        _need(f'C{stage:02}.json' not in actual_names
              and f'C{stage:02}.attempt.json' not in actual_names,
              f'unexpected historical C{stage:02} receipt')
    snapshot = []
    for name in committed_names:
        p = r4_dir / name
        raw = p.read_bytes()
        snapshot.append({'path': name, 'bytes': len(raw), 'sha256': sha256_bytes(raw)})
    return {'mapping': target, 'target_bytes': target_bytes,
            'receipts': actual_receipts, 'manifest_records': manifest_records,
            'committed_names': committed_names,
            'receipt_inventory': entries, 'additional_snapshot': snapshot,
            'r4_evidence_manifest_sha256': sha256_file(r4_dir / 'evidence-manifest.json')}, entries


def _validate_preflight(report: dict, runtime: Path, broker: Path,
                        old_evidence: Path, lock: dict) -> None:
    _need(report.get('classification') == 'READ_ONLY_R4_SURVIVAL_AND_AUTHORIZATION_PREFLIGHT',
          'R4 survival preflight classification mismatch')
    _need(report.get('input_contract_sha256') == INPUT_CONTRACT,
          'R4 survival preflight contract mismatch')
    _need(report.get('root_overlaps') is False
          and report.get('r4_roots_modified_by_this_check') is False,
          'R4 preflight root-safety or preservation failure')
    for name, path in (('R', runtime), ('Q', broker), ('E', old_evidence)):
        fact = report.get('r4_roots', {}).get(name, {})
        st = path.lstat()
        _need(fact.get('path') == str(path)
              and fact.get('device') == st.st_dev and fact.get('inode') == st.st_ino
              and fact.get('mode') == f'{stat.S_IMODE(st.st_mode):04o}'
              and fact.get('matches_R5_identity') is True,
              f'R4 {name} root differs from the R5 survival snapshot')
    archives = report.get('native_archives', [])
    expected = {item['cache_relative']: item for item in lock['archives']}
    _need(report.get('archive_count') == len(expected) == 11
          and len(archives) == len(expected),
          'R4 locked native source archive inventory is incomplete')
    for item in archives:
        name = item.get('path')
        lock_item = expected.get(name)
        _need(lock_item is not None and item.get('status') == 'PASS'
              and item.get('bytes') == lock_item.get('actual_bytes')
              and item.get('sha256') == lock_item.get('expected_sha256'),
              f'R4 locked native archive preflight mismatch: {name}')
    _need(report.get('historical_C01_C07_pass_count') == 7
          and report.get('historical_C09_C13_absent') is True,
          'R4 historical stage disposition mismatch')


def _process_matches(roots: list[Path]) -> list[dict]:
    return _processes_using_roots(roots)


def _write_new_file(path: Path, data: bytes) -> None:
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, 'wb', closefd=False) as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    st = path.lstat()
    _need(stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid()
          and st.st_nlink == 1 and stat.S_IMODE(st.st_mode) == 0o600,
          f'created receipt is not a private single-link file: {path.name}')


def _write_json(path: Path, value: dict) -> bytes:
    raw = (json.dumps(value, indent=2, sort_keys=True) + '\n').encode('utf-8')
    _write_new_file(path, raw)
    return raw


def _check_no_new_success_receipts(root: Path) -> None:
    _need(not (root / 'C08.json').exists(), 'unexpected C08 success receipt')
    for stage in range(9, 14):
        _need(not (root / f'C{stage:02}.json').exists()
              and not (root / f'C{stage:02}.attempt.json').exists(),
              f'unexpected C{stage:02} receipt')


def prepare(source_checkout: Path, runtime: Path, broker: Path, old_evidence: Path,
            new_evidence: Path, preflight_path: Path, native_report_path: Path,
            controls_path: Path) -> dict:
    source_checkout = source_checkout.resolve(strict=True)
    backend = source_checkout / RUNTIME_REL
    _need(backend.is_dir(), 'active backend is missing from exact R5 checkout')
    source = inspect_source_checkout(source_checkout, backend)
    lock_bytes = (backend / INPUT_LOCK_REL).read_bytes()
    requirements_bytes = (backend / WHEEL_REQUIREMENTS_REL).read_bytes()
    contract = compute_input_contract(lock_bytes, requirements_bytes)
    _need(contract == source['input_contract'] == INPUT_CONTRACT,
          'source checkout input contract changed during preparation')
    lock = json.loads(lock_bytes)
    preflight = json.loads(preflight_path.read_bytes())
    _validate_preflight(preflight, runtime, broker, old_evidence, lock)
    native_report = json.loads(native_report_path.read_bytes())
    native_summary = validate_native_revalidation(native_report)
    controls_report = json.loads(controls_path.read_bytes())
    controls_summary = validate_controls_report(controls_report)
    validate_root_paths(runtime, broker, old_evidence, new_evidence, source_checkout)
    # The driver holds flock on these exact roots. Prove no active invocation owns any.
    matches = _process_matches([runtime, broker, old_evidence, new_evidence])
    _need(not matches, f'active cold recovery process owns a continuation root: {matches}')
    lock_paths = [runtime, broker, old_evidence / 'lock']
    assert_unlocked(lock_paths)
    evidence, receipts = inspect_historical_evidence(backend, old_evidence, runtime, broker)
    _need(evidence['mapping']['contract'] == contract,
          'R4 target mapping is not bound to the current immutable input contract')
    mapping = validate_new_mapping({'runtime': str(runtime), 'broker': str(broker),
                                    'entry': R5_ENTRY, 'contract': contract},
                                   runtime, broker, contract)
    # Recheck the actual C02 and C08 gates immediately before creating a target.
    import shutil
    c02_free = shutil.disk_usage(runtime).free
    _need(c02_free >= C02_REQUIRED_BYTES,
          f'C02 15-GiB gate no longer passes: {c02_free} bytes free')
    c08_free = shutil.disk_usage(runtime).free
    _need(c08_free >= C08_REQUIRED_BYTES,
          f'C08 11-GiB gate no longer passes: {c08_free} bytes free')
    _need(preflight.get('resources', {}).get('C08_initial_gate_passes') is True,
          'initial survival preflight did not record the C08 11-GiB gate')
    _need(not new_evidence.exists() and not new_evidence.is_symlink(),
          'new evidence root appeared during preparation')
    new_evidence.mkdir(mode=0o700)
    os.chmod(new_evidence, 0o700)
    _need(new_evidence.resolve(strict=True) == new_evidence,
          'new evidence root resolves through a symlink')
    prior_dir = new_evidence / 'prior' / 'CP06-R4'
    (new_evidence / 'prior').mkdir(mode=0o700)
    prior_dir.mkdir(mode=0o700)
    historical_dir = backend / R4_EVIDENCE_REL
    for name in evidence['committed_names'] + ['evidence-manifest.json']:
        raw = (historical_dir / name).read_bytes()
        _write_new_file(prior_dir / name, raw)
    preflight_dir = new_evidence / 'preflight'
    preflight_dir.mkdir(mode=0o700)
    _write_new_file(preflight_dir / 'r4-survival-preflight.json', preflight_path.read_bytes())
    _write_new_file(preflight_dir / 'live-c01-c07-revalidation.json', native_report_path.read_bytes())
    _write_new_file(preflight_dir / 'continuation-helper-controls.json', controls_path.read_bytes())
    # Seed the driver's top-level prior slots with the exact R4 C01-C07 receipts
    # and the actual failed C08 attempt. The copies under prior/ survive later
    # driver updates to the live stage-receipt filenames.
    for name in PRIOR_STAGE_FILES:
        _write_new_file(new_evidence / name, evidence['receipts'][name])
    target_bytes = _write_json(new_evidence / 'target.json', mapping)
    prep = {
        'classification': 'CP06-R6_CONTINUATION_PREPARATION_NOT_STAGE_SUCCESS',
        'status': 'PREPARED_NOT_INVOKED',
        'recorded_utc': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
        'authorization': {
            'issuer': 'INDEPENDENT_P1_LANE_CENTRAL',
            'directive': '17',
            'checkpoint': 'P1-04-CP06-R6',
            'narrow_source_bound_continuation': True,
        },
        'source': source,
        'original_target_mapping': evidence['mapping'],
        'new_target_mapping': mapping,
        'new_target_json_sha256': sha256_bytes(target_bytes),
        'input_contract_sha256': contract,
        'native_revalidation': native_summary,
        'native_revalidation_report_sha256': sha256_file(native_report_path),
        'continuation_helper_controls': controls_summary,
        'continuation_helper_controls_sha256': sha256_file(controls_path),
        'survival_preflight_sha256': sha256_file(preflight_path),
        'historical_prior_receipts': receipts,
        'historical_extra_snapshot': evidence['additional_snapshot'],
        'historical_R4_evidence_manifest_sha256': evidence['r4_evidence_manifest_sha256'],
        'R4_runtime_root_modified': False,
        'R4_broker_root_modified': False,
        'R4_evidence_root_modified': False,
        'seeded_successful_historical_stages': [f'C{i:02}' for i in range(1, 8)],
        'seeded_historical_C08_failure_only': True,
        'seeded_C08_success_receipt': False,
        'seeded_C09_C13_receipts': False,
        'recovery_invoked': False,
        'resource_gate_snapshot': {
            'C02_free_bytes': c02_free,
            'C02_required_bytes': C02_REQUIRED_BYTES,
            'C02_15GiB_gate_passes': True,
            'C08_free_bytes': c08_free,
            'C08_required_bytes': C08_REQUIRED_BYTES,
            'C08_11GiB_gate_passes': True,
        },
        'evidence_root': str(new_evidence),
    }
    prep_bytes = _write_json(new_evidence / 'continuation-preparation.json', prep)
    _check_no_new_success_receipts(new_evidence)
    return {**prep, 'preparation_receipt_bytes': len(prep_bytes),
            'preparation_receipt_sha256': sha256_bytes(prep_bytes)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-checkout', type=Path, required=True)
    parser.add_argument('--runtime-root', type=Path, required=True)
    parser.add_argument('--broker-root', type=Path, required=True)
    parser.add_argument('--r4-evidence-root', type=Path, required=True)
    parser.add_argument('--new-evidence-root', type=Path, required=True)
    parser.add_argument('--survival-preflight', type=Path, required=True)
    parser.add_argument('--native-revalidation', type=Path, required=True)
    parser.add_argument('--controls-report', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = prepare(args.source_checkout, args.runtime_root, args.broker_root,
                         args.r4_evidence_root, args.new_evidence_root,
                         args.survival_preflight, args.native_revalidation,
                         args.controls_report)
    except (PreparationError, OSError, ValueError) as exc:
        print(json.dumps({'status': 'BLOCKED', 'error': f'{type(exc).__name__}: {exc}'},
                         sort_keys=True), file=sys.stderr)
        return 20
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
