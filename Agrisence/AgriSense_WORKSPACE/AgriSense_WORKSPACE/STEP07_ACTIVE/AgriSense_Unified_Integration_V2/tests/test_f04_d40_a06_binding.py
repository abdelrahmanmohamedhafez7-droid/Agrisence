"""Causal negatives for the exact D39 A06 authorization boundary."""
from pathlib import Path
import json
import shutil
import sys
import pytest
import f04_a06_binding as b


def test_A06_N01_wrong_executing_interpreter(monkeypatch):
    monkeypatch.setattr(sys, 'executable', '/usr/bin/python3')
    with pytest.raises(AssertionError, match='wrong executing interpreter'):
        b.verify_live(Path(__file__).resolve().parent.parent)


def test_A06_N02_wrong_runtime_target(tmp_path):
    with pytest.raises(AssertionError, match='unapproved runtime target'):
        b.require_target(tmp_path, b.BROKER)


def test_A06_N03_modified_binding_manifest(tmp_path):
    source = Path(__file__).resolve().parent.parent / b.EVIDENCE_RELATIVE / 'export-manifest.json'
    shutil.copyfile(source, tmp_path / 'export-manifest.json')
    p = tmp_path / 'export-manifest.json'
    raw = bytearray(p.read_bytes()); raw[20] ^= 1; p.write_bytes(raw)
    with pytest.raises(AssertionError, match='export manifest identity mismatch'):
        b.verified_export(tmp_path)


def test_A06_N04_incorrect_c13_fingerprint():
    with pytest.raises(AssertionError, match='C13 fingerprint identity mismatch'):
        b.require_fingerprint('0' * 64)


def test_A06_N05_incorrect_native_identity(monkeypatch):
    root = Path(__file__).resolve().parent.parent
    c09 = json.loads((root / b.EVIDENCE_RELATIVE / 'stages/C09.json').read_bytes())
    native = b.RUNTIME / next(iter(c09['data']['native_binaries']))
    actual = b.sha
    monkeypatch.setattr(b, 'sha', lambda path: '0' * 64 if path == native else actual(path))
    with pytest.raises(AssertionError, match='C09 native .* identity mismatch'):
        b.verify_live(root)


@pytest.mark.parametrize('name,relative', [
    ('broker', 'mosquitto-2.0.23/src/mosquitto'),
    ('plugin', 'f04_identity_forward.so'),
])
def test_A06_N06_incorrect_broker_and_plugin_identity(monkeypatch, name, relative):
    actual = b.sha
    monkeypatch.setattr(b, 'sha', lambda path: '0' * 64 if path == b.BROKER / relative else actual(path))
    with pytest.raises(AssertionError, match=name + ' identity mismatch'):
        b.verify_live(Path(__file__).resolve().parent.parent)


def test_A06_N07_unapproved_replacement_binding():
    wrong = dict(b.TARGET, runtime='/home/user/other')
    with pytest.raises(AssertionError, match='unapproved replacement binding'):
        b.require_binding(wrong)


def test_A06_N08_missing_mandatory_runtime(monkeypatch, tmp_path):
    missing = tmp_path / 'missing'
    monkeypatch.setattr(b, 'RUNTIME', missing)
    monkeypatch.setattr(b, 'BROKER', tmp_path / 'broker')
    with pytest.raises(AssertionError, match='mandatory runtime absent'):
        b.require_target(missing, b.BROKER)
