"""Recompute the C13/A06 runtime fingerprint exactly as tests/f04_a06_binding.verify_live does.

Read-only; no dependency installation, no runtime modification.
"""
import hashlib
import json
import os
from pathlib import Path

RUNTIME = Path('/home/user/p1s10-runtime')
BROKER = Path('/home/user/p1s10-broker')


def sha(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    roots = (RUNTIME / 'venv/lib/python3.12/site-packages', RUNTIME / 'python312',
             RUNTIME / 'deps', BROKER / 'client/lib/python3.12/site-packages')
    permitted = (RUNTIME, BROKER, Path('/usr/lib/x86_64-linux-gnu'))
    payload = {}
    for directory in roots:
        for path in sorted(directory.rglob('*')):
            if path.is_symlink():
                resolved = path.resolve()
                assert any(resolved.is_relative_to(base) for base in permitted)
                payload[str(path)] = ['link', os.readlink(path),
                                      sha(resolved) if path.is_file() else None]
            elif path.is_file():
                payload[str(path)] = ['file', sha(path)]
    for path in (BROKER / 'mosquitto-2.0.23/src/mosquitto',
                 BROKER / 'mosquitto-2.0.23/lib/libmosquitto.so.1',
                 BROKER / 'f04_identity_forward.so'):
        payload[str(path)] = ['file', sha(path)]
    print('entries', len(payload))
    print('fingerprint', hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest())


if __name__ == '__main__':
    main()
