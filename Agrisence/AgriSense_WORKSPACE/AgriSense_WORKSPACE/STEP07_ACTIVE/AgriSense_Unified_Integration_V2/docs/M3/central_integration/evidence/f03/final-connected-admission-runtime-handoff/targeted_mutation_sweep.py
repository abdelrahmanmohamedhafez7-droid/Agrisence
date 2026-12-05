"""Targeted mutants for the D01-D03 gates added in this round.

Each mutant removes ONE of the new guards; a kill means a committed control actually
depends on it. This is deliberately not a re-run of any historical campaign: it covers only
the predicates this round introduced, and reports survivors as findings rather than tuning
them away.
"""
import pathlib, subprocess, sys

V = pathlib.Path('/home/user/V')
PYBIN = sys.executable
TESTS = ['tests/test_f03_cp03_connected.py']

CASES = [
    ('D02 dispatch skips the issued-wire gate', 'iot/f03_outbox.py',
     "        if _connected_lane:", "        if False:"),
    ('D02 dispatch skips the current-authority check', 'iot/f03_outbox.py',
     "            authority_refusal = _authority_refusal(conn, fresh, now_utc)",
     "            authority_refusal = None"),
    ('D02 wire payload not persisted', 'iot/f03_connected.py',
     "            (payload, payload_sha, wire_sha, now_utc, authority_revision, command_id))",
     "            (None, None, wire_sha, now_utc, authority_revision, command_id))"),
    ('D01 admission keeps the read-only handle', 'iot/f03_schema.py',
     "    conn.close()\n    conn = _connect_non_creating(assignment.root / LEDGER_FILENAME)",
     "    return conn\n    conn = _connect_non_creating(assignment.root / LEDGER_FILENAME)"),
    ('D03 stop is accepted as a run', 'iot/f03_domain.py',
     "        if command.intent != 'pump_run':", "        if False:"),
    ('D03 window takes desired_state from inputs', 'iot/f03_domain.py',
     "                desired_state=recorded,", "                desired_state=fields.get('desired_state'),"),
    ('D03 resolver accepts any operation', 'iot/f03_reconciliation.py',
     "                if str(stated_event) != str(expected_event):", "                if False:"),
]

def run():
    r = subprocess.run([PYBIN, '-m', 'pytest', *TESTS, '-q', '--no-header',
                        '-p', 'no:cacheprovider'], cwd=V, capture_output=True, text=True)
    return r.returncode, (r.stdout.strip().splitlines() or [''])[-1]

killed = survived = 0
for name, rel, old, new in CASES:
    p = V / rel
    orig = p.read_text()
    if orig.count(old) != 1:
        print(f'{name}: NO ANCHOR ({orig.count(old)})')
        continue
    try:
        p.write_text(orig.replace(old, new, 1))
        rc, tail = run()
        if rc != 0:
            killed += 1; print(f'{name}: KILLED  [{tail}]')
        else:
            survived += 1; print(f'{name}: SURVIVED  [{tail}]')
    finally:
        p.write_text(orig)
print(f'==> {killed} KILLED / {survived} SURVIVED')
