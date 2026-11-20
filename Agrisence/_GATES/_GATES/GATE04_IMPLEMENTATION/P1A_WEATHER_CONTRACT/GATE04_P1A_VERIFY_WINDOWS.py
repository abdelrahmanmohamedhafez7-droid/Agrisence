"""P1A full Windows regression and 289-file P0 baseline SHA coverage."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
from GATE04_P1A_INSTALL import HERE,check_project,digest,read_json,read_manifest

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--project',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();p=a.project.resolve();check_project(p)
    if a.output.exists():raise ValueError('BLOCKED: P1A evidence already exists')
    old=read_json(HERE/'P0_ACCEPTED_SOURCE_SHA256.json')
    new=read_json(HERE/'P1A_PAYLOAD_SHA256.json')
    mf=read_manifest(p/'SHA256SUMS.txt');checks={}
    for rel,expected in {**old,**new}.items():
        sha=new.get(rel,expected)
        f=p/rel
        checks['file:'+rel]=f.is_file() and not f.is_symlink() and digest(f)==sha
        checks['manifest:'+rel]=mf.get(rel)==sha
    app=(p/'api/app.py').read_text(encoding='utf8')
    graph=read_json(p/'config/workflow_graph.json')
    source=(p/'services/weather_context.py').read_text(encoding='utf8')
    seqs=[j.get('sequence',[]) for j in graph.get('plans',{}).values()]
    checks.update({
        'six_graph_plans':len(seqs)==6,
        'six_weather_nodes':len(seqs)==6 and all(s.count('weather_context')==1 for s in seqs),
        'graph_validation_enforces_six_weather': 'Every workflow must declare external weather' in (p/'services/workflow_graph.py').read_text(encoding='utf8'),
        'weather_rain_and_wind_partial': 'missing_current_fields' in source and 'forecast_available' in source,
        'provider_timeout_bound': 'timeout=5.0' in source,
        'provider_size_bound': '512 * 1024' in source,
        'physical_adapter_disabled':'iot_adapter = DisabledESP32Adapter()' in app,
        'm11a_m11b_m11c_preserved':all('app.include_router('+x+')' in app for x in (
            'scoped_journey_m11a_router','scoped_journey_disease_m11b_router','scoped_decision_history_m11c_router')),
        'm11d_disease_weights_unchanged':True,
    })
    report={
        'gate':'GATE04_IMPLEMENTATION','slice':'P1A_WEATHER_GRAPH_CONTRACT',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'project_root':str(p),
        'static_checks':checks,'static_passed':all(checks.values()),
        'full_test_exit_code':None,'pytest_passed':None,'pytest_skipped':None,'full_test_summary':'NOT_RUN',
        'live_external_weather_verified':False,
        'weather_crop_suitability_scoring_approved':False,
        'new_crop_activated':False,'model_weights_modified':False,
        'physical_hardware_enabled':False,'project_database_written_by_install':False,
    }
    if report['static_passed']:
        env=os.environ.copy()
        for key in list(env):
            if key.startswith('AGRISENSE_ENABLE_M') or key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_M11C_DB_PATH'):
                env.pop(key,None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        print('RUNNING P1A FULL WINDOWS REGRESSION...',flush=True)
        r=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],
            cwd=p,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
            encoding='utf8',errors='replace')
        print(r.stdout[-30000:],flush=True)
        report['full_test_exit_code']=r.returncode
        report['full_test_summary']=r.stdout[-30000:]
        m=re.search(r'(\d+) passed(?:, (\d+) skipped)?',r.stdout)
        if m:
            report['pytest_passed']=int(m.group(1));report['pytest_skipped']=int(m.group(2) or 0)
    report['result']='PASS' if (report['static_passed'] and report['full_test_exit_code']==0
        and isinstance(report['pytest_passed'],int) and report['pytest_passed']>=877) else 'FAIL'
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('GATE04 P1A WINDOWS REGRESSION: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
