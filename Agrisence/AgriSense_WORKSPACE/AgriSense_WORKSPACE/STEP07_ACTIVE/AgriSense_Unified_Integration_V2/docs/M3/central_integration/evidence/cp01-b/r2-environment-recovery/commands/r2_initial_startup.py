import json,os,sys
from pathlib import Path
W=Path(sys.argv[1]); R=W/'a3-runtime/runtime'
assert sys.version_info[:3]==(3,12,12)
assert sys.flags.ignore_environment and sys.flags.no_user_site and sys.flags.no_site and sys.flags.dont_write_bytecode
assert Path(sys.prefix).resolve()==(R/'venv').resolve() and Path(sys.base_prefix).resolve()==(R/'python312').resolve()
assert Path(sys.executable).resolve()==R/'python312/bin/python3.12'
assert 'AGRISENSE_DB_PATH' not in os.environ and 'AGRISENCE_DB_PATH' not in os.environ
assert not any('site-packages' in x for x in sys.path)
result={'R2_INITIAL_SUPPRESSED_STARTUP':'PASS','version':sys.version,'executable':sys.executable,'resolved_executable':str(Path(sys.executable).resolve()),'prefix':sys.prefix,'base_prefix':sys.base_prefix,'flags':{'ignore_environment':sys.flags.ignore_environment,'no_user_site':sys.flags.no_user_site,'no_site':sys.flags.no_site,'dont_write_bytecode':sys.flags.dont_write_bytecode},'site_packages_on_sys_path':False,'parent_db_environment':'BOTH_ABSENT'}
(W/'gates/startup-suppressed.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps(result,sort_keys=True))
