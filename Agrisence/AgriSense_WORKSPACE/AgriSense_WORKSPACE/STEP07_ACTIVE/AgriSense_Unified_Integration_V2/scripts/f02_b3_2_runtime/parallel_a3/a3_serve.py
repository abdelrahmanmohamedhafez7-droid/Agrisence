"""A3 backend start/stop/probe/restart driver over real loopback HTTP.

Every served process is itself guarded: the child is started with a bootstrap
preamble that runs the pre-import gate *before* importing ``api.app``, so the
server is not an unguarded escape hatch.  The parent keeps the assignment, probes
the real HTTP surface, shuts the server down, restarts it against the same
disposable database only as an explicit, labelled restart scenario, and finally
verifies storage-level persistence.

Loopback only (127.0.0.1), no public binding, no credentials, no actuation.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2]
sys.path.insert(0, str(HERE))

import a3_bootstrap  # noqa: E402

LAUNCHER = HERE / 'a3_launch.py'


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def http(method: str, url: str, payload: dict | None = None, timeout: float = 120.0):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode()
        headers['Content-Type'] = 'application/json'
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
            return response.status, json.loads(body) if body else None
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode('utf-8', 'replace')[:400]
    except urllib.error.URLError as exc:
        # Server not listening yet (or already gone): a polling outcome, not a crash.
        return 0, f'URLError: {exc.reason}'


def start_server(port: int, restart_token: Path | None = None) -> subprocess.Popen:
    """Start the real server through the startup-suppressed launcher (R1/F03).

    The server is a *separate application-capable process*, so it gets the same
    treatment as every other one: ``-E -s -S -B`` plus the verified ``.pth``
    baseline, the import tripwire and the fail-closed gate — never a bare
    interpreter and never a ``-c`` preamble with an implicit ``sys.path``.
    """
    env = dict(os.environ)
    if restart_token is not None:
        # The only authorised reuse of one disposable database: phase 2 of this
        # same guarded driver, bound to a single-use token naming this exact file.
        env['A3_CONTROLLED_RESTART'] = 'allow-existing-target'
    cmd = [sys.executable, '-E', '-s', '-S', '-B', str(LAUNCHER),
           '--mode', 'server', '--port', str(port)]
    proc = subprocess.Popen(cmd, cwd=str(BACKEND), env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return proc


def wait_ready(port: int, proc: subprocess.Popen, deadline: float = 180.0) -> dict:
    url = f'http://127.0.0.1:{port}/api/v1/health'
    started = time.time()
    last = None
    while time.time() - started < deadline:
        if proc.poll() is not None:
            out = proc.stdout.read() if proc.stdout else ''
            return {'ready': False, 'reason': 'SERVER_EXITED', 'exit': proc.returncode,
                    'output_tail': out[-3000:]}
        status, body = http('GET', url, timeout=10)
        if status == 200:
            return {'ready': True, 'seconds': round(time.time() - started, 2), 'health': body}
        last = (status, body)
        time.sleep(0.5)
    return {'ready': False, 'reason': 'TIMEOUT', 'last': last}


def stop_server(proc: subprocess.Popen) -> dict:
    proc.terminate()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=30)
        return {'shutdown': 'KILLED', 'exit': proc.returncode}
    tail = proc.stdout.read() if proc.stdout else ''
    return {'shutdown': 'TERMINATED', 'exit': proc.returncode, 'output_tail': tail[-2000:]}


def reading_payload(ts: datetime, farm: str, plot: str) -> dict:
    return {
        'Tair': 23.5, 'Rhair': 78.0, 'CO2air': 435, 'VentLee': 0, 'Ventwind': 0,
        'timestamp': ts.isoformat(),
        'external': {'Tout': 18.5, 'Rhout': 82.0, 'Windsp': 2.5, 'Rain': 0, 'Iglob': 100},
        'farm': farm, 'plot': plot,
    }


def db_inventory(db: Path) -> dict:
    conn = sqlite3.connect(str(db))
    try:
        tables = [row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        counts = {}
        for table in tables:
            try:
                counts[table] = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            except sqlite3.Error as exc:
                counts[table] = f'error:{exc}'
        return {'tables': tables, 'row_counts': counts}
    finally:
        conn.close()


def run(_report: dict) -> int:
    db_path = Path(os.environ['AGRISENSE_DB_PATH'])
    farm, plot = 'a3-clean-host', 'loopback'
    result: dict = {'db_path': str(db_path), 'phases': {}}
    status = 0

    # ---------------- phase 1: first start ----------------
    port = free_port()
    proc = start_server(port)
    ready = wait_ready(port, proc)
    result['phases']['start_1'] = {'port': port, **ready}
    if not ready.get('ready'):
        stop_server(proc)
        return 1

    base = f'http://127.0.0.1:{port}'
    probes = {}
    probes['root'] = http('GET', f'{base}/')[0]
    probes['health'] = http('GET', f'{base}/api/v1/health')
    status_openapi, openapi = http('GET', f'{base}/openapi.json')
    probes['openapi_status'] = status_openapi
    probes['openapi_paths'] = len((openapi or {}).get('paths', {})) if isinstance(openapi, dict) else None
    probes['models_registry'] = http('GET', f'{base}/api/v1/models/registry')[0]
    probes['models_crops'] = http('GET', f'{base}/api/v1/models/crops')[0]
    probes['integration_status'] = http('GET', f'{base}/api/v1/integration/status')[0]

    start = datetime.now(timezone.utc) - timedelta(minutes=30)
    readings = [http('POST', f'{base}/api/v1/readings',
                     reading_payload(start + timedelta(minutes=5 * i), farm, plot))[0]
                for i in range(6)]
    probes['readings_status'] = readings

    workflow = {'environment': 'greenhouse', 'scenario': 'monitor_existing_crop',
                'crop': 'tomato', 'stage': 'vegetative', 'farm': farm, 'plot': plot}
    status_eval, evaluated = http('POST', f'{base}/api/v1/workflow/evaluate', workflow)
    probes['workflow_evaluate_status'] = status_eval
    if isinstance(evaluated, dict):
        probes['workflow_evaluate'] = {
            'status': evaluated.get('status'),
            'executed_components': evaluated.get('executed_components'),
            'skipped_components': evaluated.get('skipped_components'),
            'climate_keys': sorted(k for k in evaluated if 'climate' in k.lower() or 'predict' in k.lower()),
        }
    result['phases']['probes'] = probes
    if any(code != 200 for code in readings) or status_eval != 200 or probes['health'][0] != 200:
        status = 1

    result['phases']['stop_1'] = stop_server(proc)
    result['phases']['db_after_phase_1'] = db_inventory(db_path)
    if db_path.is_file():
        st = db_path.stat()
        result['phases']['db_after_phase_1'].update({'bytes': st.st_size, 'inode': st.st_ino,
                                                     'device': st.st_dev})

    a3_root = Path(os.environ.get('A3_ROOT', '/home/user/agrisence-a3'))
    token_dir = a3_root / 'tmp' / 'restart-tokens'
    token_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(token_dir, 0o700)
    restart_token = token_dir / Path(os.environ['A3_LANE_PROCESS_DIR']).name
    restart_token.write_text(str(db_path) + '\n', encoding='utf-8')
    os.chmod(restart_token, 0o600)

    # ---------------- phase 2: controlled restart, same disposable DB --------
    port2 = free_port()
    proc2 = start_server(port2, restart_token=restart_token)
    ready2 = wait_ready(port2, proc2)
    result['phases']['start_2_restart'] = {'port': port2, 'explicit_restart_scenario': True, **ready2}
    if ready2.get('ready'):
        base2 = f'http://127.0.0.1:{port2}'
        st2 = db_path.stat() if db_path.is_file() else None
        result['phases']['restart_probes'] = {
            'same_file_identity': bool(st2 and result['phases']['db_after_phase_1'].get('inode') == st2.st_ino),
            'health': http('GET', f'{base2}/api/v1/health'),
            'irrigation_state': http('GET', f'{base2}/api/v1/irrigation/state')[0],
            'integration_status': http('GET', f'{base2}/api/v1/integration/status')[0],
        }
        result['phases']['stop_2'] = stop_server(proc2)
        restart_token.unlink(missing_ok=True)
        result['phases']['db_after_phase_2'] = db_inventory(db_path)
        before = result['phases']['db_after_phase_1']['row_counts']
        after = result['phases']['db_after_phase_2']['row_counts']
        result['persistence'] = {'row_counts_equal_or_greater':
                                 all(after.get(t, 0) >= v for t, v in before.items()
                                     if isinstance(v, int)),
                                 'before': before, 'after': after}
        if not result['persistence']['row_counts_equal_or_greater']:
            status = 1
    else:
        stop_server(proc2)
        restart_token.unlink(missing_ok=True)
        status = 1

    out = Path(os.environ.get('A3_SERVE_OUT',
                              str(Path(os.environ.get('A3_ROOT', '/home/user/agrisence-a3'))
                                  / 'evidence' / 'backend-startups.json')))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, default=str), encoding='utf-8')
    print(json.dumps({'A3_SERVE': 'DONE', 'output': str(out), 'status': status}), flush=True)
    return status


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', default=None, help='ignored; ports are allocated')
    parser.parse_args()
    return a3_bootstrap.guarded_main(run, extra={'driver': 'a3_serve'})


if __name__ == '__main__':
    raise SystemExit(main())
