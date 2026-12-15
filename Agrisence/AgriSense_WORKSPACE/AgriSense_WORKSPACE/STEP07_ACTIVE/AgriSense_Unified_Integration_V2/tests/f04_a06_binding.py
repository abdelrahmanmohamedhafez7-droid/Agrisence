"""D58 Central-authorized A06 consuming-runtime binding (test harness only).

Decision F04_D58_D57_EXACT_RUNTIME_REBIND_01: D35, D39, D51, and D53 evidence
remain historical; these constants authorize exactly D57, not an arbitrary
environment or a self-declared replacement record.
"""
from pathlib import Path
import hashlib
import importlib.metadata
import json
import os
import platform
import sys

RUNTIME = Path('/home/user/p1-runtime-d57')
BROKER = Path('/home/user/p1-broker-d57')
EVIDENCE_RELATIVE = ('docs/M3/central_integration/evidence/f04/'
                     'cp04-integrated-transport-closeout/d57-p1-r7f-export')
MANIFEST_SHA = 'f26a8eda90e8073cf5b523a419a400b37c60815c9924fbe8575f4c4280d39f98'
FINGERPRINT = 'f6b3cdf783e4d764e65c68bdb23c9d4f4c755d88cfd5f47492a5a1706c152ee6'
TARGET = {'runtime': str(RUNTIME), 'broker': str(BROKER),
          'entry': 'f2b79f4580686f2c9b71614b335bb06bd35d9e1f',
          'contract': '52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a'}
BROKER_SHA = '445c7a55c0024fc2db76cb81d38e83f6f879c1c103dfafb883d64395730d3c04'
PLUGIN_SHA = '71ea58d1d654970cf73733853a4306b63ecf9ef4c319d7f0a4a3163e4d052132'
PAHO_SHA = '5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require_target(runtime, broker):
    assert runtime == RUNTIME and broker == BROKER, 'unapproved runtime target'
    assert runtime.is_dir() and broker.is_dir(), 'mandatory runtime absent'
    assert runtime.resolve() == runtime and broker.resolve() == broker, 'target is a symlink'


def require_execution(executable, prefix, base_prefix):
    assert Path(executable).resolve() == RUNTIME / 'python312/bin/python3.12', 'wrong executing interpreter'
    assert Path(prefix) == RUNTIME / 'venv' and Path(base_prefix) == RUNTIME / 'python312', 'wrong runtime prefix'


def require_binding(binding):
    assert binding == TARGET, 'unapproved replacement binding'


def require_hash(actual, expected, label):
    assert actual == expected, label + ' identity mismatch'


def require_fingerprint(actual):
    require_hash(actual, FINGERPRINT, 'C13 fingerprint')


def verified_export(evidence):
    raw = (evidence / 'export-manifest.json').read_bytes()
    assert len(raw) == 373628
    require_hash(hashlib.sha256(raw).hexdigest(), MANIFEST_SHA, 'export manifest')
    manifest = json.loads(raw)
    assert manifest['schema'] == 'p1-cold-export-manifest-v1'
    assert manifest['campaign_disposition'] == 'FULL_COLD_RUNTIME_QUALIFIED'
    assert manifest['full_qualification_claimed'] is True
    assert manifest['evidence_origin'] == 'ACTUAL_RUNTIME_EVIDENCE' and manifest['run_id'] == 'r7-export-20261215T195908Z-d7f8d094'
    assert manifest['file_count'] == len(manifest['files']) == 1052
    files = {}
    for item in manifest['files']:
        rel = Path(item['path'])
        assert not rel.is_absolute() and '..' not in rel.parts and str(rel) not in files
        path = evidence / rel
        assert path.resolve().is_relative_to(evidence.resolve()) and not path.is_symlink()
        assert path.is_file() and path.stat().st_size == item['bytes']
        require_hash(sha(path), item['sha256'], 'manifest entry ' + str(rel))
        files[str(rel)] = path
    actual = {str(p.relative_to(evidence)) for p in evidence.rglob('*') if p.is_file()}
    assert actual == set(files) | {'export-manifest.json', 'export-verification.json'}
    require_hash(sha(evidence / 'export-verification.json'), 'c0f9557e58be7f77d779f5101fa60e2dea24fff57fb3586c6f8abe742f8b6758', 'export verification')
    def read(name):
        return json.loads(files[name].read_bytes())
    binding, c09, c13 = read('target.json'), read('stages/C09.json'), read('stages/C13.json')
    require_hash(sha(files['campaign-summary.json']), 'b6519905582edf7b504ab414e236d09f857a4dc013d25030a2d1d201f7854b36', 'campaign summary')
    require_hash(sha(files['target.json']), '02ec91f69488f3cdce39dea5efc27ee92e0f69fd455643fbebb245421c7cd3be', 'target record')
    require_hash(sha(files['stages/C09.json']), 'a06e58887feee215ba384edf43c477e095686c20ed87d395d696156920e7564d', 'C09 receipt')
    require_hash(sha(files['stages/C13.json']), 'e531bf3d7d6592c9250b525f5f27c011cb47af9ac0f57e15a35dd52e7a1aeb2f', 'C13 receipt')
    require_binding(binding)
    assert c09['status'] == c13['status'] == 'PASS'
    assert c09['contract'] == c13['contract'] == TARGET['contract']
    assert c13['data']['subject'] == TARGET['entry']
    assert c13['data']['disposition'] == 'COLD_RUNTIME_QUALIFIED'
    require_fingerprint(c13['data']['fingerprint'])
    return c09


