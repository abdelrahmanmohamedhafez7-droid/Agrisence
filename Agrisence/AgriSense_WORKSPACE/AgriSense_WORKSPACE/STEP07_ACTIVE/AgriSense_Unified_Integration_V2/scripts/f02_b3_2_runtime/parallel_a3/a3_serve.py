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
import secrets
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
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


# --- R2-B: mandatory serving-process attestation ------------------------------- #
SERVER_ATTESTATION_SCHEMA = 'a3-server-db-attestation-v1'
# every mandatory safety member the producer is required to emit, with its exact
# successful value; the aggregate `verdict` is one member among them, never the authority
REQUIRED_SAFETY = {
    'gate': 'PASS',
    'tripwire': 'EMPTY',
    'startup': 'PASS',
    'launch': 'SUPPRESSED_OK',
    'db_agreement': 'PASS',
    'forbidden_variable': 'ABSENT',
    'verdict': 'PASS',
}
SERVER_ATTESTATION_REQUIRED = (
    'SERVER_PHASE', 'SERVER_PID', 'RUN_ID', 'ASSIGNMENT_ID', 'ASSIGNED_DIR',
    'INTERPRETER', 'PYTHON_VERSION', 'STARTUP_SUPPRESSION', 'STARTUP_GATE',
    'DB_ENV_NAME', 'DB_ENV_VALUE', 'FORBIDDEN_DB_VARIABLE_ABSENT', 'APP_DB_PATH',
    'STORE_DB_PATH', 'SQLITE_PRAGMA_DATABASE_LIST', 'SQLITE_PRAGMA_MAIN',
    'EXPECTED_DISPOSABLE_DB', 'DATABASE_FILE_IDENTITY', 'MANDATORY_SERVER_SAFETY')


