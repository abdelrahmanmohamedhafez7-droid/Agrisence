#!/usr/bin/env python3
"""Read-only Linux runtime inventory; candidate interpreters must be trusted."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


def digest(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(argv, cwd, env, expected=None, freeze=False):
    try:
        p = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, timeout=12)
    except FileNotFoundError:
        return dict(status='MISSING', exit=None, error='executable absent')
    except (OSError, subprocess.TimeoutExpired) as exc:
        return dict(status='UNVERIFIED', exit=None, error=type(exc).__name__)
    out = p.stdout.decode(errors='replace').strip()
    status = ('MISSING' if 'ModuleNotFoundError:' in p.stderr.decode(errors='replace') else
              'UNVERIFIED') if p.returncode else (
              'INCOMPATIBLE' if expected is not None and out != expected else 'SURVIVING_VALID')
    result = dict(status=status, exit=p.returncode)
    if freeze:
        result.update(sha256=hashlib.sha256(p.stdout).hexdigest(), bytes=len(p.stdout), entries=len(p.stdout.splitlines()))
    else:
        result.update(stdout=out, stderr=p.stderr.decode(errors='replace').strip())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('python', nargs='+')
    args = parser.parse_args()
    results = {}
    with tempfile.TemporaryDirectory(prefix='p1-', dir='/tmp') as scratch:
        env = dict(PATH='/usr/bin:/bin', HOME=scratch, XDG_CACHE_HOME=scratch,
                   AGRISENSE_DB_PATH=f'{scratch}/probe.db', LC_ALL='C', YOLO_AUTOINSTALL='False',
                   OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', PIP_DISABLE_PIP_VERSION_CHECK='1')
        for arg in args.python:
            path = Path(arg).absolute()
            if not path.is_file():
                results[arg] = dict(status='MISSING')
                continue
            def cmd(argv, **kw):
                return run(argv, scratch, env, **kw)
            def py(code, expected=None):
                return cmd([str(path), '-IB', '-c', code], expected=expected)
            def binary(file):
                linkage = cmd(['ldd', file])
                libraries = {lib: digest(lib) for lib in set(re.findall(r'(?:=> )?(/[^\s]+)', linkage.get('stdout', ''))) if Path(lib).is_file()}
                return dict(sha256=digest(file), ldd=linkage, libraries=libraries,
                            dynamic=cmd(['readelf', '-d', file]))
            record = dict(resolved=str(path.resolve()), binary=binary(str(path)),
                          version=py('import platform; print(platform.python_version())', '3.12.12'))
            record['status'] = record['version']['status'] if record['version']['status'] != 'SURVIVING_VALID' else 'UNVERIFIED'
            record['identity'] = {
                'sqlite': py('import sqlite3; print(sqlite3.sqlite_version); print(sqlite3.connect(\":memory:\").execute(\"select sqlite_source_id()\").fetchone()[0])', '3.50.4\n2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3'),
                'openssl': py('import ssl; print(ssl.OPENSSL_VERSION.split()[1])', '3.0.20'),
                'zlib': py('import zlib; print(zlib.ZLIB_VERSION, zlib.ZLIB_RUNTIME_VERSION)', '1.3.1 1.3.1'),
                'ctypes_function': py('import ctypes; f=ctypes.CDLL(None).strlen; f.argtypes=[ctypes.c_char_p]; f.restype=ctypes.c_size_t; assert f(b\"p1\")==2'),
            }
            record['modules'] = {}
            for module in ('bz2 lzma ssl sqlite3 ctypes _bz2 _lzma _ssl _sqlite3 _ctypes zlib torch torchvision tensorflow keras cv2 catboost lightgbm xgboost pandas numpy ultralytics pi_heif').split():
                result = py(f'import {module} as m; print(m.__file__)')
                file = result.get('stdout', '').split('\n')[-1]
                if file.endswith('.so') and Path(file).is_file():
                    result['binary'] = binary(file)
                record['modules'][module] = result
            record['pth'] = py('import hashlib, pathlib, site; print([(p.name, hashlib.sha256(p.read_bytes()).hexdigest()) for d in site.getsitepackages() for p in sorted(pathlib.Path(d).glob(\"*.pth\"))])')
            for key, flags in [('freeze', ['freeze', '--all']), ('pip_check', ['check'])]:
                record[key] = cmd([str(path), '-IB', '-m', 'pip', *flags], freeze=key == 'freeze')
            if record['freeze']['exit'] == 0 and record['freeze']['sha256'] != '75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597':
                record['freeze']['status'] = 'INCOMPATIBLE'
            results[arg] = record
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