def verify_live(root):
    import _ssl
    import _sqlite3
    import paho.mqtt.client as paho
    import sqlite3
    import ssl
    import zlib

    require_target(RUNTIME, BROKER)
    require_execution(sys.executable, sys.prefix, sys.base_prefix)
    c09 = verified_export(root / EVIDENCE_RELATIVE)
    assert [platform.python_version(), sqlite3.sqlite_version,
            ssl.OPENSSL_VERSION.split()[1], zlib.ZLIB_VERSION] == [
                '3.12.12', '3.50.4', '3.0.20', '1.3.1']
    for module in (_ssl, _sqlite3, zlib):
        assert Path(module.__file__).resolve().is_relative_to(RUNTIME / 'python312')
    maps = Path('/proc/self/maps').read_text()
    for lib in ('deps/lib/libsqlite3.so.0', 'deps/lib/libz.so.1.3.1',
                'deps/lib64/libssl.so.3', 'deps/lib64/libcrypto.so.3'):
        assert str((RUNTIME / lib).resolve()) in maps
    for name, digest in c09['data']['native_binaries'].items():
        require_hash(sha(RUNTIME / name), digest, 'C09 native ' + name)
    assert importlib.metadata.version('paho-mqtt') == '2.1.0'
    paho_path = Path(paho.__file__).resolve()
    assert paho_path == BROKER / 'client/lib/python3.12/site-packages/paho/mqtt/client.py'
    require_hash(sha(paho_path), PAHO_SHA, 'Paho client')
    require_hash(sha(BROKER / 'mosquitto-2.0.23/src/mosquitto'), BROKER_SHA, 'broker')
    require_hash(sha(BROKER / 'f04_identity_forward.so'), PLUGIN_SHA, 'plugin')
    roots = (RUNTIME / 'venv/lib/python3.12/site-packages', RUNTIME / 'python312',
             RUNTIME / 'deps', BROKER / 'client/lib/python3.12/site-packages')
    permitted = (RUNTIME, BROKER, Path('/usr/lib/x86_64-linux-gnu'))
    payload = {}
    for directory in roots:
        assert directory.resolve() == directory and directory.is_dir()
        for path in sorted(directory.rglob('*')):
            if path.is_symlink():
                resolved = path.resolve()
                assert any(resolved.is_relative_to(base) for base in permitted)
                payload[str(path)] = ['link', os.readlink(path), sha(resolved) if path.is_file() else None]
            elif path.is_file():
                payload[str(path)] = ['file', sha(path)]
    for path in (BROKER / 'mosquitto-2.0.23/src/mosquitto',
                 BROKER / 'mosquitto-2.0.23/lib/libmosquitto.so.1', BROKER / 'f04_identity_forward.so'):
        payload[str(path)] = ['file', sha(path)]
    require_fingerprint(hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest())
