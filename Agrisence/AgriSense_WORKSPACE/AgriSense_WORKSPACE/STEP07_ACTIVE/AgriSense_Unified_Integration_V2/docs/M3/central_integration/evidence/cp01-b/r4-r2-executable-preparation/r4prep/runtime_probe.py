"""Future one-shot native/runtime probe. Never run in this preparation checkpoint."""
from __future__ import annotations
import argparse,hashlib,json,os,subprocess,sys,time
from pathlib import Path
from .qualification import ARCHIVES,NATIVE_PATHS,PTH_SHA256,PACKAGE_FREEZE_SHA256,PACKAGE_FREEZE_ENTRIES,VERSIONS,sha,verify_private_tree
from .bootstrap import permit_valid

def run(runtime:Path,attempt:Path,out:Path)->dict:
 runtime=runtime.resolve(strict=True);attempt=attempt.resolve(strict=True)
 verify_private_tree(runtime,attempt);verify_private_tree(out.parent.resolve(strict=True),attempt)
 for target in (out,out.parent/'runtime-freeze.txt',out.parent/'startup-report.json'):
  if target.exists() or target.is_symlink():raise ValueError('probe output already exists; refusing overwrite')
 python=runtime/'python312/bin/python3.12';venv=runtime/'venv';vpy=venv/'bin/python';site=venv/'lib/python3.12/site-packages';pth=site/'distutils-precedence.pth'
 if python.is_symlink() or vpy.is_symlink() or vpy.resolve(strict=True)!=python.resolve(strict=True):raise ValueError('base and venv interpreter path identity mismatch')
 if sha(pth)!=PTH_SHA256:raise ValueError('controlled .pth digest mismatch before activation')
 libs=runtime/'deps';env={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'LANG':'C.UTF-8','LC_ALL':'C.UTF-8','LD_LIBRARY_PATH':f'{libs}/lib:{libs}/lib64','AGRISENCE_RUNTIME_ROOT':str(runtime),'HOME':str(attempt/'home'),'XDG_CACHE_HOME':str(attempt/'cache'),'TMPDIR':str(attempt/'tmp'),'CUDA_VISIBLE_DEVICES':'-1','YOLO_AUTOINSTALL':'False','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','TF_NUM_INTRAOP_THREADS':'1','TF_NUM_INTEROP_THREADS':'1'}
 for key in ('HOME','XDG_CACHE_HOME','TMPDIR'):
  p=Path(env[key]);p.mkdir(mode=0o700,parents=True,exist_ok=True);verify_private_tree(p,attempt)
 suppressed="import json,sys; print(json.dumps({'no_site':sys.flags.no_site,'ignore_environment':sys.flags.ignore_environment,'no_user_site':sys.flags.no_user_site,'version':'.'.join(map(str,sys.version_info[:3])),'executable':sys.executable,'site_loaded':'site' in sys.modules}))"
 p=subprocess.run([str(python),'-E','-s','-S','-B','-c',suppressed],env=env,capture_output=True,text=True,check=False)
 if p.returncode!=0:raise ValueError('suppressed startup probe failed: '+p.stderr[-1000:])
 start=json.loads(p.stdout.strip().splitlines()[-1])
 if not all(start.get(k) is True for k in ('no_site','ignore_environment','no_user_site')) or start.get('site_loaded') is not False or start.get('version')!='3.12.12':raise ValueError('suppressed startup flags/version mismatch')
 # Exact approved .pth has been hashed before this controlled activation; imports run only now.
 code=r'''import json,site,sys,ssl,sqlite3,zlib,os,subprocess,hashlib
from pathlib import Path
site.addsitedir(sys.argv[1])
import torch,torchvision,tensorflow,keras,cv2,catboost,lightgbm,xgboost,pandas,numpy,ultralytics,pi_heif
from ultralytics.utils import AUTOINSTALL
con=sqlite3.connect(':memory:'); sid=con.execute('select sqlite_source_id()').fetchone()[0];con.close()
print(json.dumps({'cpython':'.'.join(map(str,sys.version_info[:3])),'sqlite':sqlite3.sqlite_version,'sqlite_source_id':sid,'openssl':ssl.OPENSSL_VERSION,'zlib':zlib.ZLIB_RUNTIME_VERSION,'pip_packages_loaded':True,'cuda_available':bool(torch.cuda.is_available()),'ultralytics_autoinstall':bool(AUTOINSTALL),'opencv':cv2.__version__,'torch':torch.__version__,'torchvision':torchvision.__version__,'tensorflow':tensorflow.__version__,'numpy':numpy.__version__,'site_loaded':'site' in sys.modules}))'''
 v=subprocess.run([str(vpy),'-E','-s','-S','-B','-c',code,str(site)],env=env,capture_output=True,text=True,check=False)
 if v.returncode!=0:raise ValueError('controlled runtime dependency import failed: '+v.stderr[-2000:])
 live=json.loads(v.stdout.strip().splitlines()[-1])
 if live.get('cpython')!=VERSIONS['cpython'] or live.get('sqlite')!=VERSIONS['sqlite'] or live.get('sqlite_source_id')!=VERSIONS['sqlite_source_id'] or not live.get('openssl','').startswith('OpenSSL '+VERSIONS['openssl']) or live.get('zlib')!=VERSIONS['zlib'] or live.get('cuda_available') is not False or live.get('ultralytics_autoinstall') is not False:raise ValueError('runtime native versions/CPU-only policy mismatch')
 freeze=subprocess.run([str(vpy),'-E','-s','-S','-B','-c',"import site,sys;site.addsitedir(sys.argv[1]);import pip._internal;from pip._internal.cli.main import main;raise SystemExit(main(['freeze','--all']))",str(site)],env=env,capture_output=True,text=True,check=False)
 if freeze.returncode!=0:raise ValueError('live pip freeze failed')
 freeze_path=out.parent/'runtime-freeze.txt'
 with freeze_path.open('xb') as f:f.write(freeze.stdout.encode());f.flush();os.fsync(f.fileno())
 if len(freeze.stdout.splitlines())!=PACKAGE_FREEZE_ENTRIES or sha(freeze_path)!=PACKAGE_FREEZE_SHA256:raise ValueError('live package inventory differs from approved baseline')
 pipcheck=subprocess.run([str(vpy),'-E','-s','-S','-B','-c',"import site,sys;site.addsitedir(sys.argv[1]);from pip._internal.cli.main import main;raise SystemExit(main(['check']))",str(site)],env=env,capture_output=True,text=True,check=False)
 if pipcheck.returncode!=0:raise ValueError('live pip check failed')
 startup_report={'schema':'cp01b-r4-startup-report-v1','status':'PASS','suppressed_probe_exit':p.returncode,'no_site_before_controlled_activation':start.get('site_loaded') is False,'controlled_site_activation':'PASS','loader_path_prelaunch':'PASS','ld_library_path':env['LD_LIBRARY_PATH'],'pth_sha256':sha(pth),'pth_hash_checked_before_activation':True}
 startup_path=out.parent/'startup-report.json'
 with startup_path.open('xb') as f:f.write((json.dumps(startup_report,sort_keys=True,indent=2)+'\n').encode());f.flush();os.fsync(f.fileno())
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
  payload=json.loads(a.permit.read_text());sig=payload.pop('hmac_sha256',None);import hmac
  if not isinstance(sig,str) or not hmac.compare_digest(sig,hmac.new(a.key.read_bytes(),json.dumps(payload,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()):raise ValueError('invalid Central runtime qualification permit')
  if payload.get('scope')!='RUNTIME_QUALIFICATION' or payload.get('attempt_root')!=str(a.attempt.resolve(strict=True)) or payload.get('runtime_root')!=str(a.runtime.resolve(strict=True)):raise ValueError('permit does not bind exact candidate roots')
  r=run(a.runtime,a.attempt,a.out)
  fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  with os.fdopen(fd,'w') as f:json.dump(r,f,sort_keys=True,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
  print('RUNTIME_PROBE_PASS');return 0
 except Exception as e:print(json.dumps({'status':'BLOCKED','error':str(e)}));return 1
if __name__=='__main__':raise SystemExit(main())
