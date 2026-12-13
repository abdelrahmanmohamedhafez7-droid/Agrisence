"""Verify/reuse P1 runtime or establish an independent verified input root."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import tarfile

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / 'docs/M3/parallel/P1-runtime'
SUBJECT = '2af1351f6b2c531c3d72e5ab03acec81e13722e6'
FLOOR = 12 * 1024**3
BROKER = {
    'mosquitto-2.0.23/src/mosquitto': '27162c7b0c23aa9596f5097cdeac4b10e97d5a5bc82fc57337280862a8d78022',
    'mosquitto-2.0.23/lib/libmosquitto.so.1': '1698538bdb852b3105ea17bd304b86bc567a08150700a1b3938b6eed628e97e0',
    'f04_identity_forward.so': 'f77c6cd8ed9269cca349ddf9c598bc9e4f51bedb60335daaa55f14e5e52990c3',
}


class Blocked(RuntimeError):
    pass


def run(*args, env=None, seconds=90, cwd=ROOT):
    p = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=seconds)
    if p.returncode:
        raise Blocked(f'{Path(args[0]).name} exited {p.returncode}: {p.stderr.decode(errors="replace")[-800:]}')
    return p.stdout


def private(p, repo):
    if not p.is_absolute() or p.resolve() != p or p == repo or repo in p.parents or p in repo.parents:
        raise Blocked(f'unsafe private prefix: {p}')
    info = p.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise Blocked(f'not owner-private mode 0700: {p}')


def sha(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def file_at(root, rel):
    p = root / rel
    if p.resolve() != p or not p.is_relative_to(root):
        raise Blocked(f'unexpected symlink or escape: {rel}')
    if not p.is_file():
        raise Blocked(f'missing required verified input: {rel}')
    if p.stat().st_uid != os.getuid() or p.stat().st_nlink != 1:
        raise Blocked(f'untrusted input ownership or link count: {rel}')
    return p


def verified(root, rel, expected, size=None):
    p = file_at(root, rel)
    if (size is not None and p.stat().st_size != size) or sha(p) != expected:
        raise Blocked(f'input identity mismatch: {rel}')
    return p


def verify_archives(root, lock):
    return [verified(root,x['cache_relative'],x['expected_sha256'],x['actual_bytes']) for x in lock['archives']]


def assert_freeze(freeze, lock):
    if freeze != lock['freeze'].encode() or len(freeze.splitlines()) != 123:
        raise Blocked('canonical freeze mismatch')


def warm(root, broker, lock, env):
    p = root/'venv/bin/python'
    if p.resolve() != root/'python312/bin/python3.12' or not p.is_file():
        raise Blocked('canonical interpreter identity mismatch')
    assert_freeze(run(p,'-IB','-m','pip','freeze','--all',env=env),lock)
    pth=verified(root,'venv/lib/python3.12/site-packages/distutils-precedence.pth',lock['canonical']['pth_sha256'])
    if set(pth.parent.glob('*.pth')) != {pth}:
        raise Blocked('unexpected .pth')
    if run(root/'build-tools/bin/python','-IB','-m','pip','freeze','--all',env=env) != lock['build_tools_freeze'].encode():
        raise Blocked('build-tools freeze mismatch')
    for rel,h in BROKER.items():
        verified(broker,rel,h)
    run(broker/'client/bin/python','-IB','-c','import importlib.metadata as m; assert m.version("paho-mqtt")=="2.1.0"',env=env)
    run(p,'-IB','-c','import importlib.util; assert importlib.util.find_spec("paho") is None',env=env)
    return p


def require_storage(path, required):
    free = shutil.disk_usage(path).free
    if free < required:
        raise Blocked(f'insufficient storage: {free} available, {required} required')
    return free


def seed(source, target, lock):
    inputs = verify_archives(source, lock)
    require_storage(target,sum(p.stat().st_size for p in inputs)+256*1024**2)
    if set(p.name for p in target.iterdir()) - {'src','cpython-3.12.12.tar.gz','zlib-subset'}:
        raise Blocked('unexpected target content; stage markers are not evidence')
    allowed = {Path(x['cache_relative']).name for x in lock['archives'] if '/' in x['cache_relative']}
    src=target/'src'
    if src.is_symlink() or (src.exists() and (not src.is_dir() or set(p.name for p in src.iterdir())-allowed)):
        raise Blocked('unexpected source directory or interrupted staging files')
    src.mkdir(exist_ok=True,mode=0o700)
    actions=[]
    for p,x in zip(inputs,lock['archives']):
        rel=x['cache_relative']; dst=target/rel
        if dst.exists() or dst.is_symlink():
            verified(target,rel,x['expected_sha256'],x['actual_bytes']); actions.append([rel,'REUSE']); continue
        with tempfile.TemporaryDirectory(prefix='.intake-',dir=target) as tmp:
            candidate=Path(tmp)/dst.name
            shutil.copyfile(p,candidate)
            verified(Path(tmp),dst.name,x['expected_sha256'],x['actual_bytes'])
            os.link(candidate,dst)
        actions.append([rel,'COPY_VERIFIED'])
    verify_archives(target,lock)
    return actions


def check_zlib(prefix):
    lib = prefix/'lib/libz.so.1.3.1'
    file_at(prefix, 'lib/libz.so.1.3.1')
    if (prefix/'lib/libz.so.1').resolve() != lib:
        raise Blocked('incompatible native linkage: zlib SONAME link')
    with tempfile.TemporaryDirectory(prefix='p1-zlib-probe-') as t:
        probe=Path(t)/'probe.c'
        probe.write_text('#include <zlib.h>\n#include <string.h>\nint main(void){unsigned char b[32]; unsigned long n=32; return strcmp(ZLIB_VERSION,"1.3.1") || strcmp(zlibVersion(),"1.3.1") || compress(b,&n,(const unsigned char*)"P1",2); }\n')
        binary=Path(t)/'probe'
        run('cc',probe,'-I'+str(prefix/'include'),'-L'+str(prefix/'lib'),'-Wl,-rpath,'+str(prefix/'lib'),'-lz','-o',binary)
        linked=run('ldd',binary)
        if f'libz.so.1 => {prefix}/lib/'.encode() not in linked:
            raise Blocked('incompatible native linkage: zlib resolved elsewhere')
        run(binary)
    return {'version':'1.3.1','sha256':sha(lib),'functional_compression':True,'linkage':linked.decode().strip()}


def zlib_subset(root, lock, fail, result):
    dest=root/'zlib-subset'
    if dest.exists() or dest.is_symlink():
        if dest.resolve()!=dest:
            raise Blocked('unexpected zlib prefix symlink')
        return dict(action='REUSE', **check_zlib(dest))
    require_storage(root,256*1024**2)
    item=next(x for x in lock['archives'] if x['name']=='zlib.tar.gz')
    source=verified(root,item['cache_relative'],item['expected_sha256'],item['actual_bytes'])
    with tempfile.TemporaryDirectory(prefix='p1-zlib-stage-',dir=root) as tmp:
        result['stage_scratch']=tmp
        with tarfile.open(source) as tar:
            for member in tar.getmembers():
                name = Path(member.name)
                if name.is_absolute() or '..' in name.parts or not (member.isfile() or member.isdir()):
                    raise Blocked(f'unsafe zlib archive member: {member.name}')
            tar.extractall(tmp)
        src=next(Path(tmp).glob('zlib-*'))
        env=dict(PATH='/usr/bin:/bin',HOME=tmp,TMPDIR=tmp)
        run('./configure',f'--prefix={dest}',env=env,cwd=src)
        run('make','-j2',env=env,cwd=src)
        if fail:
            run('/usr/bin/false',env=env,cwd=src)
        staging=Path(tmp)/'destdir'
        run('make',f'DESTDIR={staging}','install',env=env,cwd=src)
        installed=staging/str(dest).lstrip('/')
        check_zlib(installed)
        installed.rename(dest)
    return dict(action='BUILD', **check_zlib(dest))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('operation',choices=('inventory','verify-inputs','plan','recover','qualify','resume'))
    cli.add_argument('prefix',type=Path); cli.add_argument('--broker',type=Path)
    cli.add_argument('--seed-from',type=Path); cli.add_argument('--evidence',type=Path)
    cli.add_argument('--zlib-subset',action='store_true'); cli.add_argument('--fail-build',action='store_true')
    cli.add_argument('--cold',action='store_true'); cli.add_argument('--entry'); cli.add_argument('--input-cache',type=Path)
    cli.add_argument('--stop-after',dest='stop_after')
    a=cli.parse_args(); os.umask(0o077); result={'operation':a.operation,'subject':SUBJECT,'prefix':str(a.prefix)}
    cold=None
    try:
        repo=Path(run('git','rev-parse','--show-toplevel').decode().strip())
        if a.cold:
            if a.operation not in ('recover','resume') or a.seed_from or a.zlib_subset or a.fail_build:
                raise Blocked('--cold supports only recover/resume without subset options')
            sys.modules.setdefault('recover_runtime', sys.modules[__name__])
            from cold_recovery import Cold
            result['subject']=a.entry
            cold=Cold(a,repo)
            result.update(cold.run())
            print(json.dumps(result,indent=2)); return 10 if result.get('partial') else 0
        if a.entry or a.input_cache or a.stop_after is not None:
            raise Blocked('--entry, --input-cache and --stop-after require --cold')
        run('git','merge-base','--is-ancestor',SUBJECT,'HEAD')
        args=['git','diff','--quiet',SUBJECT,'--','scripts/f02_b3_2_runtime','scripts/f04_broker','tests/test_m3_b_real_models.py','requirements-unified.txt','docs/M3/evidence/cp06-2/pip-freeze-before.txt']
        run(*args)
        lock=json.loads((DOC/'RECOVERY_INPUT_LOCK.json').read_bytes())
        if lock['subject']!=SUBJECT:
            raise Blocked('input lock subject mismatch')
        private(a.prefix,repo)
        result.update(free_bytes=shutil.disk_usage(a.prefix).free,cold_floor_bytes=FLOOR,
                      cold_feasibility='COLD_RECOVERY_RESOURCE_BLOCKED' if shutil.disk_usage(a.prefix).free<FLOOR else 'UNTESTED')
        if a.seed_from:
            private(a.seed_from,repo)
            if a.prefix in (a.seed_from,*a.seed_from.parents) or a.seed_from in a.prefix.parents:
                raise Blocked('seed and target must be disjoint')
            if a.operation not in ('recover','resume'):
                raise Blocked('--seed-from requires recover or resume')
            result.update(actions=seed(a.seed_from,a.prefix,lock),disposition='PARTIAL_INPUTS_ONLY',next_stage='build-tools')
            if a.zlib_subset:
                result['next_stage']='zlib'
                result['zlib']=zlib_subset(a.prefix,lock,a.fail_build,result)
                result['next_stage']='build-tools and remaining native dependencies'
                result['disposition']='PARTIAL_ARCHIVES_AND_ZLIB'
            if result.get('stage_scratch'):
                result['cleanup_pass']=not Path(result['stage_scratch']).exists()
            print(json.dumps(result,indent=2)); return 10
        result['verified_archives']=[str(p.relative_to(a.prefix)) for p in verify_archives(a.prefix,lock)]
        if a.operation not in ('inventory','verify-inputs'):
            if a.broker is None:
                raise Blocked('--broker is required for warm plan and qualification')
            private(a.broker,repo)
            with tempfile.TemporaryDirectory(prefix='p1-warm-') as t:
                env=dict(PATH='/usr/bin:/bin',HOME=t, TMPDIR=t,LD_LIBRARY_PATH=f'{a.prefix}/deps/lib:{a.prefix}/deps/lib64',PYTHONDONTWRITEBYTECODE='1')
                warm(a.prefix,a.broker,lock,env)
                result['actions']=['reuse verified archives','reuse runtime packages and PTH','reuse build tools','reuse broker, plugin and Paho']
                if a.operation in ('qualify','recover','resume'):
                    if not a.evidence or a.evidence.resolve()!=a.evidence or a.evidence.exists():
                        raise Blocked('--evidence must be a new absolute output directory')
                    scratch=Path(t)/'preflight-freeze'; scratch.touch()
                    output=file_at(a.prefix,'runtime-preflight-freeze.txt')
                    # The immutable preflight writes one file; bind a scratch file over it in a private mount namespace.
                    run('unshare','-Ur','-m','--propagation','private','bash','-ec',
                        'mount --bind "$1" "$2"; exec python3 -B "$3" "$4" "$5"', 'p1-warm',scratch,output,
                        ROOT/'scripts/parallel/p1-runtime/qualify_packages.py',a.prefix,a.evidence,env=env,seconds=220)
                    result['qualification']='PASS'
        result['disposition']='PASS'; code=0
    except (Blocked,OSError,subprocess.TimeoutExpired,ValueError,KeyError,StopIteration,KeyboardInterrupt) as exc:
        result.update(disposition='BLOCKED',first_failure=str(exc) or type(exc).__name__); code=20
        if cold is not None:
            result.update(stage=cold.stage,completed_stages=cold.complete)
            if hasattr(cold,'scratch'):
                result['scratch_removed']=not cold.scratch.exists()
        if result.get('stage_scratch'):
            result['cleanup_pass']=not Path(result['stage_scratch']).exists()
        if a.seed_from and a.zlib_subset:
            result['published_zlib_stage']=(a.prefix/'zlib-subset').exists()
    print(json.dumps(result,indent=2)); return code


if __name__=='__main__':
    raise SystemExit(main())
