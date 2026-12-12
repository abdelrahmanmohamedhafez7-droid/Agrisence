#!/usr/bin/env python3
"""Focused real C04 six-wheel proof plus isolated PEP 610 controls.

This calls Cold.pip(), the same adapter used by C04/C08/C10, but does not run
Cold.run() or any recovery stage.  The positive target is a fresh disposable
CPython 3.11 build-tools venv containing only the six locked C04 candidates.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from types import SimpleNamespace

from cold_recovery import Cold
from verified_wheels import (WheelError, assert_exact_inventory, assert_raw_freeze,
                             canonicalize_name)

ENTRY = 'e3ddb2309ec0b800d4b8e178d147ffa59cdaf11d'
ENTRY_TREE = '8fa5a76b25e03e5fd5ab449aa662b7ca8c852a6b'
EXPECTED_FREEZE_SHA256 = '60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2'
EXPECTED_PINS = [
    'meson==1.9.2', 'ninja==1.13.0', 'pip==23.0.1',
    'pkgconf==3.0.7.post0', 'pkgconfig==1.5.5', 'setuptools==66.1.1',
]
BACKEND = Path(__file__).resolve().parents[3]
DOC = BACKEND / 'docs/M3/parallel/P1-runtime'
LOCK_PATH = DOC / 'RECOVERY_INPUT_LOCK.json'
DEFAULT_OUTPUT = DOC / 'evidence/CP06-R3'


def repo_root():
    for parent in Path(__file__).resolve().parents:
        if (parent / '.git').exists():
            return parent
    raise WheelError('proof script is not inside the primary Git checkout')


def safe_env(home):
    env = os.environ.copy()
    for key in list(env):
        if key.startswith('PIP_') or key in ('PYTHONPATH', 'PYTHONHOME'):
            env.pop(key, None)
    env.update({
        'PATH': '/usr/bin:/bin', 'HOME': str(home), 'TMPDIR': str(home),
        'XDG_CACHE_HOME': str(home), 'PYTHONDONTWRITEBYTECODE': '1',
        'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1', 'GIT_TERMINAL_PROMPT': '0',
    })
    return env


def resource_snapshot(staging_root, evidence_root):
    statvfs = os.statvfs(staging_root)
    mem_available = None
    meminfo = Path('/proc/meminfo')
    if meminfo.is_file():
        for line in meminfo.read_text().splitlines():
            if line.startswith('MemAvailable:'):
                mem_available = int(line.split()[1])
                break
    affinity = sorted(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else None
    return {
        'staging_root': str(staging_root),
        'staging_free_bytes': shutil.disk_usage(staging_root).free,
        'staging_free_inodes': statvfs.f_favail,
        'evidence_free_bytes': shutil.disk_usage(evidence_root).free,
        'memory_available_kib': mem_available,
        'cpu_affinity': affinity,
        'platform': {'system': platform.system(), 'machine': platform.machine(),
                     'libc': platform.libc_ver()},
    }


def run_checked(argv, env, timeout=60, *, max_file_bytes=None):
    try:
        preexec = None
        if max_file_bytes is not None:
            def bound_file_size():
                resource.setrlimit(resource.RLIMIT_FSIZE,
                                   (max_file_bytes, max_file_bytes))
            preexec = bound_file_size
        result = subprocess.run(list(map(str, argv)), stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=timeout,
                                env=env, check=False, preexec_fn=preexec)
    except subprocess.TimeoutExpired as exc:
        output = exc.stdout or b''
        raise WheelError(f'{Path(str(argv[0])).name} exceeded {timeout}s: {output[-1200:].decode(errors="replace")}') from exc
    if result.returncode:
        raise WheelError(f'{Path(str(argv[0])).name} exit {result.returncode}: {result.stdout[-1600:].decode(errors="replace")}')
    return result.stdout


def write_exclusive(path, data):
    path = Path(path)
    if path.exists() or path.is_symlink():
        raise WheelError(f'refusing to overwrite CP06-R3 proof evidence: {path.name}')
    mode = 0o644 if isinstance(data, bytes) else 0o644
    raw = data if isinstance(data, bytes) else data.encode('utf-8')
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0), mode)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def assert_output(output):
    output = Path(output)
    allowed = DEFAULT_OUTPUT.resolve()
    if not output.is_absolute() or output.resolve() != output or output != allowed:
        raise WheelError(f'proof output must be exactly {allowed}')
    if not output.is_dir() or output.is_symlink():
        raise WheelError('proof output directory is not a real existing directory')
    return output


def git_identity(repo):
    head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=repo, capture_output=True,
                           text=True, check=True, timeout=10).stdout.strip()
    tree = subprocess.run(['git', 'rev-parse', 'HEAD^{tree}'], cwd=repo, capture_output=True,
                           text=True, check=True, timeout=10).stdout.strip()
    parent = subprocess.run(['git', 'rev-parse', 'HEAD^'], cwd=repo, capture_output=True,
                            text=True, check=True, timeout=10).stdout.strip()
    if parent != ENTRY:
        raise WheelError(f'focused proof must run after the implementation checkpoint directly based on {ENTRY}; got parent {parent}')
    if subprocess.run(['git', 'merge-base', '--is-ancestor', ENTRY, head], cwd=repo,
                      check=False, timeout=10).returncode:
        raise WheelError('published CP06-R2 entry is not an ancestor of the proof checkout')
    return {'entry': ENTRY, 'entry_tree': ENTRY_TREE, 'implementation_commit': head,
            'implementation_tree': tree, 'implementation_parent': parent}


def make_cold(runtime_root, broker_root, evidence_root, repo, env, scratch, stage):
    for root in (runtime_root, broker_root, evidence_root):
        root.mkdir(mode=0o700)
        os.chmod(root, 0o700)
    args = SimpleNamespace(prefix=runtime_root, broker=broker_root, evidence=evidence_root,
                           entry=ENTRY, input_cache=None, operation='recover')
    cold = Cold(args, repo)
    cold.scratch = Path(scratch)
    cold.env = env
    cold.stage = stage
    cold.deadline = time.monotonic() + 1800
    cold.logs = []
    return cold


def inventory_for(cold, python):
    code = '''import importlib.metadata as m,json
rows=[]
for d in m.distributions():
 name=d.metadata.get("Name")
 if not name: continue
 direct=d.read_text("direct_url.json")
 rows.append({"name":name,"version":d.version,"direct_url":json.loads(direct) if direct else None})
print(json.dumps(rows,sort_keys=True))'''
    rows = json.loads(cold.call(python, '-IB', '-c', code))
    return rows


def one_wheel_positive(lock, host_python, temp, repo, env):
    runtime = Path(temp) / 'named-positive-runtime'
    broker = Path(temp) / 'named-positive-broker'
    evidence = Path(temp) / 'named-positive-evidence'
    cold = make_cold(runtime, broker, evidence, repo, env, temp, 'NAMED_PIN_POSITIVE_CONTROL')
    venv = runtime / 'build-tools'
    cold.call(host_python, '-IB', '-m', 'venv', venv, limit=60)
    python = venv / 'bin/python'
    meson = lock['build_tool_wheel_candidates'][0]
    candidate = dict(pin=meson['pin'], url=meson['url'], filename=meson['filename'],
                     sha256=meson['sha256'], bytes=meson['bytes'],
                     expected_bytes_source='RECOVERY_INPUT_LOCK.json#build_tool_wheel_candidates',
                     historical_archive_equivalence=meson['historical_archive_equivalence'])
    installation = cold.pip(python, [candidate], root=runtime, min_free_bytes=64 * 1024**2)
    raw = cold.call(python, '-IB', '-m', 'pip', 'freeze', '--all').encode('utf-8')
    rows = inventory_for(cold, python)
    matches = [row for row in rows if canonicalize_name(row['name']) == 'meson']
    if len(matches) != 1 or matches[0]['version'] != '1.9.2' or matches[0]['direct_url'] is not None:
        raise WheelError(f'named-pin positive control has unexpected Meson metadata: {matches}')
    if not any(line == 'meson==1.9.2' for line in raw.decode('utf-8').splitlines()):
        raise WheelError(f'named-pin positive control did not freeze as meson==1.9.2: {raw!r}')
    check = cold.call(python, '-IB', '-m', 'pip', 'check')
    if 'No broken requirements found.' not in check:
        raise WheelError(f'named-pin positive control pip check failed: {check}')
    return {
        'status': 'PASS_ACTUAL_NAMED_PIN_INSTALL', 'candidate_pin': meson['pin'],
        'candidate_sha256': meson['sha256'], 'candidate_bytes': meson['bytes'],
        'installation': installation, 'raw_freeze': raw.decode('utf-8'),
        'raw_freeze_sha256': hashlib.sha256(raw).hexdigest(),
        'named_meson_freeze_line': 'meson==1.9.2',
        'direct_url_json_present_for_meson': False,
        'pip_check_output': check.strip(),
    }


def direct_url_negative(lock, host_python, temp, env):
    root = Path(temp) / 'direct-url-negative'
    root.mkdir(mode=0o700)
    os.chmod(root, 0o700)
    venv = root / 'venv'
    run_checked([host_python, '-IB', '-m', 'venv', venv], env, 60)
    python = venv / 'bin/python'
    meson = lock['build_tool_wheel_candidates'][0]
    requirement = f"{meson['pin'].split('==')[0]} @ {meson['url']}#sha256={meson['sha256']}"
    argv = [str(python), '-IB', '-m', 'pip', '--isolated', 'install',
            '--disable-pip-version-check', '--no-cache-dir', '--no-index', '--no-deps',
            '--require-hashes', '--only-binary=:all:', '--retries', '1', '--timeout', '60',
            requirement]
    output = run_checked(argv, env, 180,
                         max_file_bytes=meson['bytes'] + 4 * 1024**2)
    freeze = run_checked([python, '-IB', '-m', 'pip', 'freeze', '--all'], env, 30)
    lines = freeze.decode('utf-8').splitlines()
    direct_lines = [line for line in lines if line.lower().startswith('meson @ ')]
    if len(direct_lines) != 1 or meson['url'] not in direct_lines[0] or meson['sha256'] not in direct_lines[0]:
        raise WheelError(f'PEP 610 direct-url freeze form not reproduced: {direct_lines}')
    site = venv / 'lib/python3.11/site-packages'
    files = sorted(site.glob('meson-*.dist-info/direct_url.json'))
    if len(files) != 1:
        raise WheelError(f'PEP 610 direct_url.json inventory unexpected: {files}')
    metadata = json.loads(files[0].read_bytes())
    actual_hash = metadata.get('archive_info', {}).get('hashes', {}).get('sha256')
    if actual_hash != meson['sha256'] or metadata.get('url') != meson['url']:
        raise WheelError(f'PEP 610 direct_url.json provenance mismatch: {metadata}')
    return {
        'status': 'PASS_REPRODUCED_PEP610_DIRECT_URL_FREEZE',
        'classification': 'ISOLATED_NEGATIVE_CONTROL_ONLY_NOT_PRODUCTION_INSTALL',
        'candidate_pin': meson['pin'], 'source_url': meson['url'],
        'expected_sha256': meson['sha256'], 'direct_url_json_sha256': actual_hash,
        'direct_url_json_url': metadata['url'], 'direct_url_json_file': str(files[0]),
        'raw_freeze': freeze.decode('utf-8'),
        'raw_freeze_sha256': hashlib.sha256(freeze).hexdigest(),
        'raw_freeze_bytes': len(freeze), 'direct_url_freeze_lines': direct_lines,
        'pip_install_argv': argv, 'pip_output_sha256': hashlib.sha256(output).hexdigest(),
        'maximum_file_size_bytes': meson['bytes'] + 4 * 1024**2,
        'temporary_root_removed_by_caller': True,
    }, freeze


def c04_positive(lock, repo, identity, host_python, temp, env):
    runtime = Path(temp) / 'positive-runtime'
    broker = Path(temp) / 'positive-broker'
    evidence = Path(temp) / 'positive-evidence'
    cold = make_cold(runtime, broker, evidence, repo, env, temp, 'C04')
    candidates = [dict(pin=item['pin'], url=item['url'], filename=item['filename'],
                       sha256=item['sha256'], bytes=item['bytes'],
                       expected_bytes_source='RECOVERY_INPUT_LOCK.json#build_tool_wheel_candidates',
                       historical_archive_equivalence=item['historical_archive_equivalence'])
                  for item in lock['build_tool_wheel_candidates']]
    observed_pins = [item['pin'] for item in candidates]
    if observed_pins != EXPECTED_PINS:
        raise WheelError(f'C04 lock candidates differ from the exact six approved pins: {observed_pins}')
    expected = lock['build_tools_freeze'].encode('utf-8')
    if hashlib.sha256(expected).hexdigest() != EXPECTED_FREEZE_SHA256:
        raise WheelError('immutable expected C04 raw freeze hash changed')
    if lock['canonical']['build_tools_freeze_sha256'] != EXPECTED_FREEZE_SHA256:
        raise WheelError('canonical C04 freeze identity changed')

    identity_code = '''import json,platform,sys
from pathlib import Path
print(json.dumps({"implementation":platform.python_implementation(),"version":sys.version.split()[0],
"version_info":list(sys.version_info[:3]),"executable":sys.executable,
"executable_resolved":Path(sys.executable).resolve().as_posix(),"prefix":sys.prefix,
"base_prefix":sys.base_prefix}))'''
    host_identity = json.loads(run_checked(
        [host_python, '-IB', '-c', identity_code], env, 30).decode('utf-8'))
    if host_identity['implementation'] != 'CPython' or host_identity['version_info'][:2] != [3, 11]:
        raise WheelError(f'proof host is not CPython 3.11: {host_identity}')
    created = cold.call(host_python, '-IB', '-m', 'venv', runtime / 'build-tools', limit=60)
    python = runtime / 'build-tools/bin/python'
    interpreter = json.loads(cold.call(python, '-IB', '-c', identity_code))
    if interpreter['implementation'] != 'CPython' or interpreter['version_info'][:2] != [3, 11]:
        raise WheelError(f'C04 target is not CPython 3.11: {interpreter}')
    if Path(interpreter['prefix']) != runtime / 'build-tools':
        raise WheelError(f'C04 target venv prefix mismatch: {interpreter}')
    if interpreter['base_prefix'] != host_identity['base_prefix']:
        raise WheelError(f'C04 target base interpreter mismatch: {interpreter}')
    install = cold.pip(python, candidates, root=runtime, reinstall=True,
                       min_free_bytes=256 * 1024**2)
    if install['candidate_count'] != 6 or not install['wheelhouse_removed_after_install']:
        raise WheelError('C04 named-pin installation did not stage and clean all six candidates')
    for observed, expected_item in zip(install['candidates'], candidates):
        if (observed['pin'] != expected_item['pin'] or observed['source_url'] != expected_item['url']
                or observed['filename'] != expected_item['filename']
                or observed['expected_sha256'] != expected_item['sha256']
                or observed['actual_sha256'] != expected_item['sha256']
                or observed['expected_bytes'] != expected_item['bytes']
                or observed['locked_expected_bytes'] != expected_item['bytes']
                or observed['locked_expected_bytes_source'] != 'RECOVERY_INPUT_LOCK.json#build_tool_wheel_candidates'
                or observed['historical_archive_equivalence'] != expected_item['historical_archive_equivalence']
                or observed['actual_bytes'] != expected_item['bytes']
                or observed['archive_status'] != 'HASH_AND_SIZE_VERIFIED'
                or not observed['compatible_tags']):
            raise WheelError(f'C04 wheel receipt differs from locked candidate: {observed}')
    # Exercise the actual live C04 gate, including exact raw bytes, pip check and
    # private tool execution; this is not the complete cold-driver C04 stage.
    cold.build_tools_live()
    pip_version = cold.call(python, '-IB', '-m', 'pip', '--version').strip()
    if not pip_version.startswith('pip 23.0.1 from ') or str(runtime / 'build-tools') not in pip_version:
        raise WheelError(f'C04 pip executable resolution/version mismatch: {pip_version!r}')
    raw_freeze = cold.call(python, '-IB', '-m', 'pip', 'freeze', '--all').encode('utf-8')
    freeze_sha = assert_raw_freeze(raw_freeze, expected, EXPECTED_FREEZE_SHA256)
    if len(raw_freeze.splitlines()) != 6 or len(raw_freeze) != 96:
        raise WheelError(f'C04 raw freeze is not exactly six locked lines: {len(raw_freeze)} bytes')
    distributions = inventory_for(cold, python)
    assert_exact_inventory(distributions, EXPECTED_PINS)
    canonical_inventory = sorted(f"{canonicalize_name(row['name'])}=={row['version']}" for row in distributions)
    if canonical_inventory != lock['build_tools_freeze'].splitlines():
        raise WheelError(f'C04 installed distribution inventory differs from lock: {canonical_inventory}')
    direct_url_rows = [row for row in distributions if row['direct_url'] is not None]
    if direct_url_rows:
        raise WheelError(f'named-pin C04 install unexpectedly produced direct_url.json: {direct_url_rows}')
    tool_expectations = {'meson':'1.9.2','ninja':'1.13.0','pkgconf':'3.0.7','pkg-config':'3.0.7'}
    tool_versions = {}
    for name, version_prefix in tool_expectations.items():
        tool = runtime / 'build-tools/bin' / name
        if not tool.is_file() or not tool.resolve().is_relative_to((runtime / 'build-tools').resolve()):
            raise WheelError(f'{name} does not resolve into the disposable private C04 venv')
        version_output = cold.call(tool, '--version').strip()
        if not version_output or not version_output.splitlines()[-1].startswith(version_prefix):
            raise WheelError(f'{name} version output differs from lock: {version_output!r}')
        tool_versions[name] = {'path':str(tool),'resolved_path':str(tool.resolve()),
                               'version_output':version_output}
    pip_check = next((row for row in reversed(cold.logs)
                      if row['argv'][-3:] == ['-m','pip','check']), None)
    # Cold.call logs the argv tail.  Match by argv tokens more generally if the
    # command has an absolute interpreter prefix.
    if pip_check is None:
        pip_check = next((row for row in reversed(cold.logs)
                          if len(row['argv']) >= 4 and row['argv'][-3:] == ['pip','check']), None)
    if pip_check is None or pip_check['exit'] != 0 or 'No broken requirements found.' not in pip_check['tail']:
        raise WheelError(f'C04 pip check live result is missing or failed: {pip_check}')
    return {
        'classification':'ACTUAL_FOCUSED_C04_SIX_WHEEL_INSTALL_NOT_FULL_COLD_RECOVERY',
        'status':'PASS', 'stage':'C04', 'full_cold_driver_stage_claimed':False,
        'C05_started':False, 'C08_started':False, 'C10_started':False,
        'full_cold_recovery_tested':False, 'entry_identity':identity,
        'host_python311':host_python, 'host_interpreter_identity':host_identity,
        'venv_creation_output':created, 'venv_python_identity':interpreter,
        'candidate_count':len(candidates), 'pip_module_version_resolution':pip_version,
        'candidates':install['candidates'], 'installation':install,
        'raw_freeze_bytes':len(raw_freeze), 'raw_freeze_entries':len(raw_freeze.splitlines()),
        'raw_freeze_sha256':freeze_sha, 'raw_freeze_expected_sha256':EXPECTED_FREEZE_SHA256,
        'raw_freeze_byte_comparison':True, 'raw_freeze_file':'c04-raw-freeze.txt',
        'pip_check':{'exit':pip_check['exit'],'output':pip_check['tail']},
        'distribution_inventory':canonical_inventory,
        'direct_url_json_files_for_six_candidates':[],
        'private_tool_paths_and_versions':tool_versions,
        'cold_call_count':len(cold.logs),
        'temporary_root':str(temp), 'temporary_root_removed_after_probe':True,
        'wheelhouse_removed_after_install':install['wheelhouse_removed_after_install'],
    }, raw_freeze


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output = assert_output(args.output)
    repo = repo_root()
    identity = git_identity(repo)
    lock_bytes = LOCK_PATH.read_bytes()
    lock = json.loads(lock_bytes)
    if hashlib.sha256(lock_bytes).hexdigest() != '063eeeca0231865878beebd852491d2a57075f5e69b5b87bd9793a7ccceb1d43':
        raise WheelError('immutable RECOVERY_INPUT_LOCK.json digest changed')
    host_python = shutil.which('python3.11', path='/usr/bin:/bin')
    if not host_python:
        raise WheelError('python3.11 is unavailable on the bounded proof host')
    if platform.system() != 'Linux' or platform.machine() != 'x86_64':
        raise WheelError('bounded wheel proof requires Linux x86_64')
    candidate_names = [item['pin'] for item in lock['build_tool_wheel_candidates']]
    if candidate_names != EXPECTED_PINS:
        raise WheelError(f'locked C04 candidate set differs from required six pins: {candidate_names}')
    proof_files = ('c04-raw-freeze.txt', 'named-version-positive-freeze.txt',
                   'direct-url-negative-freeze.txt', 'c04-positive.json',
                   'named-version-positive.json', 'direct-url-negative.json',
                   'c04-proof-summary.json')
    existing = [name for name in proof_files if (output / name).exists() or (output / name).is_symlink()]
    if existing:
        raise WheelError(f'refusing to overwrite existing CP06-R3 proof files: {existing}')

    temp_path = None
    with tempfile.TemporaryDirectory(prefix='p1-cp06-r3-c04-proof-') as temp:
        temp_path = Path(temp)
        os.chmod(temp_path, 0o700)
        env = safe_env(temp_path)
        resources_before = resource_snapshot(temp_path, output)
        expected_archive_bytes = sum(item['bytes'] for item in lock['build_tool_wheel_candidates'])
        minimum_stage_bytes = 256 * 1024**2 + expected_archive_bytes
        if resources_before['staging_free_bytes'] < minimum_stage_bytes:
            raise WheelError(f'insufficient resources for bounded six-wheel proof: '
                             f"{resources_before['staging_free_bytes']} available, {minimum_stage_bytes} required")
        positive, raw_freeze = c04_positive(lock, repo, identity, host_python, temp_path, env)
        named = one_wheel_positive(lock, host_python, temp_path, repo, env)
        negative, negative_freeze = direct_url_negative(lock, host_python, temp_path, env)
        resources_after = resource_snapshot(temp_path, output)
    if temp_path.exists():
        raise WheelError('disposable C04 and PEP 610 control roots survived cleanup')
    positive['temporary_root_removed_after_probe'] = True
    named['temporary_root_removed_after_control'] = True
    negative['temporary_root_removed_after_control'] = True

    summary = {
        'classification':'ACTUAL_SIX_WHEEL_C04_PROOF_PLUS_SEPARATE_NAMED_POSITIVE_AND_PEP610_NEGATIVE_CONTROLS',
        'completed_utc':datetime.now(timezone.utc).isoformat(),
        'positive_status':positive['status'], 'positive_candidate_count':positive['candidate_count'],
        'positive_freeze_sha256':positive['raw_freeze_sha256'],
        'positive_freeze_byte_equal':positive['raw_freeze_byte_comparison'],
        'named_version_positive_status':named['status'],
        'negative_pep610_status':negative['status'],
        'resources_before':resources_before, 'resources_after':resources_after,
        'required_six_wheel_staging_bytes':minimum_stage_bytes,
        'C05_started':False,'C08_started':False,'C10_started':False,
        'full_cold_recovery_tested':False,
    }
    # Never overwrite entry/alignment, control, or implementation evidence.
    write_exclusive(output / 'c04-raw-freeze.txt', raw_freeze)
    write_exclusive(output / 'named-version-positive-freeze.txt', named['raw_freeze'])
    write_exclusive(output / 'direct-url-negative-freeze.txt', negative_freeze)
    write_exclusive(output / 'c04-positive.json', json.dumps(positive,indent=2,sort_keys=True)+'\n')
    write_exclusive(output / 'named-version-positive.json', json.dumps(named,indent=2,sort_keys=True)+'\n')
    write_exclusive(output / 'direct-url-negative.json', json.dumps(negative,indent=2,sort_keys=True)+'\n')
    write_exclusive(output / 'c04-proof-summary.json', json.dumps(summary,indent=2,sort_keys=True)+'\n')
    print(json.dumps(summary,indent=2,sort_keys=True))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except WheelError as exc:
        print(json.dumps({'status':'BLOCKED','error':str(exc)},indent=2),file=sys.stderr)
        raise SystemExit(20)
