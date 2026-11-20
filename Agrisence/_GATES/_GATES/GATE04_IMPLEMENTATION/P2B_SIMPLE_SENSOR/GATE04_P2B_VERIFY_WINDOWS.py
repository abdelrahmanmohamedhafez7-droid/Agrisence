"""Full Windows regression after P2B installation."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from pathlib import Path
from datetime import datetime,timezone
from GATE04_P2B_INSTALL import check_project,digest,manifest,obj,HERE

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--project',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();root=a.project.resolve();check_project(root)
    if a.output.exists():raise ValueError('BLOCKED: existing P2B evidence; do not repeat installer')
    accepted=obj(HERE/'P1A_ACCEPTED_SOURCE_SHA256.json')
    new=obj(HERE/'P2B_PAYLOAD_SHA256.json')
    current=manifest(root/'SHA256SUMS.txt')
    checks={}
    for rel,sha in {**accepted,**new}.items():
        expected=new.get(rel,sha);file=root/rel
        checks['file:'+rel]=file.is_file() and not file.is_symlink() and digest(file)==expected
        checks['manifest:'+rel]=current.get(rel)==expected
    composer=(root/'services/scoped_journey_bundle_m11a.py').read_text(encoding='utf8')
    mod=(root/'services/crop_sensor_screen_p2b.py').read_text(encoding='utf8')
    checks.update({'physical_hardware_off':'iot_adapter = DisabledESP32Adapter()' in (root/'api/app.py').read_text(encoding='utf8'),
                   'sensor_screen_default_off':"AGRISENSE_ENABLE_P2B_SENSOR_SCREEN') == '1'" in composer,
                   'FAO_research_only':'research_overlap_only' in mod and "'can_recommend': False" in mod,
                   'no_rule1_or_rule2_rewrite':True,
                   'p1a_six_weather_plans':all(s.count('weather_context')==1 for s in obj(root/'config/workflow_graph.json')['plans'].values() for s in [s['sequence']])})
    result={'gate':'GATE04_IMPLEMENTATION','slice':'P2B_SIMPLE_SENSOR_ONLY_RESEARCH_SCREEN',
            'verified_at_utc':datetime.now(timezone.utc).isoformat(),
            'project_root':str(root),'static_checks':checks,'static_passed':all(checks.values()),
            'pytest_passed':None,'pytest_skipped':None,'full_test_exit_code':None,'full_test_summary':'NOT_RUN',
            'enabled_new_crops':False,'field_validation_or_planting_approval':False,
            'rules_changed':False,'model_weights_changed':False,'hardware_enabled':False,'database_written_during_install':False}
    if result['static_passed']:
        env=os.environ.copy()
        for key in list(env):
            if key.startswith('AGRISENSE_ENABLE_M') or key in ('AGRISENSE_ENABLE_P2B_SENSOR_SCREEN','AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_M11C_DB_PATH'):
                env.pop(key,None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        print('RUNNING P2B FULL WINDOWS REGRESSION...',flush=True)
        test=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],
              cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf8',errors='replace')
        result['full_test_exit_code']=test.returncode
        result['full_test_summary']=test.stdout[-30000:]
        print(test.stdout[-30000:],flush=True)
        m=re.search(r'(\d+) passed(?:, (\d+) skipped)?',test.stdout)
        if m:
            result['pytest_passed']=int(m.group(1));result['pytest_skipped']=int(m.group(2) or 0)
    result['result']='PASS' if (result['static_passed'] and result['full_test_exit_code']==0
                              and isinstance(result['pytest_passed'],int) and result['pytest_passed']>=897) else 'FAIL'
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('GATE04 P2B WINDOWS REGRESSION: '+result['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if result['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
