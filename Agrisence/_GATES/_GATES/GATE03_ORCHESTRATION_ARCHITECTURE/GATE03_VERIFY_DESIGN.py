#!/usr/bin/env python3
"""Read-only Gate03 candidate architecture coherence check. Does not import project.

Validates design plus selected unchanged source-code facts. NOT test of features.
"""
from __future__ import annotations
import argparse,csv,hashlib,json,sys
from pathlib import Path
from datetime import datetime,timezone

def readjson(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
 p=argparse.ArgumentParser()
 p.add_argument('--project',required=True,type=Path)
 p.add_argument('--gate02',required=True,type=Path)
 p.add_argument('--design',required=True,type=Path)
 p.add_argument('--output',required=True,type=Path)
 a=p.parse_args()
 project=a.project.resolve(strict=True); gate02=readjson(a.gate02)
 design=readjson(a.design);out=a.output.resolve()
 if out==project or project in out.parents:raise ValueError('Output cannot be written inside source project')
 if out==a.design.resolve() or out==a.gate02.resolve():raise ValueError('Refusing to overwrite input')
 tests={}
 def ck(k,x):tests[k]=bool(x)
 ck('gate02_evidence_pass',gate02.get('result')=='PASS' and gate02.get('evidence_kind')=='STATIC_DESIGN_AND_BASELINE_ONLY')
 ck('gate02_37_checks',gate02.get('checks_passed')==37 and gate02.get('checks_failed')==0)
 ck('baseline_matches',gate02.get('baseline_sha256')==design.get('baseline_sha256'))
 ck('project_matches',Path(gate02.get('project_root','')).resolve()==project)
 ck('schema_draft',design.get('schema_version')=='gate03-architecture-candidate-1.0' and 'DRAFT' in design.get('status',''))
 ck('six_journeys',set(design.get('six_journeys',[]))=={f'{e}:{s}' for e in ('open_field','greenhouse') for s in ('recommend_crop','plant_selected_crop','monitor_existing_crop')})
 ck('weather_everywhere',design.get('weather_contract',{}).get('weather_scope')=='all_six_journeys')
 ck('weather_needs_coordinates',design.get('weather_contract',{}).get('input_required')==['latitude','longitude'])
 ck('weather_failure_states',{'provider_unavailable','location_required','stale','partial'}<=set(design.get('weather_contract',{}).get('result_status_enum',[])))
 ck('catalog_is_new',design.get('crop_catalog_contract',{}).get('exists_now') is False)
 ck('catalog_independent',design.get('crop_catalog_contract',{}).get('recommendation_independent_of_monitoring_models') is True)
 ck('catalog_sources',design.get('crop_catalog_contract',{}).get('reject_missing_units_methods_references') is True)
 ck('separate_state',design.get('state_contract',{}).get('reject_cross_plot_reuse') is True)
 ck('physical_disabled',design.get('orchestrator',{}).get('no_hardware_commands') is True and design.get('simulation_contract',{}).get('no_actuation_to_be_enabled_by_gate04') is True)
 ck('no_disease_to_pump',design.get('orchestrator',{}).get('rule5_environment_review')=='ADVISORY_NO_DEVICE_COMMAND')
 ck('rule3_order_only',design.get('orchestrator',{}).get('rule3_rule4_relation')=='ORDER_ONLY_NO_RULE3_PUMP_AUTHORIZATION')
 ck('disease_severity_excluded',design.get('excluded_features')==['disease_severity'])
 ck('baseline_features_not_claimed',not design.get('known_baseline_facts',{}).get('weather_auto_fetch_all_six') and not design.get('known_baseline_facts',{}).get('new_crop_catalog') and not design.get('implementation_started'))
 ck('six_matrix', (lambda x:len(x)==6 and {r['journey_id'] for r in x}==set(design.get('six_journeys',[])))(list(csv.DictReader((a.design.parent/'GATE03_SIX_JOURNEYS_MATRIX.csv').open(encoding='utf-8-sig',newline='')))))
 ck('backlog', (lambda x:len(x)>=10 and len({r['id'] for r in x})==len(x))(list(csv.DictReader((a.design.parent/'GATE03_GATE04_BACKLOG.csv').open(encoding='utf-8-sig',newline='')))))
 ck('package_manifest',all((a.design.parent/name).is_file() and digest(a.design.parent/name)==h for h,name in (line.split('  ',1) for line in (a.design.parent/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines() if line.strip())))
 graph=readjson(project/'config/workflow_graph.json')
 ck('baseline_graph_six',len(graph.get('plans',{}))==6 and set(graph['plans'])==set(design.get('six_journeys',[])))
 ck('greenhouse_weather_gap_genuine',all('weather_context' not in graph['plans'][k]['sequence'] for k in graph['plans'] if k.startswith('greenhouse:')))
 app=(project/'api/app.py').read_text(encoding='utf-8')
 ck('legacy_buffer_fact','buffer = DataBuffer()' in app)
 ck('existing_disabled_iot_fact','iot_adapter = DisabledESP32Adapter()' in app)
 ck('legacy_routes_preserved',all(x in app for x in ['@app.post("/api/v1/readings")','@app.post("/api/v1/cycle")']))
 ck('gate03_not_execution',design.get('design_checks_only') is True and design.get('acceptance_tests_executed_in_gate03')==0)
 failed=[k for k,v in tests.items() if not v]
 res={'gate':'GATE03_ORCHESTRATION_ARCHITECTURE','result':'PASS' if not failed else 'FAIL','evidence_kind':'DESIGN_CANDIDATE_STATIC_CHECK_ONLY','checks_total':len(tests),'checks_passed':sum(tests.values()),'failed_checks':failed,'verified_at_utc':datetime.now(timezone.utc).isoformat(),'project_root':str(project),'features_implemented':False,'project_modified':False,'note':'A PASS does not prove new APIs, weather fetch, catalog, simulation or orchestration are operational.'}
 out.parent.mkdir(parents=True,exist_ok=True)
 out.write_text(json.dumps(res,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
 print(f"GATE03 DRAFT DESIGN: {res['result']}")
 print(f"CHECKS: {res['checks_passed']}/{res['checks_total']}")
 print('PROJECT MODIFIED: NO | NEW FEATURES IMPLEMENTED: NO')
 print(f'EVIDENCE: {out}')
 if failed:print('FAILED:',', '.join(failed))
 return 1 if failed else 0

if __name__=='__main__':
 try:raise SystemExit(main())
 except Exception as e:
  print(f'GATE03 ERROR: {type(e).__name__}: {e}',file=sys.stderr);raise SystemExit(2)
