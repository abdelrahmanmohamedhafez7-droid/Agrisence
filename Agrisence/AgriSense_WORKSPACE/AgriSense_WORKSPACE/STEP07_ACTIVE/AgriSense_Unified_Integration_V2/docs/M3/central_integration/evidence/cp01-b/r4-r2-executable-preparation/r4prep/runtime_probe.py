"""Future one-shot native/runtime probe. Never run in this preparation checkpoint."""
from __future__ import annotations
import argparse,hashlib,json,os,re,stat,subprocess,sys,time
from pathlib import Path
from .qualification import ARCHIVES,NATIVE_PATHS,PTH_SHA256,PACKAGE_FREEZE_SHA256,PACKAGE_FREEZE_ENTRIES,VERSIONS,sha,verify_private_tree
HEX64=re.compile(r'^[0-9a-f]{64}$')
HEX40=re.compile(r'^[0-9a-f]{40}$')
def write_private_new(path:Path,data:bytes)->None:
 if path.exists() or path.is_symlink() or not path.parent.is_dir():raise ValueError('private runtime evidence output must be new')
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
def runtime_permit_valid(path:Path,key_path:Path,attempt:Path,runtime:Path)->dict:
 for p in (path,key_path,attempt,runtime):
  if not p.is_absolute() or p.is_symlink() or p.resolve(strict=True)!=p:raise ValueError('runtime permit/root path must be canonical non-symlink')
 ps=path.stat();ks=key_path.stat()
 if not ps.st_uid==ks.st_uid==os.getuid() or not stat.S_ISREG(ps.st_mode) or stat.S_IMODE(ps.st_mode)&0o077 or stat.S_IMODE(ks.st_mode)&0o077:raise ValueError('runtime permit and key must be owner-only regular files')
 if runtime!=attempt/'runtime':raise ValueError('runtime permit must bind the exact one-attempt runtime child')
 verify_private_tree(attempt,attempt);verify_private_tree(runtime,attempt)
 for rel in NATIVE_PATHS.values():verify_private_tree(runtime/rel,attempt)
 payload=json.loads(path.read_text());signature=payload.pop('hmac_sha256',None)
 import hmac
 canonical=json.dumps(payload,sort_keys=True,separators=(',',':')).encode()
 if not isinstance(signature,str) or not hmac.compare_digest(signature,hmac.new(key_path.read_bytes(),canonical,hashlib.sha256).hexdigest()):raise ValueError('runtime permit HMAC invalid')
 now=time.time_ns()
 if payload.get('scope')!='RUNTIME_QUALIFICATION' or payload.get('single_attempt') is not True or payload.get('attempt_root')!=str(attempt) or payload.get('runtime_root')!=str(runtime) or not isinstance(payload.get('attempt_id'),str) or not payload['attempt_id'].strip():raise ValueError('runtime permit scope/attempt/root binding invalid')
 if not HEX40.fullmatch(str(payload.get('candidate_head',''))) or not HEX40.fullmatch(str(payload.get('candidate_tree',''))):raise ValueError('runtime permit candidate identity malformed')
 if not HEX64.fullmatch(str(payload.get('nonce',''))):raise ValueError('runtime permit nonce malformed')
 if type(payload.get('created_ns')) is not int or type(payload.get('expires_ns')) is not int or payload['created_ns']>now or payload['expires_ns']<=now:raise ValueError('runtime permit stale or future-dated')
 native={k:sha(runtime/v) for k,v in NATIVE_PATHS.items()}
 identity=hashlib.sha256(json.dumps(native,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 if payload.get('runtime_native_sha256')!=identity:raise ValueError('runtime permit does not bind remeasured native identity')
 return payload
def consume_runtime_permit_once(attempt:Path,permit:dict)->Path:
 evidence=attempt/'evidence';verify_private_tree(evidence,attempt)
 marker=evidence/('.consumed-runtime-qualification-'+hashlib.sha256(permit['nonce'].encode()).hexdigest())
 fd=os.open(marker,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'wb') as f:f.write((json.dumps({'attempt_id':permit.get('attempt_id'),'candidate_head':permit['candidate_head'],'candidate_tree':permit['candidate_tree'],'runtime_native_sha256':permit['runtime_native_sha256'],'consumed_ns':time.time_ns()},sort_keys=True)+'\n').encode());f.flush();os.fsync(f.fileno())
 return marker

def run(runtime:Path,attempt:Path,out:Path)->dict:
 for p in (runtime,attempt):
  if not p.is_absolute() or p.is_symlink() or p.resolve(strict=True)!=p:raise ValueError('runtime probe roots must be canonical absolute non-symlink paths')
 if not out.is_absolute() or out.is_symlink() or out.exists() or out.resolve(strict=False)!=out or out.parent.resolve(strict=True)!=out.parent:raise ValueError('runtime probe output must be a new canonical path')
 if runtime!=attempt/'runtime' or not out.parent.is_relative_to(attempt):raise ValueError('runtime probe output/root must stay in the exact attempt tree')
 verify_private_tree(attempt,attempt);verify_private_tree(runtime,attempt);verify_private_tree(out.parent,attempt)
 for target in (out,out.parent/'runtime-freeze.txt',out.parent/'startup-report.json'):
  if target.exists() or target.is_symlink():raise ValueError('probe output already exists; refusing overwrite')
 python=runtime/'python312/bin/python3.12';venv=runtime/'venv';vpy=venv/'bin/python';site=venv/'lib/python3.12/site-packages';pth=site/'distutils-precedence.pth'
 verify_private_tree(site,attempt);verify_private_tree(python,attempt);verify_private_tree(vpy,attempt)
 if python.is_symlink() or vpy.is_symlink() or vpy.resolve(strict=True)!=python.resolve(strict=True):raise ValueError('base and venv interpreter path identity mismatch')
 if sha(pth)!=PTH_SHA256:raise ValueError('controlled .pth digest mismatch before activation')
 pth_files=sorted(site.glob('*.pth'))
 if len(pth_files)!=1 or pth_files[0]!=pth or pth.is_symlink() or pth.stat().st_uid!=os.getuid():raise ValueError('unknown/missing/unsafe .pth file before controlled activation')
 libs=runtime/'deps';env={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'LANG':'C.UTF-8','LC_ALL':'C.UTF-8','LD_LIBRARY_PATH':f'{libs}/lib:{libs}/lib64','AGRISENCE_RUNTIME_ROOT':str(runtime),'HOME':str(attempt/'home'),'XDG_CACHE_HOME':str(attempt/'cache'),'TMPDIR':str(attempt/'tmp'),'CUDA_VISIBLE_DEVICES':'-1','YOLO_AUTOINSTALL':'False','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','TF_NUM_INTRAOP_THREADS':'1','TF_NUM_INTEROP_THREADS':'1'}
 for key in ('HOME','XDG_CACHE_HOME','TMPDIR'):
  p=Path(env[key]);p.mkdir(mode=0o700,parents=True,exist_ok=True);verify_private_tree(p,attempt)
 suppressed="import json,sys; print(json.dumps({'no_site':sys.flags.no_site,'ignore_environment':sys.flags.ignore_environment,'no_user_site':sys.flags.no_user_site,'version':'.'.join(map(str,sys.version_info[:3])),'executable':sys.executable,'site_loaded':'site' in sys.modules}))"
 p=subprocess.run([str(python),'-E','-s','-S','-B','-c',suppressed],env=env,capture_output=True,text=True,check=False)
 if p.returncode!=0:raise ValueError('suppressed startup probe failed: '+p.stderr[-1000:])
 start=json.loads(p.stdout.strip().splitlines()[-1])
 if not all(start.get(k) is True for k in ('no_site','ignore_environment','no_user_site')) or start.get('site_loaded') is not False or start.get('version')!='3.12.12':raise ValueError('suppressed startup flags/version mismatch')
 # Exact approved .pth has been hashed before this controlled activation; imports run only now.
 code=r'''import json,site,sys,ssl,sqlite3,zlib,os,subprocess,hashlib,ctypes
from pathlib import Path
site.addsitedir(sys.argv[1])
import torch,torchvision,tensorflow,keras,cv2,catboost,lightgbm,xgboost,pandas,numpy,ultralytics,pi_heif
runtime=Path(sys.argv[2])
ctypes.CDLL(str(runtime/'deps/lib/libGLX.so.0'))
ctypes.CDLL(str(runtime/'deps/lib/libGL.so.1'))
from ultralytics.utils import AUTOINSTALL
con=sqlite3.connect(':memory:'); sid=con.execute('select sqlite_source_id()').fetchone()[0];con.close()
maps={}
for line in Path('/proc/self/maps').read_text().splitlines():
 fields=line.split()
 if fields and fields[-1].startswith('/'):
  name=Path(fields[-1]).name
  for lib in ('libssl.so.3','libcrypto.so.3','libsqlite3.so.0','libz.so.1','libGL.so.1','libGLX.so.0'):
   if name==lib:maps[lib]=str(Path(fields[-1]).resolve())
print(json.dumps({'cpython':'.'.join(map(str,sys.version_info[:3])),'sqlite':sqlite3.sqlite_version,'sqlite_source_id':sid,'openssl':ssl.OPENSSL_VERSION,'zlib':zlib.ZLIB_RUNTIME_VERSION,'pip_packages_loaded':True,'cuda_available':bool(torch.cuda.is_available()),'ultralytics_autoinstall':bool(AUTOINSTALL),'opencv':cv2.__version__,'torch':torch.__version__,'torchvision':torchvision.__version__,'tensorflow':tensorflow.__version__,'numpy':numpy.__version__,'site_loaded':'site' in sys.modules,'native_maps':maps}))'''
 v=subprocess.run([str(vpy),'-E','-s','-S','-B','-c',code,str(site),str(runtime)],env=env,capture_output=True,text=True,check=False)
 if v.returncode!=0:raise ValueError('controlled runtime dependency import failed: '+v.stderr[-2000:])
 live=json.loads(v.stdout.strip().splitlines()[-1])
 expected_maps={'libssl.so.3':str((libs/'lib64/libssl.so.3').resolve(strict=True)),'libcrypto.so.3':str((libs/'lib64/libcrypto.so.3').resolve(strict=True)),'libsqlite3.so.0':str((libs/'lib/libsqlite3.so.0').resolve(strict=True)),'libz.so.1':str((libs/'lib/libz.so.1').resolve(strict=True)),'libGL.so.1':str((libs/'lib/libGL.so.1').resolve(strict=True)),'libGLX.so.0':str((libs/'lib/libGLX.so.0').resolve(strict=True))}
 if live.get('native_maps')!=expected_maps:raise ValueError('actual loaded native dependency map paths do not match private candidate libraries')
 if live.get('cpython')!=VERSIONS['cpython'] or live.get('sqlite')!=VERSIONS['sqlite'] or live.get('sqlite_source_id')!=VERSIONS['sqlite_source_id'] or not live.get('openssl','').startswith('OpenSSL '+VERSIONS['openssl']) or live.get('zlib')!=VERSIONS['zlib'] or live.get('cuda_available') is not False or live.get('ultralytics_autoinstall') is not False:raise ValueError('runtime native versions/CPU-only policy mismatch')
 freeze=subprocess.run([str(vpy),'-E','-s','-S','-B','-c',"import site,sys;site.addsitedir(sys.argv[1]);import pip._internal;from pip._internal.cli.main import main;raise SystemExit(main(['freeze','--all']))",str(site)],env=env,capture_output=True,text=True,check=False)
 if freeze.returncode!=0:raise ValueError('live pip freeze failed')
 freeze_path=out.parent/'runtime-freeze.txt'
 write_private_new(freeze_path,freeze.stdout.encode())
 if len(freeze.stdout.splitlines())!=PACKAGE_FREEZE_ENTRIES or sha(freeze_path)!=PACKAGE_FREEZE_SHA256:raise ValueError('live package inventory differs from approved baseline')
 pipcheck=subprocess.run([str(vpy),'-E','-s','-S','-B','-c',"import site,sys;site.addsitedir(sys.argv[1]);from pip._internal.cli.main import main;raise SystemExit(main(['check']))",str(site)],env=env,capture_output=True,text=True,check=False)
 if pipcheck.returncode!=0:raise ValueError('live pip check failed')
 startup_report={'schema':'cp01b-r4-startup-report-v1','status':'PASS','suppressed_probe_exit':p.returncode,'no_site_before_controlled_activation':start.get('site_loaded') is False,'controlled_site_activation':'PASS','loader_path_prelaunch':'PASS','ld_library_path':env['LD_LIBRARY_PATH'],'pth_sha256':sha(pth),'pth_hash_checked_before_activation':True}
 startup_path=out.parent/'startup-report.json'
 write_private_new(startup_path,(json.dumps(startup_report,sort_keys=True,indent=2)+'\n').encode())
 glvnd_archive=runtime/'src/glvnd.tar.gz'
 if sha(glvnd_archive)!=ARCHIVES['runtime/src/glvnd.tar.gz']:raise ValueError('GLVND source archive identity mismatch')
 report={'schema':'cp01b-r4-live-runtime-probe-v1','scope':'QUALIFIED_RUNTIME_PROBE','status':'PASS','cpython':live['cpython'],'sqlite':live['sqlite'],'sqlite_source_id':live['sqlite_source_id'],'openssl':'3.0.20','zlib':live['zlib'],'glvnd':'1.6.0','glvnd_source_archive_sha256':sha(glvnd_archive),'base_python_exit':p.returncode,'venv_python_exit':v.returncode,'dependency_import_exit':v.returncode,'pip_freeze_exit':freeze.returncode,'pip_check_exit':pipcheck.returncode,'runtime_freeze_entries':len(freeze.stdout.splitlines()),'runtime_freeze_sha256':sha(freeze_path),'pth_sha256':sha(pth),'live_versions':live,'suppressed_startup':start,'probe_transcript_sha256':hashlib.sha256((p.stdout+p.stderr+v.stdout+v.stderr+freeze.stdout+pipcheck.stdout+pipcheck.stderr).encode()).hexdigest(),'created_ns':time.time_ns()}
 report['runtime_observations']={k:VERSIONS[k] for k in VERSIONS}
 return report

def main(argv=None):
 p=argparse.ArgumentParser();p.add_argument('--runtime',required=True,type=Path);p.add_argument('--attempt',required=True,type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--execute',action='store_true');p.add_argument('--permit',type=Path);p.add_argument('--key',type=Path);a=p.parse_args(argv)
 if not a.execute:print(json.dumps({'status':'BLOCKED_DEFAULT_DENY','reason':'target interpreter process execution disabled unless future Central permit is supplied'}));return 2
 if not a.permit or not a.key:print('BLOCKED: permit and private key required');return 2
 try:
  for raw in (a.out,):
   if not raw.is_absolute() or raw.is_symlink() or raw.exists() or raw.resolve(strict=False)!=raw or raw.parent.resolve(strict=True)!=raw.parent:raise ValueError('runtime probe output path is not new/canonical')
  if not a.out.parent.is_relative_to(a.attempt):raise ValueError('runtime probe output escapes the exact attempt root')
  payload=runtime_permit_valid(a.permit,a.key,a.attempt,a.runtime)
  consume_runtime_permit_once(a.attempt,payload)
  r=run(a.runtime,a.attempt,a.out)
  fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  with os.fdopen(fd,'w') as f:json.dump(r,f,sort_keys=True,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
  print('RUNTIME_PROBE_PASS');return 0
 except Exception as e:print(json.dumps({'status':'BLOCKED','error':str(e)}));return 1
if __name__=='__main__':raise SystemExit(main())