def validate_server_attestation(path: Path, *, expected_pid: int, expected_phase: str,
                               run_id: str, assignment_id: str, assigned_dir: str,
                               db_path: Path, interpreter: str,
                               python_version: str) -> dict:
    """Independently validate the serving process's own attestation (R2-B).

    Everything is re-derived here from the raw record and the *parent's* own view
    of the world; the child's ``MANDATORY_SERVER_SAFETY`` block is treated as
    evidence to be checked, never as an authority.  Fail-closed: any missing,
    malformed, incomplete, mismatched or explicitly failing record rejects.
    """
    def bad(reason: str, **extra) -> dict:
        return {'ok': False, 'reason': reason, 'record': None, 'path': str(path), **extra}

    if not path.is_file():
        return bad('SERVER_ATTESTATION_MISSING')
    try:
        record = json.loads(path.read_text(encoding='utf-8'))
    except Exception as exc:  # noqa: BLE001 - any parse problem is a rejection
        return bad('SERVER_ATTESTATION_MALFORMED', detail=f'{exc.__class__.__name__}: {exc}')
    if not isinstance(record, dict):
        return bad('SERVER_ATTESTATION_MALFORMED', detail='not an object')
    missing = [k for k in SERVER_ATTESTATION_REQUIRED if k not in record]
    if missing:
        return bad('SERVER_ATTESTATION_INCOMPLETE', missing=missing)
    if record.get('schema') != SERVER_ATTESTATION_SCHEMA:
        return bad('SERVER_ATTESTATION_SCHEMA_UNKNOWN', observed=record.get('schema'))

    if record['SERVER_PID'] != expected_pid:
        return bad('SERVER_ATTESTATION_PID_MISMATCH',
                   expected=expected_pid, observed=record['SERVER_PID'])
    if record['SERVER_PHASE'] != expected_phase:
        return bad('SERVER_ATTESTATION_PHASE_MISMATCH',
                   expected=expected_phase, observed=record['SERVER_PHASE'])
    if record['RUN_ID'] != run_id:
        return bad('SERVER_ATTESTATION_RUN_MISMATCH', observed=record['RUN_ID'])
    if record['ASSIGNMENT_ID'] != assignment_id or record['ASSIGNED_DIR'] != assigned_dir:
        return bad('SERVER_ATTESTATION_ASSIGNMENT_MISMATCH',
                   observed=[record['ASSIGNMENT_ID'], record['ASSIGNED_DIR']])
    if record['INTERPRETER'] != interpreter or record['PYTHON_VERSION'] != python_version:
        return bad('SERVER_ATTESTATION_INTERPRETER_MISMATCH',
                   observed=[record['INTERPRETER'], record['PYTHON_VERSION']])

    gate = record['STARTUP_GATE'] if isinstance(record['STARTUP_GATE'], dict) else {}
    if gate.get('A3_DB_GUARD') != 'PASS' or gate.get('startup_problems'):
        return bad('SERVER_ATTESTATION_GATE_NOT_PASSED', observed=gate)
    suppression = record['STARTUP_SUPPRESSION'] if isinstance(record['STARTUP_SUPPRESSION'], dict) else {}
    if suppression.get('verdict') != 'SUPPRESSED_OK':
        return bad('SERVER_ATTESTATION_NOT_SUPPRESSED', observed=suppression.get('verdict'))

    # A1 (closeout): the aggregate verdict is never trusted on its own.  Every mandatory
    # member must be present, well-typed and carry its exact successful value.
    safety_raw = record['MANDATORY_SERVER_SAFETY']
    if not isinstance(safety_raw, dict):
        return bad('SERVER_ATTESTATION_SAFETY_MALFORMED',
                   observed=f'{safety_raw.__class__.__name__}')
    missing_members = [k for k in REQUIRED_SAFETY if k not in safety_raw]
    if missing_members:
        return bad('SERVER_ATTESTATION_SAFETY_MEMBER_MISSING', missing=missing_members)
    malformed = [k for k, v in REQUIRED_SAFETY.items() if not isinstance(safety_raw[k], str)]
    if malformed:
        return bad('SERVER_ATTESTATION_SAFETY_MEMBER_MALFORMED', members=malformed,
                   observed={k: safety_raw[k] for k in malformed})
    wrong = {k: safety_raw[k] for k, v in REQUIRED_SAFETY.items() if safety_raw[k] != v}
    if wrong:
        return bad('SERVER_ATTESTATION_SAFETY_MEMBER_WRONG', members=sorted(wrong),
                   observed=wrong, expected={k: REQUIRED_SAFETY[k] for k in wrong})
    safety = safety_raw
    if record.get('tripwire_hits'):
        return bad('SERVER_ATTESTATION_TRIPWIRE_NONEMPTY', observed=record['tripwire_hits'])
    if record.get('gate_pass') is not True:
        return bad('SERVER_ATTESTATION_GATE_FLAG_FALSE')
    startup = record.get('startup') if isinstance(record.get('startup'), dict) else {}
    if not startup or startup.get('problems') or startup.get('app_modules_imported_before_gate'):
        return bad('SERVER_ATTESTATION_STARTUP_INCOMPLETE',
                   observed=sorted(startup) if startup else 'absent')

    if record['DB_ENV_NAME'] != 'AGRISENSE_DB_PATH':
        return bad('SERVER_ATTESTATION_DB_ENV_NAME_INVALID', observed=record['DB_ENV_NAME'])
    if record['FORBIDDEN_DB_VARIABLE_ABSENT'] is not True:
        return bad('SERVER_ATTESTATION_FORBIDDEN_VARIABLE_PRESENT')
    expected = str(db_path.resolve())
    for field in ('DB_ENV_VALUE', 'APP_DB_PATH', 'STORE_DB_PATH', 'EXPECTED_DISPOSABLE_DB'):
        if str(Path(record[field]).resolve()) != expected:
            return bad('SERVER_ATTESTATION_DB_DISAGREEMENT',
                       field=field, observed=record[field], expected=expected)
    # A2 (closeout): exactly one well-formed `main` row, and it must agree with the
    # separately reported SQLITE_PRAGMA_MAIN and with every other database identity.
    rows = record['SQLITE_PRAGMA_DATABASE_LIST']
    main_row = record['SQLITE_PRAGMA_MAIN']
    if not isinstance(rows, list) or not rows:
        return bad('SERVER_ATTESTATION_PRAGMA_MISSING')
    if not all(isinstance(r, list) for r in rows):
        return bad('SERVER_ATTESTATION_PRAGMA_ROW_MALFORMED', observed=rows)
    main_rows = [r for r in rows if len(r) >= 2 and str(r[1]) == 'main']
    if not main_rows:
        return bad('SERVER_ATTESTATION_PRAGMA_MAIN_ROW_MISSING', observed=rows)
    if len(main_rows) > 1:
        return bad('SERVER_ATTESTATION_PRAGMA_MAIN_ROW_DUPLICATE', observed=main_rows)
    row = main_rows[0]
    if len(row) != 3 or not isinstance(row[0], int) or str(row[1]) != 'main' or not row[2]:
        return bad('SERVER_ATTESTATION_PRAGMA_MAIN_ROW_MALFORMED', observed=row)
    if not isinstance(main_row, list) or len(main_row) != 3 or str(main_row[1]) != 'main':
        return bad('SERVER_ATTESTATION_PRAGMA_MAIN_INVALID', observed=main_row)
    if row[0] != main_row[0]:
        return bad('SERVER_ATTESTATION_PRAGMA_MAIN_ROW_IDENTITY_MISMATCH',
                   list_row=row, pragma_main=main_row)
    if not main_row[2] or str(Path(main_row[2]).resolve()) != expected:
        return bad('SERVER_ATTESTATION_PRAGMA_DISAGREEMENT', observed=main_row[2])
    if str(Path(row[2]).resolve()) != str(Path(main_row[2]).resolve()):
        return bad('SERVER_ATTESTATION_PRAGMA_MAIN_ROW_DISAGREEMENT',
                   list_row=row[2], pragma_main=main_row[2])
    if str(Path(row[2]).resolve()) != expected:
        return bad('SERVER_ATTESTATION_PRAGMA_MAIN_ROW_DB_DISAGREEMENT',
                   observed=row[2], expected=expected)

    identity = record['DATABASE_FILE_IDENTITY']
    if not isinstance(identity, dict) or 'dev' not in identity or 'ino' not in identity:
        return bad('SERVER_ATTESTATION_DB_IDENTITY_MISSING')
    if not db_path.is_file():
        return bad('SERVER_ATTESTATION_DB_ABSENT')
    st = db_path.stat()
    if (identity['dev'], identity['ino']) != (st.st_dev, st.st_ino):
        return bad('SERVER_ATTESTATION_DB_IDENTITY_MISMATCH',
                   observed=[identity['dev'], identity['ino']], expected=[st.st_dev, st.st_ino])
    return {'ok': True, 'reason': None, 'record': record, 'path': str(path)}


