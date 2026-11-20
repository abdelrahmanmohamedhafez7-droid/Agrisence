#!/usr/bin/env python3
"""Gate01 evidence collector: stdlib only; no project imports/network/mutations."""
from __future__ import annotations
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()

def get_routes(path, obj):
    result=[]
    if not path.is_file():
        return result
    tree=ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
    for node in ast.walk(tree):
        if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            continue
        for deco in node.decorator_list:
            if not isinstance(deco,ast.Call) or not isinstance(deco.func,ast.Attribute):
                continue
            fun=deco.func
            if not isinstance(fun.value,ast.Name) or fun.value.id!=obj:
                continue
            if fun.attr not in ('get','post','put','patch','delete') or not deco.args:
                continue
            endpoint=deco.args[0]
            if isinstance(endpoint,ast.Constant) and isinstance(endpoint.value,str):
                result.append({'method':fun.attr.upper(),'path':endpoint.value,'function':node.name,'line':node.lineno})
    return sorted(result,key=lambda x:(x['path'],x['method']))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--project',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    project=args.project.resolve()
    output=args.output.resolve()
    if not (project/'api/app.py').is_file() or not (project/'api/unified_workflow.py').is_file():
        raise SystemExit('ERROR: This is not the AgriSense Unified project root')
    # Never write inside the active project tree. Evidence belongs to sibling gate folder.
    try:
        output.relative_to(project)
    except ValueError:
        pass
    else:
        raise SystemExit('ERROR: Output must be outside the active project directory')
    baseline=json.loads((HERE/'STEP06_BASELINE_CORE_HASHES.json').read_text(encoding='utf-8'))
    comparisons=[]
    mismatched=[]
    missing=[]
    for rel,expected in baseline['files'].items():
        path=project.joinpath(*rel.split('/'))
        actual=digest(path) if path.is_file() else None
        status='MATCH' if actual==expected else ('MISSING' if actual is None else 'DIFFERENT')
        if status=='MISSING':missing.append(rel)
        elif status=='DIFFERENT':mismatched.append(rel)
        comparisons.append({'file':rel,'status':status,'sha256_actual':actual,'sha256_step06':expected})
    graph_path=project/'config/workflow_graph.json'
    graph=json.loads(graph_path.read_text(encoding='utf-8')) if graph_path.is_file() else {}
    plans=graph.get('plans',{})
    expected_plans={f'{e}:{s}' for e in ('open_field','greenhouse') for s in ('recommend_crop','plant_selected_crop','monitor_existing_crop')}
    graph_keys_match=set(plans)==expected_plans
    base_routes=get_routes(project/'api/app.py','app')
    wf_routes=get_routes(project/'api/unified_workflow.py','router')
    mandatory_workflow={('POST','/evaluate'),('POST','/monitor')}
    routes_ok=mandatory_workflow<= {(r['method'],r['path']) for r in wf_routes}
    assessment='PASS' if not mismatched and not missing and graph_keys_match and routes_ok else 'REVIEW_REQUIRED'
    evidence={
      'schema_version':'1.0',
      'audit_gate':'GATE01_WORKFLOW_AUDIT',
      'result':assessment,
      'collected_at_utc':datetime.now(timezone.utc).isoformat(),
      'project_root':str(project),
      'source_baseline_archive':baseline['baseline_archive'],
      'source_baseline_sha256':baseline['sha256_archive'],
      'critical_file_count':len(comparisons),
      'critical_files_same_as_step06':not mismatched and not missing,
      'missing_files':missing,
      'different_files':mismatched,
      'critical_file_comparisons':comparisons,
      'workflow_graph_schema':graph.get('schema_version'),
      'workflow_graph_plan_keys':sorted(plans),
      'workflow_graph_has_six_groups':graph_keys_match,
      'concrete_scenario_count_expected':10,
      'api_app_routes_static':base_routes,
      'api_workflow_routes_static':wf_routes,
      'workflow_post_routes_present':routes_ok,
      'security_note':'static read-only evidence, not an execution, deployment or scientific approval',
    }
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('GATE01 EVIDENCE:',assessment)
    print('CRITICAL FILES:',len(comparisons),'MATCH:',len(comparisons)-len(missing)-len(mismatched), 'MISSING:',len(missing),'DIFFERENT:',len(mismatched))
    print('GRAPH PLANS:',len(plans),'ROUTES:',len(base_routes)+len(wf_routes))
    print('EVIDENCE:',output)
    print('NOTE: Gate01 audit remains IN_PROGRESS until reviewed and approved')
    return 0 if assessment=='PASS' else 2
if __name__=='__main__':
    sys.exit(main())
