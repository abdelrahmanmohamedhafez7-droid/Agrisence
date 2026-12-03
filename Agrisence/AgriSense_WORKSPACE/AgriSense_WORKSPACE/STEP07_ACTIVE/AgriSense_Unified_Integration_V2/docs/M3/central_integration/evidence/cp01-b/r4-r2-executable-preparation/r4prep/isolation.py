"""A3-compatible SQLite audit guard; no allocator and no application imports."""
from __future__ import annotations
import hashlib,json,os,stat,sys
from pathlib import Path
from urllib.parse import unquote,urlsplit
APPROVED_FIXTURES={'vent_legacy_v1_awaiting.sqlite3':'616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c','vent_legacy_v1_moving.sqlite3':'fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8'}
class IsolationRejected(RuntimeError):pass
def validate_a3_assignment(env=None):
 e=os.environ if env is None else env
 for k in ('AGRISENSE_DB_PATH','A3_LANE_PROCESS_DIR','A3_DB_ASSIGNMENT_ROOT'):
  if not e.get(k):raise IsolationRejected('A3 authoritative assignment missing: '+k)
 root=Path(e['A3_DB_ASSIGNMENT_ROOT']); assignment=Path(e['A3_LANE_PROCESS_DIR']); db=Path(e['AGRISENSE_DB_PATH'])
 for p in (root,assignment):
  if not p.is_absolute() or p.is_symlink() or p.resolve(strict=True)!=p:raise IsolationRejected('noncanonical A3 assignment path')
  s=p.stat()
  if not p.is_dir() or s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)&0o077:raise IsolationRejected('unsafe A3 assignment directory')
 if not assignment.is_relative_to(root) or db!=assignment/'state.sqlite3':raise IsolationRejected('database path is not exact A3-assigned state.sqlite3')
 tmp=Path(e.get('TMPDIR',''))
 if not tmp.is_absolute() or tmp.is_symlink() or tmp.resolve(strict=True)!=tmp:raise IsolationRejected('TMPDIR must be a canonical private A3 path')
 ts=tmp.stat()
 if not tmp.is_dir() or ts.st_uid!=os.getuid() or stat.S_IMODE(ts.st_mode)&0o077:raise IsolationRejected('TMPDIR is not private and owned')
 return root,assignment,db,tmp
def dbpath(x):
 if isinstance(x,bytes):x=os.fsdecode(x)
 if isinstance(x,os.PathLike):x=os.fspath(x)
 if not isinstance(x,str):raise IsolationRejected('sqlite path type invalid')
 if x in ('',':memory:'):return None
 if x.startswith('file:'):
  u=urlsplit(x)
  if u.netloc not in ('','localhost'):raise IsolationRejected('remote sqlite URI forbidden')
  if 'mode=memory' in u.query.lower().split('&'):return None
  x=unquote(u.path)
 p=Path(x);p=p if p.is_absolute() else Path.cwd()/p
 return p.resolve(strict=False)
def approved_fixture(uri,actual):
 if not isinstance(uri,str) or not uri.startswith('file:'):return False
 u=urlsplit(uri)
 if u.netloc not in ('','localhost') or sorted(u.query.lower().split('&'))!=['immutable=1','mode=ro']:return False
 p=Path(unquote(u.path))
 if not p.is_absolute() or p.is_symlink() or p.resolve(strict=True)!=actual:return False
 if any(Path(str(p)+s).exists() for s in ('-wal','-shm')):return False
 fixture_root=Path(__file__).resolve().parents[7]/'tests'/'fixtures'
 for name,digest in APPROVED_FIXTURES.items():
  expected=fixture_root/name
  if p==expected and p.name==name and p.is_file() and not p.is_symlink():
   h=hashlib.sha256(p.read_bytes()).hexdigest()
   return h==digest
 return False
def install_guard(root:Path,assigned_db:Path,tmpdir:Path):
 root=root.resolve(strict=True); assigned_db=assigned_db.resolve(strict=False); tmpdir=tmpdir.resolve(strict=True)
 def audit(event,args):
  if event!='sqlite3.connect':return
  if not args:raise IsolationRejected('SQLite path omitted')
  actual=dbpath(args[0])
  if actual is None:return
  if actual==assigned_db or actual.is_relative_to(tmpdir):return
  if approved_fixture(args[0],actual):return
  raise IsolationRejected('SQLite open outside A3 assignment or test-owned TMPDIR')
 sys.addaudithook(audit)
def install_from_a3_environment():
 root,assignment,db,tmp=validate_a3_assignment()
 install_guard(root,db,tmp)
 return {'assignment_root':str(root),'assignment_path':str(assignment),'database_path':str(db),'tmpdir':str(tmp),'audit_hook_installed':True,'allocator':'A3_ONLY'}
def write_measurement(path:Path,root:Path,assignment:Path,db:Path):
 record={'schema':'cp01b-r4-a3-isolation-compat-v1','scope':'NON_APPLICATION_GUARD_INSTALLED','pid':os.getpid(),'uid':os.getuid(),'assignment_root':str(root),'assignment_path':str(assignment),'database_path':str(db),'audit_hook_installed':True}
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w') as f:json.dump(record,f,sort_keys=True);f.write('\n');f.flush();os.fsync(f.fileno())
