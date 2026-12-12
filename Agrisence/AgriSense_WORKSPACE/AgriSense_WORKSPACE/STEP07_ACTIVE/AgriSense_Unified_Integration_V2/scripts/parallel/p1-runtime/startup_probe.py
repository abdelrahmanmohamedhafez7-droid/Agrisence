#!/usr/bin/env python3
"""Launch only the accepted A3 server mode and observe loopback readiness."""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from observe_owned import alive, cleanup, database_guard, identity, listener, snapshot

BACKEND = Path(__file__).resolve().parents[3]


def databases(repo):
    result = {}
    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', '__pycache__')]
        for name in files:
            if any(name.endswith(s) for s in ('.db', '.sqlite', '.sqlite3', '-wal', '-shm', '-journal')):
                p = Path(root) / name
                st = p.lstat()
                result[str(p.relative_to(repo))] = (st.st_dev, st.st_ino, st.st_mode, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    return result


def main():
    r = Path(sys.argv[1]); p = r / 'venv/bin/python'
    repo = next(d for d in BACKEND.parents if (d / '.git').exists())
    if r.resolve() != r or not r.is_dir() or repo in (r,*r.parents) or r.stat().st_uid != os.getuid() or r.stat().st_mode & 0o077 or p.resolve() != r / 'python312/bin/python3.12':
        raise SystemExit('invalid private runtime prefix')
    before = databases(repo); os.umask(0o077); result = {}
    baseline = snapshot(os.getpid()); live = None
    result['controller_baseline'] = baseline
    with tempfile.TemporaryDirectory(prefix='p1-cp05-a3-', dir='/tmp') as scratch:
        a = Path(scratch); assignments = a/'assignments'; assignments.mkdir(); assigned = assignments/'proc-cp05'; assigned.mkdir(); db=assigned/'state.sqlite3'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
        launcher=BACKEND/'scripts/f02_b3_2_runtime/parallel_a3/a3_launch.py'
        env=dict(PATH='/usr/bin:/bin', HOME=scratch, XDG_CACHE_HOME=scratch, TMPDIR=scratch,
                 AGRISENCE_RUNTIME_ROOT=str(r), AGRISENSE_DB_PATH=str(db), LD_LIBRARY_PATH=f'{r}/deps/lib:{r}/deps/lib64',
                 A3_ROOT=scratch, A3_DB_ASSIGNMENT_ROOT=str(assignments), A3_LANE_PROCESS_DIR=str(assigned), A3_RUN_ID='cp05',
                 A3_POST_STATE_PATH=str(a/'post.json'), A3_TRIPWIRE_PATH=str(a/'tripwire'), A3_SERVER_ATTESTATION_PATH=str(a/'server.json'),
                 A3_REQUIRE_APP_ATTEST='1', A3_SERVER_BIND='127.0.0.1', YOLO_AUTOINSTALL='False', CUDA_VISIBLE_DEVICES='-1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', TF_NUM_INTRAOP_THREADS='1', TF_NUM_INTEROP_THREADS='1')
        cmd=[str(p),'-E','-s','-S','-B',str(launcher),'--mode','server','--port',str(port)]
        with (a/'startup.log').open('w+') as log:
            child=subprocess.Popen(cmd,cwd=BACKEND,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            result.update(pid=child.pid,command=cmd,assigned_db=str(db),db_absent_before=not db.exists())
            original = identity(child.pid)
            try:
                deadline=time.monotonic()+30
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
                while time.monotonic()<deadline and child.poll() is None:
                    try:
                        with opener.open(f'http://127.0.0.1:{port}/api/v1/health',timeout=2) as response:
                            result['health_status']=response.status; break
                    except OSError:
                        time.sleep(.25)
                record=json.loads((a/'server.json').read_bytes()) if (a/'server.json').exists() else {}
                fields=('DB_ENV_VALUE','APP_DB_PATH','STORE_DB_PATH','EXPECTED_DISPOSABLE_DB')
                main=record.get('SQLITE_PRAGMA_MAIN'); db_identity=record.get('DATABASE_FILE_IDENTITY',{}); st=db.stat() if db.is_file() else None
                result['guard_pass']=bool(record.get('SERVER_PID')==child.pid and record.get('MANDATORY_SERVER_SAFETY',{}).get('verdict')=='PASS' and all(record.get(k)==str(db) for k in fields) and main and main[-1]==str(db) and st and (db_identity.get('dev'),db_identity.get('ino'))==(st.st_dev,st.st_ino))
                live = snapshot(child.pid, a)
                result['backend_live'] = live
                result['listener'] = listener(live, port + ('--fail' in sys.argv))
                result['database_descriptors_pass'] = database_guard(live, db)
                result['assigned_identity'] = {'dev': st.st_dev, 'ino': st.st_ino} if st else None
                if not (result['listener'] and result['guard_pass'] and result['database_descriptors_pass'] and result.get('health_status') == 200):
                    raise RuntimeError('backend readiness, guard or expected listener failed')
            except Exception as exc:
                result['first_failure'] = str(exc)
            finally:
                if child.poll() is None and alive(original):
                    os.killpg(child.pid,signal.SIGTERM)
                    try: child.wait(timeout=8)
                    except subprocess.TimeoutExpired: os.killpg(child.pid,signal.SIGKILL); child.wait(timeout=3)
                log.seek(0); result['startup_log_tail']=log.read()[-4500:]; result['exit']=child.returncode
        result['cleanup'] = cleanup(baseline, live, port, a)
    result.update(scratch_removed=not a.exists(),repository_database_count=len(before),repository_databases_unchanged=before==databases(repo))
    result['repository_database_comparison_fields'] = ['device', 'inode', 'mode', 'size', 'mtime_ns', 'ctime_ns']
    passed = not result.get('first_failure') and all((result['cleanup']['pass_'], result['scratch_removed'], result['repository_databases_unchanged']))
    result['disposition'] = 'PASS' if passed else 'FAIL'
    print(json.dumps(result, indent=2))
    return 0 if passed else 16


if __name__ == '__main__':
    raise SystemExit(main())
