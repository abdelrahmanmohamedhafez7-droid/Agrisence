#!/usr/bin/env python3
"""CP01-A isolated dependency/preflight observations; no application imports."""
import hashlib,json,os,site,sys
from pathlib import Path
R=Path('/home/user/central-integration-cp01-a-runtime-d047b5b9/runtime')
app_roots={'api','agrisense','services','component_registry','controllers','rules','models','config','data_collection'}
def app_modules(): return sorted(m for m in sys.modules if m.split('.')[0] in app_roots)
def pth_inventory():
 out=[]
 for entry in sys.path:
  if not entry or not os.path.isdir(entry): continue
  for name in sorted(os.listdir(entry)):
   if name.endswith('.pth'):
    p=Path(entry)/name
    out.append({'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'symlink':p.is_symlink(),'text':p.read_text(errors='replace')})
 return out
startup={'executable':sys.executable,'resolved_executable':str(Path(sys.executable).resolve()),'version':sys.version,'prefix':sys.prefix,'base_prefix':sys.base_prefix,'flags':{'ignore_environment':bool(sys.flags.ignore_environment),'no_user_site':bool(sys.flags.no_user_site),'no_site':bool(sys.flags.no_site),'dont_write_bytecode':bool(sys.flags.dont_write_bytecode)},'user_site_enabled':site.ENABLE_USER_SITE,'sitecustomize_loaded':'sitecustomize' in sys.modules,'usercustomize_loaded':'usercustomize' in sys.modules,'pythonpath':os.environ.get('PYTHONPATH'),'pythonstartup_set':'PYTHONSTARTUP' in os.environ,'pythonhome_set':'PYTHONHOME' in os.environ,'app_modules_before_dependencies':app_modules(),'pth_files':pth_inventory(),'sys_path':sys.path}
assert sys.version_info[:3]==(3,12,12)
assert Path(sys.prefix).resolve()==(R/'venv').resolve()
assert Path(sys.base_prefix).resolve()==(R/'python312').resolve()
assert not startup['user_site_enabled'] and not startup['sitecustomize_loaded'] and not startup['usercustomize_loaded']
assert startup['app_modules_before_dependencies']==[]
assert [x['sha256'] for x in startup['pth_files']]==['2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224']
import ssl,sqlite3,zlib,torch,torchvision,tensorflow,keras,cv2,catboost,lightgbm,xgboost,pandas,numpy,ultralytics,pi_heif
from ultralytics.utils import AUTOINSTALL
assert sqlite3.sqlite_version=='3.50.4'
source_id=sqlite3.connect(':memory:').execute('select sqlite_source_id()').fetchone()[0]
assert source_id=='2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3'
assert zlib.ZLIB_VERSION==zlib.ZLIB_RUNTIME_VERSION=='1.3.1'
assert ssl.OPENSSL_VERSION.startswith('OpenSSL 3.0.20')
assert AUTOINSTALL is False and torch.cuda.is_available() is False
assert app_modules()==[]
result={'CP01A_ISOLATED_DEPENDENCY_PREFLIGHT':'PASS','application_imports':'NONE','database_operations':'IN_MEMORY_SQLITE_ONLY','startup':startup,'versions':{'python':'.'.join(map(str,sys.version_info[:3])),'openssl':ssl.OPENSSL_VERSION,'sqlite':sqlite3.sqlite_version,'sqlite_source_id':source_id,'zlib':zlib.ZLIB_RUNTIME_VERSION,'torch':torch.__version__,'torchvision':torchvision.__version__,'tensorflow':tensorflow.__version__,'keras':keras.__version__,'cv2':cv2.__version__,'catboost':catboost.__version__,'lightgbm':lightgbm.__version__,'xgboost':xgboost.__version__,'pandas':pandas.__version__,'numpy':numpy.__version__,'ultralytics':ultralytics.__version__},'ultralytics_autoinstall':AUTOINSTALL,'torch_cuda_available':torch.cuda.is_available(),'app_modules_after_dependencies':app_modules()}
out=R.parent/'evidence/runtime-dependency-preflight.json'; out.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps({'CP01A_ISOLATED_DEPENDENCY_PREFLIGHT':'PASS','versions':result['versions'],'torch_cuda_available':False,'application_imports':'NONE'},sort_keys=True))
