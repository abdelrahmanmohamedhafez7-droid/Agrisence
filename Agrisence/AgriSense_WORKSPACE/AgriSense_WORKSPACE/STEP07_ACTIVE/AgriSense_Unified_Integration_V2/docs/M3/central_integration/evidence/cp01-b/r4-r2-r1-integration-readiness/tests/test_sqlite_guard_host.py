"""Subprocess-isolated stdlib SQLite guard behavior; no backend imports."""
import os,subprocess,sys,tempfile,unittest
from pathlib import Path

REPO=Path(__file__).resolve().parents[7]
HELPER=REPO/'scripts/f02_b3_2_runtime'

class SQLiteGuardHostTests(unittest.TestCase):
 def test_real_audit_hook_allows_assigned_root_and_blocks_external_path(self):
  with tempfile.TemporaryDirectory() as td:
   script=r'''import os,sqlite3,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import database_isolation as d
root=Path(sys.argv[2]);root.mkdir(mode=0o700);os.chmod(root,0o700)
tmp=root/'tmp';tmp.mkdir(mode=0o700)
db=root/'state.sqlite3';fd=os.open(db,os.O_CREAT|os.O_EXCL|os.O_RDWR,0o600);os.close(fd)
cfg=d.IsolationConfig(root=root,assigned_database=db,report_path=root/'report.json',tmpdir=tmp)
d.install_sqlite_open_guard(cfg)
with sqlite3.connect(db) as c:c.execute('create table safe(x)')
try: sqlite3.connect(str(root.parent/'outside.sqlite3'))
except d.DatabaseIsolationError: print('BLOCKED_EXTERNAL')
else: raise AssertionError('external sqlite path allowed')
with sqlite3.connect(':memory:') as c:c.execute('select 1')
print('ASSIGNED_AND_MEMORY_PASS')'''
   cp=subprocess.run([sys.executable,'-I','-c',script,str(HELPER),str(Path(td)/'private')],capture_output=True,text=True,timeout=10,check=False)
   self.assertEqual(cp.returncode,0,cp.stderr+cp.stdout)
   self.assertIn('BLOCKED_EXTERNAL',cp.stdout);self.assertIn('ASSIGNED_AND_MEMORY_PASS',cp.stdout)

if __name__=='__main__':unittest.main(verbosity=2)
