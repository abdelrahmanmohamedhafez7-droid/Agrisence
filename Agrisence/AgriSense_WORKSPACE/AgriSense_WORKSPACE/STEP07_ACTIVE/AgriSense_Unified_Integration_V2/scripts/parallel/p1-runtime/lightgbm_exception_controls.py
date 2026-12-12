#!/usr/bin/env python3
"""Read-only positive/negative controls for the CP06-R5 exact LightGBM tag exception.

The actual CPython installation is performed separately through
``install_named_wheels``.  This control script verifies that exception
eligibility remains bound to the locked bytes and that both independently
supported target tag sets are required; it never installs a package.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

from verified_wheels import (
    WheelError,
    inspect_wheel,
    parse_candidate,
    probe_target_tags,
    verify_wheel_bytes,
    verify_wheel_compatible,
)

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / 'docs/M3/parallel/P1-runtime'
EXPECTED_PIN = 'lightgbm==4.6.0'
EXPECTED_FILENAME_TAG = 'py3-none-manylinux_2_28_x86_64'
EXPECTED_WHEEL_TAG = 'py3-none-linux_x86_64'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wheel', type=Path, required=True)
    parser.add_argument('--target-python', type=Path, required=True)
    args = parser.parse_args()
    wheel = args.wheel.resolve(strict=True)
    target_python = args.target_python.resolve(strict=True)
    lock_bytes = (DOC / 'RECOVERY_INPUT_LOCK.json').read_bytes()
    lock = json.loads(lock_bytes)
    package = next(item for item in lock['packages'] if item['pin'] == EXPECTED_PIN)
    provenance = package['provenance']
    raw = {
        'pin': package['pin'],
        'url': provenance['url'],
        'filename': provenance['filename'],
        'sha256': provenance['archive_info']['hashes']['sha256'],
    }
    candidate = parse_candidate(raw)
    byte_record = verify_wheel_bytes(wheel, candidate)
    metadata = inspect_wheel(wheel, candidate)

    def runner(argv, timeout):
        completed = subprocess.run(argv, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, timeout=timeout, check=False)
        if completed.returncode:
            raise RuntimeError(
                f'target tag probe exited {completed.returncode}: '
                f'{completed.stderr.decode(errors="replace")[-1000:]}')
        return completed.stdout

    target = probe_target_tags(target_python, runner)
    compatible = verify_wheel_compatible(candidate, metadata, target['tags'])
    filename_tags = set(metadata['filename_tags'])
    wheel_tags = set(metadata['wheel_tags'])
    target_filename = sorted(filename_tags & target['tags'])
    target_wheel = sorted(wheel_tags & target['tags'])
    if (target['version'] != [3, 12, 12]
            or filename_tags != {EXPECTED_FILENAME_TAG}
            or wheel_tags != {EXPECTED_WHEEL_TAG}
            or not filename_tags <= target['tags']
            or not wheel_tags <= target['tags']):
        raise SystemExit('exact archive or CPython 3.12.12 target-tag precondition failed')
    exception_receipt = metadata.get('tag_mismatch_exception')
    if not exception_receipt:
        raise SystemExit('exact locked archive did not produce the bound exception receipt')

    results = {}

    def expect_rejection(name, function, expected_message):
        try:
            function()
        except WheelError as exc:
            matched = expected_message in str(exc)
            results[name] = {
                'pass': matched,
                'expected_rejection': expected_message,
                'observed': f'{type(exc).__name__}: {exc}',
            }
        else:
            results[name] = {
                'pass': False,
                'expected_rejection': expected_message,
                'observed': 'candidate unexpectedly accepted',
            }

    # The filename and source URL must remain exactly the one in the input lock.
    changed_url = dict(raw, url=(
        'https://files.pythonhosted.org/packages/99/99/' + raw['filename']))
    expect_rejection(
        'wrong_provenance_url_remains_strict',
        lambda: inspect_wheel(wheel, changed_url),
        'wheel filename tags disagree with WHEEL metadata')

    changed_filename = 'lightgbm-4.6.0-py3-none-manylinux_2_17_x86_64.whl'
    expect_rejection(
        'wrong_filename_tag_set_remains_strict',
        lambda: inspect_wheel(wheel, dict(
            raw, filename=changed_filename,
            url='https://files.pythonhosted.org/packages/42/86/' + changed_filename)),
        'wheel filename tags disagree with WHEEL metadata')

    expect_rejection(
        'wrong_canonical_distribution_remains_strict',
        lambda: inspect_wheel(wheel, dict(raw, pin='other-lightgbm==4.6.0')),
        'wheel METADATA name does not match')
    expect_rejection(
        'wrong_version_remains_strict',
        lambda: inspect_wheel(wheel, dict(raw, pin='lightgbm==4.6.1')),
        'wheel METADATA version does not match')
    expect_rejection(
        'wrong_archive_hash_remains_strict',
        lambda: inspect_wheel(wheel, dict(raw, sha256='0' * 64)),
        'wheel filename tags disagree with WHEEL metadata')
    expect_rejection(
        'wrong_archive_size_remains_strict',
        lambda: inspect_wheel(wheel, dict(raw, bytes=byte_record['bytes'] - 1)),
        'wheel filename tags disagree with WHEEL metadata')

    # Modify only the WHEEL text while retaining its two declared tags.  The
    # changed archive must fail rather than inherit the exact-artifact exception.
    with tempfile.TemporaryDirectory(prefix='p1-r5-wheel-metadata-control-') as temp:
        tampered = Path(temp) / raw['filename']
        with zipfile.ZipFile(wheel, 'r') as source, zipfile.ZipFile(tampered, 'w') as target_zip:
            for info in source.infolist():
                data = source.read(info.filename)
                if info.filename.endswith('.dist-info/WHEEL'):
                    original = b'Generator: scikit-build-core 0.10.7'
                    assert original in data
                    data = data.replace(original, b'Generator: scikit-build-core 0.10.8', 1)
                target_zip.writestr(info, data)
        os.chmod(tampered, 0o600)
        expect_rejection(
            'changed_raw_wheel_metadata_remains_strict',
            lambda: inspect_wheel(tampered, candidate),
            'wheel filename tags disagree with WHEEL metadata')
        results['changed_wheel_metadata_bytes'] = {
            'pass': hashlib.sha256(tampered.read_bytes()).hexdigest() != candidate['sha256'],
            'original_archive_sha256': candidate['sha256'],
            'tampered_archive_sha256': hashlib.sha256(tampered.read_bytes()).hexdigest(),
            'temporary_archive_removed': True,
        }

    expect_rejection(
        'filename_tag_must_be_target_supported',
        lambda: verify_wheel_compatible(
            candidate, metadata, wheel_tags & target['tags']),
        'incompatible filename tag for exact LightGBM candidate')
    expect_rejection(
        'internal_wheel_tag_must_be_target_supported',
        lambda: verify_wheel_compatible(
            candidate, metadata, filename_tags & target['tags']),
        'incompatible WHEEL metadata tag for exact LightGBM candidate')

    record = {
        'classification': 'READ_ONLY_EXACT_ARTIFACT_EXCEPTION_CONTROLS_NOT_INSTALLATION_OR_QUALIFICATION',
        'recorded_utc': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
        'input_lock_sha256': hashlib.sha256(lock_bytes).hexdigest(),
        'archive': {
            'pin': candidate['pin'], 'canonical_name': candidate['canonical_name'],
            'version': candidate['version'], 'url': candidate['url'],
            'filename': candidate['filename'], 'bytes': byte_record['bytes'],
            'sha256': byte_record['sha256'],
            'filename_tags': metadata['filename_tags'],
            'wheel_metadata_tags': metadata['wheel_tags'],
            'strict_tag_intersection': sorted(filename_tags & wheel_tags),
            'wheel_metadata_sha256': exception_receipt['wheel_metadata_sha256'],
            'exception_receipt': exception_receipt,
        },
        'target': {
            'python': str(target_python), 'implementation': target['implementation'],
            'version': target['version'], 'target_tag_count': len(target['tags']),
            'filename_tags_supported': target_filename,
            'wheel_metadata_tags_supported': target_wheel,
            'verify_wheel_compatible_result': compatible,
        },
        'controls': results,
        'passed': sum(bool(item.get('pass')) for item in results.values()),
        'failed': sum(not bool(item.get('pass')) for item in results.values()),
        'control_count': len(results),
        'wheel_installed': False,
        'wheel_payload_executed': False,
    }
    print(json.dumps(record, indent=2, sort_keys=True))
    return 0 if record['failed'] == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