def await_server_attestation(proc: subprocess.Popen, path: Path, **expected) -> dict:
    """Wait for the serving process to publish its attestation, then validate it.

    HTTP 200 alone never converts missing or invalid evidence into success: this
    runs after the health probe and its verdict gates readiness.
    """
    deadline = time.time() + 60.0
    while time.time() < deadline:
        if path.is_file():
            return validate_server_attestation(path, expected_pid=proc.pid, **expected)
        if proc.poll() is not None:
            return {'ok': False, 'reason': 'SERVER_EXITED_BEFORE_ATTESTATION',
                    'exit': proc.returncode, 'path': str(path)}
        time.sleep(0.1)
    return {'ok': False, 'reason': 'SERVER_ATTESTATION_TIMEOUT', 'path': str(path)}


def start_server(port: int, restart_token: Path | None = None,
                 attestation_path: Path | None = None,
                 trusted_adapter_token: str | None = None) -> subprocess.Popen:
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
    if attestation_path is None:
        raise RuntimeError('server attestation path is mandatory')
    env['A3_SERVER_ATTESTATION_PATH'] = str(attestation_path)
    if trusted_adapter_token is not None:
        # The application's own trusted-adapter mechanism (the same configuration the
        # baseline persistence fixture uses).  Synthetic, loopback-only, non-actuating.
        env['AGRISENCE_TRUSTED_ADAPTER_TOKEN'] = trusted_adapter_token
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


