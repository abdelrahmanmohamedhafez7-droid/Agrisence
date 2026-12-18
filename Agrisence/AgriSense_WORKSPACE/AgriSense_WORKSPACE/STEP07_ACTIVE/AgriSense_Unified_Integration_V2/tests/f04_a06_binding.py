"""D60-R4A Central-authorized A06 consuming-runtime binding (test harness only).

Decision GC_S07_G01_INTEGRATION_QUALIFICATION_01 (authorized by
GC_S02_CONDITIONAL_EXACT_A06_REBIND_01, procedure 29_D60_R4A_EXACT_A06_REBIND.md)
re-pins exactly the one qualified target below: the consuming runtime that reached
C13 on 2026-12-18 with fingerprint c4405921…. D35, D39, D51, D53, D57, D60-R2 and
D60R4A evidence remain historical; these constants authorize exactly this target,
not an arbitrary environment or a self-declared replacement record.
"""
from pathlib import Path
import hashlib
import importlib.metadata
import json
import os
import platform
import sys

RUNTIME = Path('/home/user/p1s04-runtime')
BROKER = Path('/home/user/p1s04-broker')
EVIDENCE_RELATIVE = ('docs/M3/central_integration/evidence/g01/'
                     's07-cp01/p1-runtime-export')
MANIFEST_SHA = 'c12774eb1fb055c9b955c512baf9666bff730c45da342d7e1a9d7ff140315e49'
FINGERPRINT = 'c4405921dd7648b7154820b42ce082f3cf4123ad80558054c0211ccb7c13ba25'
TARGET = {'runtime': str(RUNTIME), 'broker': str(BROKER),
          'entry': 'f2b79f4580686f2c9b71614b335bb06bd35d9e1f',
          'contract': '52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a'}
BROKER_SHA = '7903e530db39aac5148dcffc418608205e6c3a3e93b9debbce708a2d1fb91f97'
PLUGIN_SHA = '3647494fec5725455656bfc52955ca709c3dbd804aa1755123d41df5b801bbd0'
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
    assert len(raw) == 285616
    require_hash(hashlib.sha256(raw).hexdigest(), MANIFEST_SHA, 'export manifest')
    manifest = json.loads(raw)
    assert manifest['schema'] == 'p1-cold-export-manifest-v1'
    assert manifest['campaign_disposition'] == 'FULL_COLD_RUNTIME_QUALIFIED'
    assert manifest['full_qualification_claimed'] is True
    assert manifest['evidence_origin'] == 'ACTUAL_RUNTIME_EVIDENCE' and manifest['run_id'] == 'r7-export-20261218T005000Z-p1s04'
    assert manifest['file_count'] == len(manifest['files']) == 830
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
    require_hash(sha(evidence / 'export-verification.json'), '8054f184ce76ee619e871ccc9dc8e4e0e138a6a9ee20d35396693593af20aede', 'export verification')
    def read(name):
        return json.loads(files[name].read_bytes())
    binding, c09, c13 = read('target.json'), read('stages/C09.json'), read('stages/C13.json')
    require_hash(sha(files['campaign-summary.json']), '9e44a2817126f5a0df6e9c65b1f8f9352bb89aa32cdc39970cd3d8c4fdfffd26', 'campaign summary')
    require_hash(sha(files['target.json']), '375ba7a0c2e6756dba5065ec6fe1c91fd8a2b6676a4c944200a4e5f9921f3e2c', 'target record')
    require_hash(sha(files['stages/C09.json']), '584e05218847d6e46d0780263aee3337cdbd32148dfbb2856bafcd4d1e6b9f10', 'C09 receipt')
    require_hash(sha(files['stages/C13.json']), 'ad8eac412e146a70869fecfc31699fc00f4cafb779d8ab3cbfde4f788953052a', 'C13 receipt')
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
