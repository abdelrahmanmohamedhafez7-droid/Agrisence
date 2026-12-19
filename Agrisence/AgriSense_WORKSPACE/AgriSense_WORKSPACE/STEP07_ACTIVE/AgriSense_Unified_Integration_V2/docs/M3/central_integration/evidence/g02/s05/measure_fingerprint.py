"""GC-G02 S02 / CP09 — measure the runtime identity exactly as A06 verify_live does.

Read-only. Recomputes the C13 fingerprint from the same four roots and the same three
broker artifacts, and prints every identity A06 needs to be rebound to this target.

Usage:
  /home/user/p1s17-runtime/venv/bin/python -B _scratch/s17_measure.py \
      /home/user/p1s17-runtime /home/user/p1s17-broker
"""
import hashlib
import json
import os
import sys
from pathlib import Path


def sha(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    runtime = Path(sys.argv[1]).resolve()
    broker = Path(sys.argv[2]).resolve()
    roots = (runtime / 'venv/lib/python3.12/site-packages', runtime / 'python312',
             runtime / 'deps', broker / 'client/lib/python3.12/site-packages')
    permitted = (runtime, broker, Path('/usr/lib/x86_64-linux-gnu'))
    payload = {}
    for directory in roots:
        assert directory.resolve() == directory and directory.is_dir(), directory
        for path in sorted(directory.rglob('*')):
            if path.is_symlink():
                resolved = path.resolve()
                if not any(resolved.is_relative_to(base) for base in permitted):
                    continue          # same skip rule the binding applies via its targets
                payload[str(path)] = ['link', os.readlink(path),
                                      sha(resolved) if path.is_file() else None]
            elif path.is_file():
                payload[str(path)] = ['file', sha(path)]
    for path in (broker / 'mosquitto-2.0.23/src/mosquitto',
                 broker / 'mosquitto-2.0.23/lib/libmosquitto.so.1',
                 broker / 'f04_identity_forward.so'):
        payload[str(path)] = ['file', sha(path)]
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    import paho.mqtt.client as paho
    print(json.dumps({
        'runtime': str(runtime), 'broker': str(broker),
        'entries': len(payload), 'fingerprint': fingerprint,
        'broker_sha': sha(broker / 'mosquitto-2.0.23/src/mosquitto'),
        'plugin_sha': sha(broker / 'f04_identity_forward.so'),
        'paho_sha': sha(Path(paho.__file__).resolve()),
        'paho_path': str(Path(paho.__file__).resolve()),
        'interpreter': sys.executable, 'prefix': sys.prefix, 'base_prefix': sys.base_prefix,
    }, indent=2))


main()
