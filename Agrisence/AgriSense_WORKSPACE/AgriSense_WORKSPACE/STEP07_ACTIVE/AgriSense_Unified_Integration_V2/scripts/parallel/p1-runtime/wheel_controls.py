#!/usr/bin/env python3
"""Synthetic security/regression controls for verified named-wheel installs.

These controls exercise validation and cleanup seams only.  They are not an
actual package installation; c04_wheel_proof.py performs the bounded real
CPython 3.11 installs after the implementation checkpoint is committed.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import zipfile
from datetime import datetime, timezone
from unittest.mock import patch

from verified_wheels import (
    MAX_REDIRECTS,
    WheelError,
    assert_exact_inventory,
    assert_private_directory,
    assert_raw_freeze,
    build_install_argv,
    fetch_wheel,
    install_named_wheels,
    inspect_wheel,
    parse_candidate,
    validate_install_policy,
    validate_redirect,
    validate_redirect_chain,
    verify_wheel_bytes,
    verify_wheel_compatible,
    verify_wheelhouse_contents,
    validate_installed_pins,
)

FILENAME = 'demo-1.2-py3-none-any.whl'
SOURCE = f'https://files.pythonhosted.org/packages/ab/cd/{FILENAME}'
PIN = 'demo==1.2'
TARGET_TAGS = {'py3-none-any'}


def synthetic_wheel(*, name='demo', version='1.2', filename=FILENAME,
                    tag='py3-none-any', unsafe_member=None, symlink_member=None):
    dist_info = f'{name.replace("-", "_")}-{version}.dist-info'
    metadata = f'Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n\n'
    wheel = f'Wheel-Version: 1.0\nGenerator: CP06-R3-control\nRoot-Is-Purelib: true\nTag: {tag}\n\n'
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f'{dist_info}/METADATA', metadata)
        archive.writestr(f'{dist_info}/WHEEL', wheel)
        archive.writestr(f'{name.replace("-", "_")}.py', 'VALUE = 1\n')
        if unsafe_member is not None:
            archive.writestr(unsafe_member, 'escape\n')
        if symlink_member is not None:
            info = zipfile.ZipInfo(symlink_member)
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, '../outside.txt')
    return stream.getvalue()


def candidate_for(data, *, filename=FILENAME, pin=PIN, url=None, expected_bytes=None):
    return {
        'pin': pin,
        'url': url or f'https://files.pythonhosted.org/packages/ab/cd/{filename}',
        'filename': filename,
        'sha256': hashlib.sha256(data).hexdigest(),
        **({'bytes': expected_bytes} if expected_bytes is not None else {}),
    }


def put_private(path, data):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)
    return Path(path)


def tag_probe_runner(candidate, *, pip_failure=False):
    def run(argv, timeout):
        if '-c' in argv:
            code = argv[argv.index('-c') + 1]
            if 'sys_tags' in code:
                return json.dumps({'implementation': 'cpython', 'version': [3, 11, 2],
                                   'tags': sorted(TARGET_TAGS)}).encode()
            if 'importlib.metadata' in code:
                return json.dumps([{'name': candidate['name'], 'version': candidate['version'],
                                    'direct_url': None}]).encode()
        if 'install' in argv:
            if pip_failure:
                raise WheelError('synthetic pip install exit 1')
            return b'synthetic install success'
        raise AssertionError(f'unexpected synthetic runner command: {argv!r}')
    return run


def main():
    results = {}
    def check(name, function, expect=None):
        try:
            value = function()
        except BaseException as exc:
            results[name] = {'pass': expect is not None and expect in str(exc),
                             'synthetic': True, 'actual': f'{type(exc).__name__}: {exc}'}
        else:
            results[name] = {'pass': expect is None and bool(value),
                             'synthetic': True, 'actual': str(value)}

    with tempfile.TemporaryDirectory(prefix='p1-wheel-controls-') as temp:
        root = Path(temp) / 'private-root'
        root.mkdir(mode=0o700)
        os.chmod(root, 0o700)
        good = synthetic_wheel()
        raw = candidate_for(good, expected_bytes=len(good))
        candidate = parse_candidate(raw)
        wheelhouse = root / 'wheelhouse'
        wheelhouse.mkdir(mode=0o700)
        path = put_private(wheelhouse / FILENAME, good)

        check('incorrect_sha256', lambda: verify_wheel_bytes(path, dict(candidate, sha256='0' * 64), wheelhouse=wheelhouse), 'SHA-256 mismatch')
        corrupt_house = root / 'corrupt-house'
        corrupt_house.mkdir(mode=0o700)
        corrupt = put_private(corrupt_house / FILENAME, good[:-1] + bytes([good[-1] ^ 1]))
        check('corrupt_wheel_bytes', lambda: verify_wheel_bytes(corrupt, candidate_for(good), wheelhouse=corrupt_house), 'SHA-256 mismatch')
        bad_filename = dict(raw, filename='demo-1.2-cp311-cp311-manylinux_2_17_x86_64.whl')
        check('incorrect_locked_filename', lambda: parse_candidate(bad_filename), 'URL filename does not match')

        wrong_name_bytes = synthetic_wheel(name='not-demo')
        wrong_name = candidate_for(wrong_name_bytes)
        wrong_name_path = put_private(wheelhouse / 'wrong-name.whl', wrong_name_bytes)
        check('incorrect_distribution_name', lambda: inspect_wheel(wrong_name_path, candidate), 'METADATA name')
        wrong_version_bytes = synthetic_wheel(version='9.9')
        wrong_version_path = put_private(wheelhouse / 'wrong-version.whl', wrong_version_bytes)
        check('incorrect_distribution_version', lambda: inspect_wheel(wrong_version_path, candidate), 'METADATA version')

        bad_origin = dict(raw, url='https://example.invalid/packages/ab/' + FILENAME)
        check('unapproved_origin', lambda: parse_candidate(bad_origin), 'unapproved wheel origin')
        check('unapproved_cross_origin_redirect', lambda: validate_redirect(SOURCE, 'https://example.invalid/packages/ab/' + FILENAME, filename=FILENAME), 'unapproved wheel origin')
        check('same_origin_expected_filename_redirect', lambda: validate_redirect(SOURCE, 'https://files.pythonhosted.org/packages/ef/01/' + FILENAME, filename=FILENAME))
        long_chain = [{'from': SOURCE, 'to': f'https://files.pythonhosted.org/packages/ab/{n}/{FILENAME}', 'filename': FILENAME} for n in range(MAX_REDIRECTS + 1)]
        check('redirect_limit', lambda: validate_redirect_chain(long_chain), 'redirect limit')

        class FakeResponse:
            status = 200
            def __init__(self, headers):
                self.headers = headers
                self.stream = io.BytesIO(good)
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def geturl(self):
                return SOURCE
            def read(self, size=-1):
                return self.stream.read(size)
        class FakeOpener:
            def __init__(self, headers):
                self.headers = headers
            def open(self, request, timeout):
                return FakeResponse(self.headers)
        no_size = parse_candidate(candidate_for(good))
        fetch_root = root / 'fetch-root'
        fetch_root.mkdir(mode=0o700)
        fetch_house = fetch_root / 'wheelhouse'
        fetch_house.mkdir(mode=0o700)
        with patch('verified_wheels.build_opener', lambda handler: FakeOpener({'Content-Length': str(len(good))})):
            fetch_receipt = fetch_wheel(no_size, fetch_house, fetch_root, min_free_bytes=0)
        check('https_content_length_recorded_and_matched', lambda: (
            fetch_receipt['declared_bytes'] == len(good)
            and fetch_receipt['actual_bytes'] == len(good)
            and fetch_receipt['size_source'] == 'HTTPS_Content-Length'))
        missing_size_house = fetch_root / 'missing-size-house'
        missing_size_house.mkdir(mode=0o700)
        with patch('verified_wheels.build_opener', lambda handler: FakeOpener({})):
            check('unlocked_size_requires_content_length', lambda: fetch_wheel(
                no_size, missing_size_house, fetch_root, min_free_bytes=0), 'no Content-Length')
        mismatch_house = fetch_root / 'mismatch-house'
        mismatch_house.mkdir(mode=0o700)
        with patch('verified_wheels.build_opener', lambda handler: FakeOpener({'Content-Length': str(len(good) + 1)})):
            check('content_length_mismatch_rejected', lambda: fetch_wheel(
                no_size, mismatch_house, fetch_root, min_free_bytes=0), 'byte count differs')

        unsafe_dir = root / 'unsafe-dir'
        unsafe_dir.mkdir(mode=0o700)
        link = root / 'wheelhouse-link'
        link.symlink_to(unsafe_dir, target_is_directory=True)
        check('unsafe_wheelhouse_symlink', lambda: assert_private_directory(link), 'unsafe wheelhouse/target directory')
        unsafe_bytes = synthetic_wheel(unsafe_member='../outside.txt')
        unsafe_path = put_private(wheelhouse / 'unsafe.whl', unsafe_bytes)
        check('unsafe_archive_path', lambda: inspect_wheel(unsafe_path, candidate), 'unsafe wheel archive path')
        dot_path = put_private(wheelhouse / 'dot-path.whl',
                               synthetic_wheel(unsafe_member='demo/./payload.py'))
        check('normalized_dot_archive_path', lambda: inspect_wheel(dot_path, candidate), 'unsafe wheel archive path')
        symlink_path = put_private(wheelhouse / 'symlink.whl',
                                   synthetic_wheel(symlink_member='demo-link'))
        check('archive_symlink_rejected', lambda: inspect_wheel(symlink_path, candidate), 'non-regular member')

        surprise_house = root / 'surprise-house'
        surprise_house.mkdir(mode=0o700)
        put_private(surprise_house / FILENAME, good)
        put_private(surprise_house / 'extra-9.9-py3-none-any.whl', b'not-a-wheel')
        check('unexpected_wheelhouse_candidate', lambda: verify_wheelhouse_contents(surprise_house, [FILENAME]), 'candidate set mismatch')

        incompatible_name = 'demo-1.2-cp999-cp999-manylinux_2_17_x86_64.whl'
        incompatible_bytes = synthetic_wheel(filename=incompatible_name, tag='cp999-cp999-manylinux_2_17_x86_64')
        incompatible = candidate_for(incompatible_bytes, filename=incompatible_name)
        incompatible_path = put_private(wheelhouse / incompatible_name, incompatible_bytes)
        metadata = inspect_wheel(incompatible_path, incompatible)
        check('incompatible_target_tag', lambda: verify_wheel_compatible(parse_candidate(incompatible), metadata, TARGET_TAGS), 'incompatible wheel tag')

        mismatch_name = 'demo-1.2-cp311-cp311-manylinux_2_17_x86_64.whl'
        mismatch_bytes = synthetic_wheel(filename=mismatch_name, tag='py3-none-any')
        mismatch_candidate = candidate_for(mismatch_bytes, filename=mismatch_name)
        mismatch_path = put_private(wheelhouse / mismatch_name, mismatch_bytes)
        check('non_exception_filename_wheel_tag_mismatch_rejected',
              lambda: inspect_wheel(mismatch_path, mismatch_candidate),
              'wheel filename tags disagree with WHEEL metadata')

        valid_text = f'{PIN} --hash=sha256:{candidate["sha256"]}\n'
        requirements = root / 'requirements.txt'
        valid_argv = build_install_argv('/synthetic/python', wheelhouse, requirements)
        check('named_pin_hash_requirements_accepted', lambda: validate_install_policy(valid_argv, valid_text, wheelhouse))
        check('direct_url_requirement_rejected', lambda: validate_install_policy(valid_argv, f'demo @ {SOURCE}#sha256:{candidate["sha256"]}\n', wheelhouse), 'only exact named pins')
        check('wheel_path_requirement_rejected', lambda: validate_install_policy(valid_argv, f'/tmp/{FILENAME}\n', wheelhouse), 'only exact named pins')
        check('missing_hash_enforcement_rejected', lambda: validate_install_policy([x for x in valid_argv if x != '--require-hashes'], valid_text, wheelhouse), 'missing required flags: --require-hashes')
        check('missing_isolated_mode_rejected', lambda: validate_install_policy([x for x in valid_argv if x != '--isolated'], valid_text, wheelhouse), 'missing required flags: --isolated')
        check('missing_no_index_rejected', lambda: validate_install_policy([x for x in valid_argv if x != '--no-index'], valid_text, wheelhouse), 'missing required flags: --no-index')
        check('missing_private_find_links_rejected', lambda: validate_install_policy([x for x in valid_argv if x not in ('--find-links', str(wheelhouse))], valid_text, wheelhouse), 'missing required flags: --find-links')

        check('actual_freeze_mismatch', lambda: assert_raw_freeze(b'demo @ https://example.invalid/demo.whl\n', b'demo==1.2\n'), 'raw freeze bytes mismatch')
        historical = b'meson @ https://files.pythonhosted.org/packages/ab/cd/meson-1.9.2-py3-none-any.whl#sha256=' + b'0' * 64 + b'\n'
        check('historical_direct_url_freeze_substitution', lambda: assert_raw_freeze(historical, b'meson==1.9.2\n'), 'raw freeze bytes mismatch')
        check('unexpected_installed_distribution', lambda: assert_exact_inventory(
            [{'name': 'demo', 'version': '1.2'}, {'name': 'extra', 'version': '9.9'}], [PIN]),
            'installed distribution inventory mismatch')
        check('named_install_rejects_direct_url_metadata', lambda: validate_installed_pins(
            [{'name': 'demo', 'version': '1.2',
              'direct_url': {'url': SOURCE, 'archive_info': {'hashes': {'sha256': candidate['sha256']}}}}],
            [candidate]), 'direct_url.json')

        install_root = root / 'install-root'
        install_root.mkdir(mode=0o700)
        def fixture_fetch(record, wh, target, min_free, *, declared_bytes=None):
            put_private(wh / record['filename'], good)
            size = len(good) if declared_bytes is None else declared_bytes
            return {'final_url': record['url'], 'redirect_chain': [], 'attempts': 1,
                    'status': 'SYNTHETIC_FIXTURE', 'declared_bytes': size,
                    'size_source': 'synthetic_fixture'}
        fail_runner = tag_probe_runner(candidate, pip_failure=True)
        wrong_size_raw = candidate_for(good, expected_bytes=len(good) + 1)
        def wrong_recorded_size_rejected():
            try:
                install_named_wheels('/synthetic/python', [wrong_size_raw], install_root,
                                     tag_probe_runner(candidate), min_free_bytes=0,
                                     fetcher=lambda record, wh, target, floor:
                                         fixture_fetch(record, wh, target, floor,
                                                       declared_bytes=len(good)))
            except WheelError as exc:
                if 'size differs from locked candidate' not in str(exc):
                    raise
                return not list(install_root.iterdir())
            raise AssertionError('wheel with a mismatched recorded size unexpectedly passed')
        check('locked_recorded_size_mismatch_rejected', wrong_recorded_size_rejected)

        def failed_install_cleans():
            try:
                install_named_wheels('/synthetic/python', [raw], install_root, fail_runner,
                                     min_free_bytes=0, fetcher=fixture_fetch)
            except WheelError as exc:
                if 'synthetic pip install exit 1' not in str(exc):
                    raise
                return not list(install_root.iterdir())
            raise AssertionError('synthetic pip failure unexpectedly passed')
        check('failed_install_cleans_private_wheelhouse', failed_install_cleans)

        def interrupt_fetch(record, wh, target, min_free):
            put_private(wh / (record['filename'] + '.part'), b'partial')
            raise KeyboardInterrupt('synthetic acquisition interruption')
        def interrupted_install_cleans():
            try:
                install_named_wheels('/synthetic/python', [raw], install_root, fail_runner,
                                     min_free_bytes=0, fetcher=interrupt_fetch)
            except KeyboardInterrupt:
                return not list(install_root.iterdir())
            raise AssertionError('synthetic interruption unexpectedly passed')
        check('interrupted_acquisition_cleans_private_wheelhouse', interrupted_install_cleans)
        def interrupted_pip_install_cleans():
            normal_runner = tag_probe_runner(candidate)
            def interrupt_runner(argv, timeout):
                if 'install' in argv:
                    raise KeyboardInterrupt('synthetic pip installation interruption')
                return normal_runner(argv, timeout)
            try:
                install_named_wheels('/synthetic/python', [raw], install_root,
                                     interrupt_runner, min_free_bytes=0,
                                     fetcher=fixture_fetch)
            except KeyboardInterrupt:
                return not list(install_root.iterdir())
            raise AssertionError('synthetic pip interruption unexpectedly passed')
        check('interrupted_pip_install_cleans_private_wheelhouse', interrupted_pip_install_cleans)

        check('insufficient_staging_storage_blocks', lambda: install_named_wheels(
            '/synthetic/python', [raw], install_root, tag_probe_runner(candidate),
            min_free_bytes=1 << 90, fetcher=fixture_fetch), 'insufficient storage')

    record = {
        'classification': 'SYNTHETIC_WHEEL_HELPER_CONTROLS_NOT_ACTUAL_INSTALLATION_OR_QUALIFICATION',
        'recorded_utc': datetime.now(timezone.utc).isoformat(),
        'controls': results,
        'passed': sum(1 for item in results.values() if item['pass']),
        'failed': sum(1 for item in results.values() if not item['pass']),
        'control_count': len(results),
        'actual_positive_install_control': 'Run separately by c04_wheel_proof.py after implementation commit',
    }
    print(json.dumps(record, indent=2, sort_keys=True))
    return 0 if record['failed'] == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
