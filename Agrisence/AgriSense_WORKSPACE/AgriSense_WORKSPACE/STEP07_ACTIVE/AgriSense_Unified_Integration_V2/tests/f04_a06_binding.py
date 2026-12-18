"""GC-S17 CP00 Central-authorized A06 consuming-runtime binding (test harness only).

The runtime this module binds was **recovered in this campaign**, not inherited: the
authorized S15 target (/home/user/p1s10-runtime, fingerprint 53f551c5…) did not survive the
sandbox and CP00 re-established it from the immutable P1 executable entry
f2b79f4580686f2c9b71614b335bb06bd35d9e1f through the official cold pipeline
(C01–C13 `COLD_RUNTIME_QUALIFIED`, exit 0, contract 52ac9491…). The new target is
/home/user/p1s17-runtime + /home/user/p1s17-broker, fingerprint 2fcde148….

Every earlier binding is now **historical and is not claimed**: S07/p1s04 (c4405921…),
S12/D60-R4A (53f551c5…), and the D35/D39/D51/D53/D57/D60-R2/R4A evidence. The fingerprint
differs from the S15 value because the fingerprint is a digest over absolute paths as well
as bytes; the C09/C13 receipts and the exporter's manifest bind THIS target, and the
identity is re-derived from the artifacts at every run rather than carried over.

Every literal below was measured from the produced artifacts of this campaign, not copied
from a plan: the C13 receipt, the exporter's manifest and verification record, and the live
broker/client/plugin bytes.
"""
from pathlib import Path
import hashlib
import importlib.metadata
import json
import os
import platform
import sys

RUNTIME = Path('/home/user/p1s17-runtime')
BROKER = Path('/home/user/p1s17-broker')
EVIDENCE_RELATIVE = ('docs/M3/central_integration/evidence/g01/'
                     's17-cp00/p1-runtime-export')
MANIFEST_SHA = 'b78d912e1ce095382cf609484c2255308c2154ba553016c0a85b945e84e4a800'
MANIFEST_BYTES = 299600
RUN_ID = 'r7-export-20261218T202442Z-dbc8b4a7'
FILE_COUNT = 866
FINGERPRINT = '2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860'
TARGET = {'runtime': str(RUNTIME), 'broker': str(BROKER),
          'entry': 'f2b79f4580686f2c9b71614b335bb06bd35d9e1f',
          'contract': '52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a'}
BROKER_SHA = '6a11eb95e7608c483f7dcb0cbec56bace32438074efbee982d179ca2c7e16449'
PLUGIN_SHA = '9d3508b7ceab90cf8141f7c44545de1b3c00f807a7582c99a498c4e20b8cf316'
PAHO_SHA = '5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a'
EXPORT_VERIFICATION_SHA = 'd77ff2f38cc2c4dc7cd4066b8417cb131b41496f1ba67812509ed87373c94125'
CAMPAIGN_SUMMARY_SHA = '8b1608b567567e03c448b2f1a6669cd6cd788b61a087587b25725c292a6c4987'
TARGET_RECORD_SHA = 'd3529c42837197888ee550703b80bb0332cbe58538c712cfaf0f8a88148eab94'
C09_RECEIPT_SHA = '1d84b12f0a6286fc5cc83f03b76c1f76cc6da30a2afd7dc04633db443794432f'
C13_RECEIPT_SHA = '26b3bd89fa59a4b7d5da8dcd9d47d6a06fed4ec22f17ea13712c0c98b0f31142'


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