def _write_out(result: dict) -> Path:
    out = Path(os.environ.get('A3_SERVE_OUT',
                              str(Path(os.environ.get('A3_ROOT', '/home/user/agrisence-a3'))
                                  / 'evidence' / 'backend-startups.json')))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, default=str), encoding='utf-8')
    return out


def run(_report: dict) -> int:
    db_path = Path(os.environ['AGRISENSE_DB_PATH'])
    farm, plot = 'a3-clean-host', 'loopback'
    result: dict = {'db_path': str(db_path), 'phases': {}}
    status = 0

    run_id = os.environ.get('A3_RUN_ID') or 'a3-run'
    assigned_dir = os.environ.get('A3_LANE_PROCESS_DIR') or ''
    assignment_id = Path(assigned_dir).name if assigned_dir else ''
    interpreter = sys.executable
    python_version = '%d.%d.%d' % sys.version_info[:3]
    expected = {'run_id': run_id, 'assignment_id': assignment_id,
                'assigned_dir': assigned_dir, 'db_path': db_path,
                'interpreter': interpreter, 'python_version': python_version}
    attest_dir = Path(os.environ.get('A3_ROOT', '/home/user/agrisence-a3')) / 'evidence' / 'server-attestations'
    attest_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(attest_dir, 0o700)
    # synthetic, loopback-only, non-actuating trusted-adapter configuration
    adapter_token = os.environ.get('A3_TRUSTED_ADAPTER_TOKEN') or secrets.token_hex(16)

    # ---------------- phase 1: first start ----------------
    port = free_port()
    attest1 = attest_dir / f'{run_id}-initial.json'
    attest1.unlink(missing_ok=True)
    proc = start_server(port, attestation_path=attest1, trusted_adapter_token=adapter_token)
    ready = wait_ready(port, proc)
    check1 = await_server_attestation(proc, attest1, expected_phase='INITIAL', **expected)
    result['phases']['start_1'] = {
        'port': port, **ready,
        'server_pid': proc.pid,
        'attestation': {'ok': check1['ok'], 'reason': check1['reason'], 'path': check1['path']},
    }
    if check1['ok']:
        rec = check1['record']
        result['phases']['server_attestation_initial'] = {
            'SERVER_PHASE': rec['SERVER_PHASE'], 'SERVER_PID': rec['SERVER_PID'],
            'RUN_ID': rec['RUN_ID'], 'ASSIGNMENT_ID': rec['ASSIGNMENT_ID'],
            'ASSIGNED_DIR': rec['ASSIGNED_DIR'], 'INTERPRETER': rec['INTERPRETER'],
            'PYTHON_VERSION': rec['PYTHON_VERSION'],
            'STARTUP_SUPPRESSION': rec['STARTUP_SUPPRESSION'].get('verdict'),
            'STARTUP_GATE': rec['STARTUP_GATE'], 'DB_ENV_NAME': rec['DB_ENV_NAME'],
            'DB_ENV_VALUE': rec['DB_ENV_VALUE'],
            'FORBIDDEN_DB_VARIABLE_ABSENT': rec['FORBIDDEN_DB_VARIABLE_ABSENT'],
            'APP_DB_PATH': rec['APP_DB_PATH'], 'STORE_DB_PATH': rec['STORE_DB_PATH'],
            'SQLITE_PRAGMA_DATABASE_LIST': rec['SQLITE_PRAGMA_DATABASE_LIST'],
            'SQLITE_PRAGMA_MAIN': rec['SQLITE_PRAGMA_MAIN'],
            'EXPECTED_DISPOSABLE_DB': rec['EXPECTED_DISPOSABLE_DB'],
            'DATABASE_FILE_IDENTITY': rec['DATABASE_FILE_IDENTITY'],
            'MANDATORY_SERVER_SAFETY': rec['MANDATORY_SERVER_SAFETY'],
        }
    if not ready.get('ready') or not check1['ok']:
        # fail closed: a healthy endpoint cannot rescue absent or invalid evidence
        stop_server(proc)
        result['status'] = 'FAIL_SERVER_ATTESTATION'
        _write_out(result)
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

    # ---------------- R2-C: one supported durable application operation ------
    # Selected from the existing contract and its baseline fixture
    # (tests/test_api_persistence.py): a measured, already-delivered dose is an
    # observation, never an actuation command.
    dose_ts = datetime.now(timezone.utc).replace(microsecond=0)
    dose_payload = {'crop': 'tomato', 'medium': 'peat_perlite',
                    'moisture_method': 'capacitive_calibrated',
                    'event_id': f'a3-r2-confirmed-dose-{run_id}',
                    'timestamp': dose_ts.isoformat(), 'delivered_ml': 150,
                    'moisture_vwc_pct': 28}
    state_query = {'crop': 'tomato', 'medium': 'peat_perlite',
                   'moisture_method': 'capacitive_calibrated',
                   'local_datetime': dose_ts.isoformat()}

    def adapter_request(method: str, url: str, payload: dict | None = None):
        data = json.dumps(payload).encode() if payload is not None else None
        headers = {'x-agrisence-trusted-adapter-token': adapter_token,
                   'Content-Type': 'application/json'}
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                body = resp.read()
                return resp.status, json.loads(body) if body else None
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode('utf-8', 'replace')[:400]
        except urllib.error.URLError as exc:
            return 0, f'URLError: {exc.reason}'

    query = urllib.parse.urlencode(state_query)
    status_put, dose_response = adapter_request('POST', f'{base}/api/v1/irrigation/confirmed-dose', dose_payload)
    status_state1, state_before = adapter_request('GET', f'{base}/api/v1/irrigation/state?{query}')
    saved_before = (state_before or {}).get('state') if isinstance(state_before, dict) else None
    expected_state = {'daily_used_ml': 150, 'cycle_used_ml': 150,
                      'last_dose_ml': 150, 'prev_moisture_vwc_pct': 28}
    observed_before = {k: (saved_before or {}).get(k) for k in expected_state}
    result['durable_operation'] = {
        'operation': 'POST /api/v1/irrigation/confirmed-dose',
        'request': {**dose_payload, 'header': 'x-agrisence-trusted-adapter-token: <synthetic-lane-token>'},
        'status': status_put,
        'response': dose_response,
        'readback_operation': f'GET /api/v1/irrigation/state?{query}',
        'readback_status': status_state1,
        'readback_state_before_restart': saved_before,
        'expected_state': expected_state,
        'observed_state': observed_before,
        'values_match_before_restart': observed_before == expected_state,
        'record_identity': {'event_id': dose_payload['event_id'],
                            'crop': 'tomato', 'medium': 'peat_perlite',
                            'moisture_method': 'capacitive_calibrated',
                            'scope': {'farm': None, 'plot': None}},
    }
    if status_put != 200 or status_state1 != 200 or observed_before != expected_state:
        status = 1
        result['durable_operation']['failure'] = 'durable operation or read-back failed before restart'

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
    attest2 = attest_dir / f'{run_id}-restart.json'
    attest2.unlink(missing_ok=True)
    proc2 = start_server(port2, restart_token=restart_token,
                         attestation_path=attest2, trusted_adapter_token=adapter_token)
    ready2 = wait_ready(port2, proc2)
    check2 = await_server_attestation(proc2, attest2, expected_phase='CONTROLLED_RESTART', **expected)
    result['phases']['start_2_restart'] = {
        'port': port2, 'explicit_restart_scenario': True, **ready2,
        'server_pid': proc2.pid,
        'attestation': {'ok': check2['ok'], 'reason': check2['reason'], 'path': check2['path']},
    }
    if check2['ok']:
        rec2 = check2['record']
        result['phases']['server_attestation_restart'] = {
            'SERVER_PHASE': rec2['SERVER_PHASE'], 'SERVER_PID': rec2['SERVER_PID'],
            'RUN_ID': rec2['RUN_ID'], 'ASSIGNMENT_ID': rec2['ASSIGNMENT_ID'],
            'ASSIGNED_DIR': rec2['ASSIGNED_DIR'], 'INTERPRETER': rec2['INTERPRETER'],
            'PYTHON_VERSION': rec2['PYTHON_VERSION'],
            'STARTUP_SUPPRESSION': rec2['STARTUP_SUPPRESSION'].get('verdict'),
            'STARTUP_GATE': rec2['STARTUP_GATE'], 'DB_ENV_NAME': rec2['DB_ENV_NAME'],
            'DB_ENV_VALUE': rec2['DB_ENV_VALUE'],
            'FORBIDDEN_DB_VARIABLE_ABSENT': rec2['FORBIDDEN_DB_VARIABLE_ABSENT'],
            'APP_DB_PATH': rec2['APP_DB_PATH'], 'STORE_DB_PATH': rec2['STORE_DB_PATH'],
            'SQLITE_PRAGMA_DATABASE_LIST': rec2['SQLITE_PRAGMA_DATABASE_LIST'],
            'SQLITE_PRAGMA_MAIN': rec2['SQLITE_PRAGMA_MAIN'],
            'EXPECTED_DISPOSABLE_DB': rec2['EXPECTED_DISPOSABLE_DB'],
            'DATABASE_FILE_IDENTITY': rec2['DATABASE_FILE_IDENTITY'],
            'MANDATORY_SERVER_SAFETY': rec2['MANDATORY_SERVER_SAFETY'],
        }
        result['phases']['distinct_server_pids'] = (proc.pid != proc2.pid)
    if ready2.get('ready') and check2['ok']:
        base2 = f'http://127.0.0.1:{port2}'
        st2 = db_path.stat() if db_path.is_file() else None
        result['phases']['restart_probes'] = {
            'same_file_identity': bool(st2 and result['phases']['db_after_phase_1'].get('inode') == st2.st_ino),
            'health': http('GET', f'{base2}/api/v1/health'),
            'irrigation_state': http('GET', f'{base2}/api/v1/irrigation/state')[0],
            'integration_status': http('GET', f'{base2}/api/v1/integration/status')[0],
        }
        status_state2, state_after = adapter_request('GET', f'{base2}/api/v1/irrigation/state?{query}')
        saved_after = (state_after or {}).get('state') if isinstance(state_after, dict) else None
        observed_after = {k: (saved_after or {}).get(k) for k in expected_state}
        result['durable_operation'].update({
            'readback_operation_after_restart': f'GET /api/v1/irrigation/state?{query}',
            'readback_status_after_restart': status_state2,
            'readback_state_after_restart': saved_after,
            'observed_state_after_restart': observed_after,
            'values_match_after_restart': observed_after == expected_state,
            'identity_and_values_match_across_restart':
                observed_after == expected_state and observed_before == expected_state,
            'nonempty_durable_record_proven': observed_after == expected_state,
        })
        if status_state2 != 200 or observed_after != expected_state:
            status = 1
            result['durable_operation']['failure_after_restart'] = 'record not retrieved as expected'
        result['phases']['stop_2'] = stop_server(proc2)
        restart_token.unlink(missing_ok=True)
        result['phases']['db_after_phase_2'] = db_inventory(db_path)
        before = result['phases']['db_after_phase_1']['row_counts']
        after = result['phases']['db_after_phase_2']['row_counts']
        nonempty_tables = sorted(t for t, v in (after or {}).items()
                                 if isinstance(v, int) and v > 0
                                 and t != 'sqlite_sequence')
        result['persistence'] = {'row_counts_equal_or_greater':
                                 all(after.get(t, 0) >= v for t, v in before.items()
                                     if isinstance(v, int)),
                                 'before': before, 'after': after,
                                 'nonempty_tables_after_restart': nonempty_tables,
                                 'total_rows_after_restart':
                                     sum(v for v in after.values() if isinstance(v, int)),
                                 'empty_state_qualification':
                                     'row counts are corroboration only; the proof of persistence '
                                     'is the application-level retrieval recorded under durable_operation'}
        if not result['persistence']['row_counts_equal_or_greater']:
            status = 1
        if not nonempty_tables:
            status = 1
            result['persistence']['failure'] = 'no nonempty table after restart'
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
