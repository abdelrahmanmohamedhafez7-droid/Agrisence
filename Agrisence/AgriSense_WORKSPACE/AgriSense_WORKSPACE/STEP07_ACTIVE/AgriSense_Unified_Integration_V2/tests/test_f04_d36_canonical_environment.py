"""Bounded identity control for the D35 composite connected-test environment.

This does not install or repin anything, and is not a full integrated regression.
The A06 node independently validates the recovered runtime's C13 fingerprint.
"""
import hashlib
import importlib.metadata
import os
from pathlib import Path
import subprocess
import sys


def test_d36_canonical_composite_environment():
    import paho.mqtt.client as paho_client
    import sqlite3
    import ssl
    import zlib

    runtime = Path('/home/user/p1-runtime-f2b79f45')
    broker = Path('/home/user/p1-broker-f2b79f45')
    openssl = Path('/usr/bin/openssl')
    config = Path('/etc/ssl/openssl.cnf')
    assert Path(sys.executable).resolve() == (runtime / 'python312/bin/python3.12').resolve()
    assert Path(sys.prefix) == runtime / 'venv'
    assert os.environ.get('OPENSSL_CONF') == str(config)
    assert os.environ.get('F04_MOSQUITTO') == str(broker / 'mosquitto-2.0.23/src/mosquitto')
    assert importlib.metadata.version('paho-mqtt') == '2.1.0'
    assert Path(paho_client.__file__).resolve().is_relative_to(broker / 'client/lib/python3.12/site-packages')
    assert (sqlite3.sqlite_version, ssl.OPENSSL_VERSION.split()[1], zlib.ZLIB_VERSION) == (
        '3.50.4', '3.0.20', '1.3.1')

    def digest(path):
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()

    assert digest(openssl) == 'b2eca5aab93387bfd865ba65df16b904458229093a380bf03f391b1e10658304'
    assert digest(config) == '7ae8cae2e64856b34c80276deb1dcf60f76da27bc1e00382201ba7bb7dc33311'
    assert digest(broker / 'mosquitto-2.0.23/src/mosquitto') == '6c9efbb0d6dbc5f5c5077273c41375617c0aca53ce4c9ecd7ba8147eee1c8ce3'
    plugin_sha = '40bd283771300ae67b24cdaa9070e408bf726995bb94bb9bd4015fe871715277'
    assert digest(broker / 'f04_identity_forward.so') == plugin_sha
    assert digest(Path(os.environ['F04_PLUGIN_DIR']) / 'f04_identity_forward.so') == plugin_sha
    assert os.environ.get('LD_LIBRARY_PATH') == f'{runtime}/deps/lib:{runtime}/deps/lib64'
    linked = subprocess.run(['ldd', str(openssl)], text=True, capture_output=True, check=True).stdout
    assert f'libssl.so.3 => {runtime}/deps/lib64/libssl.so.3' in linked
    assert f'libcrypto.so.3 => {runtime}/deps/lib64/libcrypto.so.3' in linked
    version = subprocess.run([str(openssl), 'version'], text=True, capture_output=True, check=True).stdout
    assert version.startswith('OpenSSL 3.0.20 ')
    maps = Path('/proc/self/maps').read_text()
    for name in ('deps/lib/libsqlite3.so.0', 'deps/lib/libz.so.1.3.1',
                 'deps/lib64/libssl.so.3', 'deps/lib64/libcrypto.so.3'):
        assert str((runtime / name).resolve()) in maps
