#!/usr/bin/env python3
"""R2 ordinary dependency activation after suppressed startup; no app imports."""
import hashlib,json,os,site,sys
from pathlib import Path
W=Path(sys.argv[1]); R=W/'a3-runtime/runtime'
app_roots={'api','agrisense','services','component_registry','controllers','rules','models','config','data_collection'}
def apps(): return sorted(m for m in sys.modules if m.split('.')[0] in app_roots)
assert sys.version_info[:3]==(3,12,12)
assert sys.flags.ignore_environment and sys.flags.no_user_site and not sys.flags.no_site and sys.flags.dont_write_bytecode
assert Path(sys.prefix).resolve()==(R/'venv').resolve() and Path(sys.base_prefix).resolve()==(R/'python312').resolve()
assert site.ENABLE_USER_SITE is False and 'sitecustomize' not in sys.modules and 'usercustomize_loaded' not in sys.modules and 'usercustomize' not in sys.modules
assert not os.environ.get('PYTHONPATH') and 'PYTHONHOME' not in os.environ and 'PYTHONSTARTUP' not in os.environ
assert 'AGRISENSE_DB_PATH' not in os.environ and 'AGRISENCE_DB_PATH' not in os.environ
assert apps()==[]
pth=[]
for entry in sys.path:
 if entry and os.path.isdir(entry):
  for name in sorted(os.listdir(entry)):
   if name.endswith('.pth'):
    p=Path(entry)/name; pth.append({'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
assert len(pth)==1 and pth[0]['sha256']=='2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224',pth
startup={'executable':sys.executable,'resolved_executable':str(Path(sys.executable).resolve()),'prefix':sys.prefix,'base_prefix':sys.base_prefix,'flags':{'ignore_environment':sys.flags.ignore_environment,'no_user_site':sys.flags.no_user_site,'no_site':sys.flags.no_site,'dont_write_bytecode':sys.flags.dont_write_bytecode},'user_site_enabled':site.ENABLE_USER_SITE,'sitecustomize_loaded':False,'usercustomize_loaded':False,'pth_inventory':pth,'app_modules_before_dependencies':apps()}
import ssl,sqlite3,zlib,torch,torchvision,tensorflow,keras,cv2,catboost,lightgbm,xgboost,pandas,numpy,ultralytics,pi_heif
from ultralytics.utils import AUTOINSTALL
assert sqlite3.sqlite_version=='3.50.4'
source_id=sqlite3.connect(':memory:').execute('select sqlite_source_id()').fetchone()[0]
assert source_id=='2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3'
assert zlib.ZLIB_VERSION==zlib.ZLIB_RUNTIME_VERSION=='1.3.1' and ssl.OPENSSL_VERSION.startswith('OpenSSL 3.0.20')
assert AUTOINSTALL is False and os.environ.get('YOLO_AUTOINSTALL')=='False'
assert torch.cuda.is_available() is False and torch.cuda.device_count()==0 and os.environ.get('CUDA_VISIBLE_DEVICES')=='-1'
assert apps()==[]
result={'R2_RUNTIME_DEPENDENCY_AND_STARTUP':'PASS','application_imports':'NONE','database_operations':'IN_MEMORY_SQLITE_ONLY','startup':startup,'versions':{'python':'.'.join(map(str,sys.version_info[:3])),'openssl':ssl.OPENSSL_VERSION,'sqlite':sqlite3.sqlite_version,'sqlite_source_id':source_id,'zlib':zlib.ZLIB_RUNTIME_VERSION,'torch':torch.__version__,'torchvision':torchvision.__version__,'tensorflow':tensorflow.__version__,'keras':keras.__version__,'cv2':cv2.__version__,'catboost':catboost.__version__,'lightgbm':lightgbm.__version__,'xgboost':xgboost.__version__,'pandas':pandas.__version__,'numpy':numpy.__version__,'ultralytics':ultralytics.__version__},'ultralytics_autoinstall':AUTOINSTALL,'torch_cuda_available':torch.cuda.is_available(),'torch_cuda_device_count':torch.cuda.device_count(),'cpu_only_actual_execution':True,'app_modules_after_dependencies':apps()}
(W/'gates/runtime-dependencies.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps({'R2_RUNTIME_DEPENDENCY_AND_STARTUP':'PASS','versions':result['versions'],'cpu_only':True,'application_imports':'NONE'},sort_keys=True))
