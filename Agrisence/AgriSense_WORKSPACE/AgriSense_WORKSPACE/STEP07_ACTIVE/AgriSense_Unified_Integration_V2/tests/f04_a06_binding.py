"""D60-R4A Central-authorized A06 consuming-runtime binding (test harness only).

Decision GC_S10_CONDITIONAL_REPLACEMENT_A06_REBIND_01 re-pins exactly the one qualified
target below: the replacement cold runtime that reached C13 on 2026-12-18 with fingerprint
53f551c5…. The earlier S07/p1s04 binding (c4405921…) and D35, D39, D51, D53, D57, D60-R2,
D60R4A evidence remain **historical**; these constants authorize exactly this target, not an
arbitrary environment and not a self-declared replacement record.

Every literal below was measured from the produced artifacts, not copied from a plan:
the C13 receipt of the cold campaign, the accepted exporter's manifest and verification
record, and the live broker/client/plugin bytes.
"""
from pathlib import Path
import hashlib
import importlib.metadata
import json
import os
import platform
import sys

RUNTIME = Path('/home/user/p1s10-runtime')
BROKER = Path('/home/user/p1s10-broker')
EVIDENCE_RELATIVE = ('docs/M3/central_integration/evidence/g01/'
                     's12-cp04/p1-runtime-export')
MANIFEST_SHA = 'e1ae5b22a1aacc5983a1b28234116d8da8f5ec87c2a030b860d851d9c8d9e99d'
MANIFEST_BYTES = 279606
RUN_ID = 'r12-export-20261218T163000Z-p1s10'
FILE_COUNT = 815
FINGERPRINT = '53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35'
TARGET = {'runtime': str(RUNTIME), 'broker': str(BROKER),
          'entry': 'f2b79f4580686f2c9b71614b335bb06bd35d9e1f',
          'contract': '52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a'}
BROKER_SHA = '7659ed68678405d1089602d015971a0a5b59aee57d2532cb9be5dd7cb753addf'
PLUGIN_SHA = '74da3de1ca42bc1e30268f44563696641b49cdf8bd9ec69d6284d62fd5caa0aa'
PAHO_SHA = '5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a'
EXPORT_VERIFICATION_SHA = '281a71b5451f180bd1b9b5583ccc73571b6022338c2e78dbb4a8b0ca691b82bd'
CAMPAIGN_SUMMARY_SHA = '780b974ba4bc3b2e7078a1908643a2d1439d9c44ca406309ac76a4e8cc7dc5b6'
TARGET_RECORD_SHA = 'f79e548ff2fb706095b14b95c91dd358678f88d265ed6d56ff6c38d127d4a343'
C09_RECEIPT_SHA = '166508bc90b3de6048c85d8a51e3fa80b9697d487dd9fd4c4347d2374cee9af7'
C13_RECEIPT_SHA = '8a6670763952a216896ffb2334e2043a794c98edb201c6384b4146666605302f'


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
    assert len(raw) == MANIFEST_BYTES
    require_hash(hashlib.sha256(raw).hexdigest(), MANIFEST_SHA, 'export manifest')
    manifest = json.loads(raw)
    assert manifest['schema'] == 'p1-cold-export-manifest-v1'
    assert manifest['campaign_disposition'] == 'FULL_COLD_RUNTIME_QUALIFIED'
    assert manifest['full_qualification_claimed'] is True
    assert manifest['evidence_origin'] == 'ACTUAL_RUNTIME_EVIDENCE' and manifest['run_id'] == RUN_ID
    assert manifest['file_count'] == len(manifest['files']) == FILE_COUNT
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
    require_hash(sha(evidence / 'export-verification.json'), EXPORT_VERIFICATION_SHA, 'export verification')
    def read(name):
        return json.loads(files[name].read_bytes())
    binding, c09, c13 = read('target.json'), read('stages/C09.json'), read('stages/C13.json')
    require_hash(sha(files['campaign-summary.json']), CAMPAIGN_SUMMARY_SHA, 'campaign summary')
    require_hash(sha(files['target.json']), TARGET_RECORD_SHA, 'target record')
    require_hash(sha(files['stages/C09.json']), C09_RECEIPT_SHA, 'C09 receipt')
    require_hash(sha(files['stages/C13.json']), C13_RECEIPT_SHA, 'C13 receipt')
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
