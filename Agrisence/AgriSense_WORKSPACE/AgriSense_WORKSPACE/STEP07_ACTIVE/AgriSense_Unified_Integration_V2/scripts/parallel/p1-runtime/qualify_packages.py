#!/usr/bin/env python3
"""Live, fail-closed qualification of the existing private P1 runtime."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / 'docs/M3/parallel/P1-runtime'
FREEZE = ROOT / 'docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt'
ML = 'torch torchvision tensorflow keras cv2 catboost lightgbm xgboost pandas numpy ultralytics pi_heif'.split()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prefix', type=Path)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('--new-runtime', action='store_true', help='qualify current-prefix binaries instead of checking historical preservation')
    args = parser.parse_args()
    r, output = args.prefix, args.evidence
    repo = next(p for p in ROOT.parents if (p / '.git').exists())
    if not r.is_absolute() or r.resolve() != r or not r.is_dir() or r.stat().st_uid != os.getuid() or stat.S_IMODE(r.stat().st_mode) != 0o700 or r == repo or repo in r.parents:
        parser.error('expected real owner-private prefix outside Git checkout')
    p = r / 'venv/bin/python'
    if p.resolve() != r / 'python312/bin/python3.12':
        parser.error('interpreter does not resolve to the intended CPython installation')
    output.mkdir(parents=True, exist_ok=True)
    expected = json.loads((DOC / 'CANONICAL_IDENTITY.json').read_bytes())
    data = {}
    with tempfile.TemporaryDirectory(prefix='p1-qualify-', dir='/tmp') as temp:
        env = dict(PATH='/usr/bin:/bin', HOME=temp, TMPDIR=temp, XDG_CACHE_HOME=temp, YOLO_CONFIG_DIR=temp,
                   AGRISENCE_RUNTIME_ROOT=str(r), AGRISENSE_DB_PATH=f'{temp}/probe.db',
                   LD_LIBRARY_PATH=f'{r}/deps/lib:{r}/deps/lib64', YOLO_AUTOINSTALL='False',
                   CUDA_VISIBLE_DEVICES='-1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
                   TF_NUM_INTRAOP_THREADS='1', TF_NUM_INTEROP_THREADS='1', TF_CPP_MIN_LOG_LEVEL='2',
                   PYTHONDONTWRITEBYTECODE='1', PIP_DISABLE_PIP_VERSION_CHECK='1')
        def run(key, argv, seconds=45):
            start = time.monotonic()
            try:
                q = subprocess.run([str(a) for a in argv], env=env, cwd=ROOT, capture_output=True, timeout=seconds)
                rc, out, err = q.returncode, q.stdout, q.stderr
            except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
                rc, out, err = None, b'', type(exc).__name__.encode()
            data[key] = dict(exit=rc, seconds=round(time.monotonic()-start, 3), stdout=out.decode(errors='replace').strip(), stderr=err.decode(errors='replace').strip())
            return out
        unchanged = {}
        if not args.new_runtime:
            historical = json.loads((DOC / 'evidence/CP03-C/python-probes.json').read_bytes())
            prior = next(iter(historical.values()))
            unchanged = {}
            for key, item in [('python', {'stdout': prior['resolved'], 'binary': prior['binary']})]+list(prior['modules'].items()):
                if 'binary' in item:
                    path = Path(item['stdout'].splitlines()[-1]); unchanged[str(path)] = path.is_file() and digest(path.read_bytes()) == item['binary']['sha256']
            for rel in ['CP03-B/foundation-probes.txt','CP03-D/glvnd-probes.txt']:
                for sha, path in re.findall(r'^([a-f0-9]{64})  (/[^\n]+)$', (DOC/'evidence'/rel).read_text(), re.M):
                    f = Path(path); unchanged[path] = f.is_file() and digest(f.read_bytes()) == sha
            data['native_binary_preservation'] = unchanged
        data['mode'] = 'new-runtime' if args.new_runtime else 'warm-preservation'
        code = ('import sys,sqlite3,ssl,zlib,bz2,lzma,_ctypes,ctypes,json; f=ctypes.CDLL(None).strlen; '
                'f.argtypes=[ctypes.c_char_p]; f.restype=ctypes.c_size_t; assert f(b"P1")==2; '
                'print(json.dumps(dict(prefix=sys.prefix, base=sys.base_prefix, python=sys.version.split()[0], sqlite=sqlite3.sqlite_version, '
                'source=sqlite3.connect(":memory:").execute("select sqlite_source_id()").fetchone()[0], ssl=ssl.OPENSSL_VERSION.split()[1], zlib=[zlib.ZLIB_VERSION,zlib.ZLIB_RUNTIME_VERSION], '
                'native={m.__name__:m.__file__ for m in [__import__("_ssl"),__import__("_sqlite3"),zlib,_ctypes]})))')
        out = run('native', [p,'-IB','-c',code]); actual = json.loads(out) if out else {}
        identity_ok = actual.get('prefix')==str(r/'venv') and actual.get('base')==str(r/'python312') and [actual.get(k) for k in ('python','sqlite','source','ssl','zlib')]==[expected['cpython'],expected['sqlite'],expected['sqlite_source_id'],expected['openssl'],[expected['zlib_compile'],expected['zlib_runtime']]]
        links = {'_ssl':('libssl.so.3',r/'deps/lib64'), '_sqlite3':('libsqlite3.so.0',r/'deps/lib'), 'zlib':('libz.so.1',r/'deps/lib'), '_ctypes':('libffi.so.8', None)}
        linkage = bool(actual)
        for mod, file in actual.get('native',{}).items():
            soname, directory = links[mod]
            ld=run('ldd_'+mod,['ldd',file]); elf=run('readelf_'+mod,['readelf','-d',file]); linkage &= f'{soname} => '.encode() in ld and (directory is None or f'{soname} => {directory}/'.encode() in ld) and b'(RUNPATH)' in elf and str(r/'deps/lib').encode() in elf
        if args.new_runtime:
            measured = {}
            for file in [p.resolve(), *map(Path, actual.get('native', {}).values()),
                         *(r/'deps/lib'/f for f in ('libGL.so.1','libGLX.so.0','libGLdispatch.so.0','libsqlite3.so.0','libz.so.1')),
                         *(r/'deps/lib64'/f for f in ('libssl.so.3','libcrypto.so.3'))]:
                resolved = file.resolve()
                if not resolved.is_relative_to(r) or not resolved.is_file():
                    linkage = False
                else:
                    measured[str(resolved.relative_to(r))] = digest(resolved.read_bytes())
            linkage &= set(actual.get('native', {})) == set(links)
            linkage &= all(Path(f).resolve().is_relative_to(r/'python312/lib/python3.12/lib-dynload') for f in actual.get('native', {}).values())
            data['measured_native_binaries'] = measured
        run('glx', ['bash', ROOT/'scripts/parallel/p1-runtime/native_stage.sh', 'gl-check'])
        build=run('build_tools_freeze',[r/'build-tools/bin/python','-IB','-m','pip','freeze','--all'])
        freeze=run('freeze',[p,'-IB','-m','pip','freeze','--all']); (output/'actual-freeze.txt').write_bytes(freeze)
        canonical=freeze == FREEZE.read_bytes() and len(freeze.splitlines())==123 and digest(freeze)==expected['package_freeze_sha256']
        pths={f.name:digest(f.read_bytes()) if not f.is_symlink() else 'symlink' for f in (r/'venv/lib/python3.12/site-packages').glob('*.pth')}; data['pth']=pths
        pth_ok=pths=={'distutils-precedence.pth':expected['pth_sha256']}
        run('pip_check',[p,'-IB','-m','pip','check'])
        for m in ML:
            code=f'import {m} as m; print(getattr(m,"__version__",None),m.__file__)'
            if m=='torch':code+='; print("cuda_available",m.cuda.is_available()); assert not m.cuda.is_available()'
            if m=='ultralytics':code+='; from ultralytics.utils import AUTOINSTALL; print("AUTOINSTALL",AUTOINSTALL); assert not AUTOINSTALL'
            run(m,[p,'-IB','-c',code],90)
        pre=run('preflight',['bash',ROOT/'scripts/f02_b3_2_runtime/runtime.sh','--preflight'],120)
        final=run('final_freeze',[p,'-IB','-m','pip','freeze','--all']); (output/'final-freeze.txt').write_bytes(final)
        data.update(qualified=bool(identity_ok and linkage and all(unchanged.values()) and canonical and pth_ok and digest(build)==expected['build_tools_freeze_sha256'] and final==freeze and all(data[k]['exit']==0 for k in ['glx','pip_check','preflight',*ML]) and b'LOCAL_RUNTIME_PREFLIGHT=PASS' in pre),freeze_entries=len(freeze.splitlines()),freeze_sha256=digest(freeze),freeze_byte_comparison=canonical,final_freeze_preserved=freeze==final,build_tools_sha256=digest(build),pth_ok=pth_ok,critical_linkage=linkage,native_identity=identity_ok,gpu_devices=[str(f) for f in Path('/dev').glob('nvidia*')]+[str(f) for f in Path('/dev/dri').glob('render*')])
        if not data['qualified']:
            data['next_action']='Resolve failed same-runtime gates using the qualification result; do not change canonical references'
    (output/'result.json').write_text(json.dumps(data,indent=2)+'\n')
    return 0 if data['qualified'] else 21


if __name__=='__main__':
    raise SystemExit(main())
