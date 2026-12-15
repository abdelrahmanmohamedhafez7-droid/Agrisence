#!/usr/bin/env python3
"""Freshly run P8's accepted 127-node population plus CP04 doc/inventory checks.

Only stdlib Python test runners and disposable synthetic test fixtures are used.
No server, broker, owner DB, real model, device, native build or package install.
"""
from __future__ import annotations
import argparse, hashlib, json, os, platform, re, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser(); p.add_argument('--project',type=Path,required=True); p.add_argument('--evidence',type=Path,required=True)
    a=p.parse_args(); project=a.project.resolve(strict=True); evidence=a.evidence.resolve(); evidence.mkdir(parents=True,exist_ok=True)
    root=project.parents[4]  # repository root from AgriSense_Unified_Integration_V2
    tests=project/'tests/parallel/p8_release_preparation'; scripts=project/'scripts/parallel/p8_release_preparation'
    py=sys.executable; env=os.environ.copy(); env['PYTHONDONTWRITEBYTECODE']='1'
    inv=project/'docs/M3/parallel/P8-release-preparation/SOURCE_INVENTORY.json'
    jobs=[
      ('cp01_accepted_28',[py,str(scripts/'run_cp01_regression.py'),'--tests',str(tests),'--junit',str(evidence/'CP01.junit.xml')]),
      ('cp02_r2_accepted_37',[py,str(scripts/'run_staging_tests.py'),'--tests',str(tests),'--junit',str(evidence/'CP02-R2.junit.xml')]),
      ('cp03_r1_accepted_62',[py,str(scripts/'run_cp03_synthetic_tests.py'),'--project-root',str(project),'--junit',str(evidence/'CP03-R1.junit.xml')]),
      ('cp04_documentation_8',[py,'-m','unittest','discover','-s',str(tests),'-p','test_cp04_documentation.py','-v']),
      ('production_source_inventory_git_objects',[py,str(scripts/'validate_inventory.py'),'--inventory',str(inv),'--repo-root',str(root)]),
    ]
    started_utc=datetime.now(timezone.utc).isoformat()
    results=[]; union=[]; total=0
    for name,cmd in jobs:
      started=time.monotonic(); proc=subprocess.run(cmd,cwd=root,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
      elapsed=time.monotonic()-started
      log=evidence/f'{name}.log'; log.write_text(proc.stdout,encoding='utf-8')
      ids=re.findall(r'(?m)^([\w.]+\([^\n]+\))$',proc.stdout)
      if name=='cp04_documentation_8':
        ids=[]
        for line in proc.stdout.splitlines():
          if line.startswith('test_') and ' ... ' in line and ' (' in line:
            _,qualified=line.split(' ... ',1)[0].split(' (',1)
            ids.append(qualified.rstrip(')'))
      if name.startswith('cp0') and name!='cp04_documentation_8':
        block=proc.stdout.split('COLLECTED_NODE_IDS_BEGIN\n',1)[-1].split('COLLECTED_NODE_IDS_END',1)[0] if 'COLLECTED_NODE_IDS_BEGIN' in proc.stdout else ''
        ids=[line.strip() for line in block.splitlines() if line.strip()]
        union.extend(ids); total+=len(ids)
      results.append({'name':name,'command':cmd,'returncode':proc.returncode,'elapsed_seconds':round(elapsed,6),
        'log_path':log.relative_to(evidence).as_posix(),'log_sha256':sha(log),'collected_node_ids':ids,
        'node_count':len(ids) if name.startswith('cp0') and name!='cp04_documentation_8' else None,
        'cp04_documentation_node_count':len(ids) if name=='cp04_documentation_8' else None})
      print(f'{name}: exit={proc.returncode} elapsed={elapsed:.3f}s log={log}')
      if proc.returncode:
        print(proc.stdout[-12000:]); break
    groups={r['name']:r.get('node_count') for r in results if r['node_count'] is not None}
    cp04_nodes=next((r['collected_node_ids'] for r in results if r['name']=='cp04_documentation_8'),[])
    expected={'cp01_accepted_28':28,'cp02_r2_accepted_37':37,'cp03_r1_accepted_62':62}
    if all(r['returncode']==0 for r in results) and groups==expected and total==127 and len(set(union))==127 and len(cp04_nodes)==8:
      status='PASS'
    else: status='FAIL_OR_INCOMPLETE'
    report={'status':status,'started_utc':started_utc,
      'interpreter':{'executable':py,'version':sys.version,'implementation':platform.python_implementation(),'platform':platform.platform()},
      'repo_head':subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip(),
      'scope':['accepted P8 CP01 28-node regression','accepted P8 CP02-R2 37-node staging-preflight controls',
       'accepted P8 CP03-R1 62-node synthetic controls','CP04 documentation structure/traceability tests','existing production source-inventory object validation'],
      'accepted_population':{'groups':groups,'total_nodes':total,'unique_node_ids':len(set(union)),
        'node_ids':union,'expected_total':127},
      'cp04_documentation_population':{'count':len(cp04_nodes),'node_ids':cp04_nodes},'results':results,
      'explicitly_not_run':['full backend suite','Flutter/client builds','embedded firmware/target build','real model inference',
       'external APIs/providers','server/broker/worker startup','owner database','staging/production deployment','physical validation'],
      'limitations':'Passing results establish only these exact test and static inventory checks. They do not prove correctness of every prose claim, whole-source correctness, central integration, production qualification or final M5 acceptance.'}
    out=evidence/'CP04_VALIDATION_REPORT.json'; out.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    print('REPORT',out,'STATUS',status,'ACCEPTED_NODES',total)
    return 0 if status=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
