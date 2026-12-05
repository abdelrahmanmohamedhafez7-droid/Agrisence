import pathlib, subprocess, sys, os
V = pathlib.Path('/home/user/V')
PYBIN = '/home/user/pr311/bin/python'
TESTS = ['tests/test_f03_cp03_connected.py', 'tests/test_f03_cp03_entry.py']
CASES = [
  ('recon ignores unresolved links', 'iot/f03_reconciliation.py',
   "for command_id, in conn.execute(\n                    'SELECT command_id FROM f03_domain_link WHERE resolved=0 '",
   "for command_id, in conn.execute(\n                    'SELECT command_id FROM f03_domain_link WHERE resolved=0 AND 0 '"),
  ('recon writes resolved for absence', 'iot/f03_reconciliation.py',
   "                if record is None:\n                    absent.append(command_id)\n                    continue",
   "                if record is None:\n                    absent.append(command_id)\n                    conn.execute('UPDATE f03_domain_link SET resolved=1 WHERE command_id=?', (command_id,))\n                    continue"),
  ('domain link not provisioned', 'iot/f03_schema.py',
   "CREATE TABLE f03_domain_link (", "CREATE TABLE IF NOT EXISTS f03_domain_link_unused ("),
  ('ensure recreates lazily', 'iot/f03_domain.py',
   "        if self.conn.execute(\n                \"SELECT 1 FROM sqlite_master WHERE type='table' AND name='f03_domain_link'\"\n        ).fetchone() is None:",
   "        self.conn.execute('CREATE TABLE IF NOT EXISTS f03_domain_link (command_id TEXT PRIMARY KEY)')\n        if False:"),
  ('admit picks read-write when judging', 'iot/f03_schema.py',
   "conn = (_connect_non_creating(path) if configure_journal else _connect_read_only(path))",
   "conn = _connect_non_creating(path)"),
]
def run():
    r = subprocess.run([PYBIN,'-m','pytest',*TESTS,'-q','-x','--no-header','-p','no:cacheprovider'],
                       cwd=V, capture_output=True, text=True)
    return r.returncode, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ''
killed = survived = 0
for name, rel, old, new in CASES:
    p = V/rel; orig = p.read_text()
    if orig.count(old) != 1:
        print(f'  {name}: NO ANCHOR ({orig.count(old)})'); continue
    try:
        p.write_text(orig.replace(old, new, 1))
        rc, tail = run()
        if rc != 0: killed += 1; print(f'  {name}: KILLED  [{tail}]')
        else: survived += 1; print(f'  {name}: SURVIVED  [{tail}]')
    finally:
        p.write_text(orig)
print(f'  ==> {killed} KILLED / {survived} SURVIVED')
