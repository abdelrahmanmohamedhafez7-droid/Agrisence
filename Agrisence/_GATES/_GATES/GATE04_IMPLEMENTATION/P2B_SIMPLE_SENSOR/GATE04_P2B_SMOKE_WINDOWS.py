"""Selected live-API-on-localhost test, with mocked external weather only."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from pathlib import Path
from datetime import datetime,timezone
from GATE04_P2B_INSTALL import check_project

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--project',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();root=a.project.resolve();check_project(root)
    if a.output.exists():raise ValueError('BLOCKED: existing P2B smoke evidence')
    env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1'
    env.pop('AGRISENSE_ENABLE_P2B_SENSOR_SCREEN',None)
    cmd=[sys.executable,'-m','pytest','-q','-p','no:cacheprovider',
         'tests/test_gate04_p2b_simple_sensor_screen.py']
    r=subprocess.run(cmd,cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                     text=True,encoding='utf8',errors='replace')
    print(r.stdout[-16000:],flush=True)
    m=re.search(r'(\d+) passed(?:, (\d+) skipped)?',r.stdout)
    passed=int(m.group(1)) if m else 0
    skipped=int(m.group(2) or 0) if m else -1
    report={'gate':'GATE04_IMPLEMENTATION','slice':'P2B_SIMPLE_SENSOR_RESEARCH_HTTP_SMOKE',
            'verified_at_utc':datetime.now(timezone.utc).isoformat(),
            'http_weather_mocked':True,'actual_weather_network_called':False,
            'prior_p1b_live_weather_accepted':True,
            'selected_tests_exit_code':r.returncode,'pytest_passed':passed,'pytest_skipped':skipped,
            'real_model_weights_invoked':False,'new_crops_activated':False,
            'hardware_used':False,'result':'PASS' if r.returncode==0 and passed==20 and skipped==0 else 'FAIL'}
    a.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print('GATE04 P2B SENSOR SCREEN + LOCAL HTTP: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
