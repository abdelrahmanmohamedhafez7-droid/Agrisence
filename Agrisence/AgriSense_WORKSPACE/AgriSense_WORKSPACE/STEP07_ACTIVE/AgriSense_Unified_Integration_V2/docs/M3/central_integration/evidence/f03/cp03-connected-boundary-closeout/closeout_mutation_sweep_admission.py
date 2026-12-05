import pathlib, subprocess
V = pathlib.Path('/home/user/V'); PYBIN='/home/user/pr311/bin/python'
TESTS=['tests/test_f03_cp03_connected.py','tests/test_f03_cp03_entry.py','tests/test_f03_cp02_isolated.py']
CASES=[
 ('admit selects read-write when judging (real anchor)','iot/f03_schema.py',
  "        conn = (_connect_non_creating(path) if configure_journal\n                else _connect_read_only(path))",
  "        conn = _connect_non_creating(path)"),
 ('ensure tolerates a missing table','iot/f03_domain.py',
  "        if self.conn.execute(\n                \"SELECT 1 FROM sqlite_master WHERE type='table' AND name='f03_domain_link'\"\n        ).fetchone() is None:\n            from iot.f03_contracts import F03SchemaError\n            raise F03SchemaError(\n                'f03_domain_link is missing; this ledger was not provisioned')",
  "        self.conn.execute('CREATE TABLE IF NOT EXISTS f03_domain_link (command_id TEXT PRIMARY KEY)')"),
]
def run():
    r=subprocess.run([PYBIN,'-m','pytest',*TESTS,'-q','--no-header','-p','no:cacheprovider'],
                     cwd=V,capture_output=True,text=True)
    return r.returncode,(r.stdout.strip().splitlines() or [''])[-1]
k=s=0
for name,rel,old,new in CASES:
    p=V/rel; orig=p.read_text()
    if orig.count(old)!=1: print(f'  {name}: NO ANCHOR ({orig.count(old)})'); continue
    try:
        p.write_text(orig.replace(old,new,1)); rc,tail=run()
        if rc!=0: k+=1; print(f'  {name}: KILLED  [{tail}]')
        else: s+=1; print(f'  {name}: SURVIVED  [{tail}]')
    finally: p.write_text(orig)
print(f'  ==> {k} KILLED / {s} SURVIVED')
