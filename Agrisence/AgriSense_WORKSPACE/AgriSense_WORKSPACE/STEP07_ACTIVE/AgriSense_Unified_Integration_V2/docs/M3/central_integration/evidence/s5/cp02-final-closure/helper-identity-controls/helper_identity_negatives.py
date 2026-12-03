"""C01-A negative controls: wrong origin and wrong bytes must be rejected
BEFORE the helper is imported or executed."""
import hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path

BACKEND = Path.cwd()
real = Path('scripts/f02_b3_2_runtime/database_isolation.py').resolve()
real_sha = hashlib.sha256(real.read_bytes()).hexdigest()

# The precheck block, verbatim from the test's child script.
PRECHECK = '''
import hashlib, json, sys
from pathlib import Path
backend, expected_origin, expected_sha = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, str(Path(backend) / 'scripts' / 'f02_b3_2_runtime'))
_candidate = Path(backend) / 'scripts' / 'f02_b3_2_runtime' / 'database_isolation.py'
if _candidate.resolve() != Path(expected_origin).resolve():
    print(json.dumps({'precheck': 'ORIGIN_MISMATCH'})); raise SystemExit(41)
_actual = hashlib.sha256(_candidate.read_bytes()).hexdigest()
if _actual != expected_sha:
    print(json.dumps({'precheck': 'DIGEST_MISMATCH'})); raise SystemExit(42)
print(json.dumps({'precheck': 'VERIFIED', 'verified_before_import': True}))
'''

def run(label, origin, sha):
    r = subprocess.run([sys.executable, '-E', '-s', '-B', '-c', PRECHECK,
                        str(BACKEND), origin, sha],
                       capture_output=True, text=True, cwd='/tmp', timeout=60)
    verdict = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ''
    print(f'  {label:<28} exit={r.returncode}  {verdict}')
    return r.returncode

print('C01-A helper identity substitution negatives:')
b = str(BACKEND)
ok1 = run('correct origin+digest', str(real), real_sha) == 0
ok2 = run('wrong origin', '/etc/database_isolation.py', real_sha) == 41
ok3 = run('wrong digest', str(real), '0'*64) == 42
ok4 = run('wrong origin AND digest', '/tmp/evil.py', 'f'*64) == 41
print(f'\n  ALL NEGATIVES REJECTED: {all([ok1,ok2,ok3,ok4])}')
sys.exit(0 if all([ok1,ok2,ok3,ok4]) else 1)
