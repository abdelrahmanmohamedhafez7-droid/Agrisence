#!/usr/bin/env python3
"""Read-only Gate02 static design & Step06 baseline verifier (Python stdlib only).

Never imports, executes, modifies or serves the user's project. This checker is
NOT evidence that the planned weather, catalog, orchestrator and simulator exist.
"""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

EXPECTED_ENVIRONMENTS={'open_field','greenhouse'}
EXPECTED_SCENARIOS={'plant_selected_crop','recommend_crop','monitor_existing_crop'}
EXPECTED_GRAPH={f'{e}:{s}' for e in EXPECTED_ENVIRONMENTS for s in EXPECTED_SCENARIOS}
FORBIDDEN_PREPLANT={'rule3','rule4','climate_model','disease_model','rule5'}
FORBIDDEN_OUTDOOR={'rule3','rule4','climate_model','greenhouse_observations'}
REQUIRED_EDGES={('rule1','rule2','DATA'),('weather_context','rule2','DATA_CONTEXT'),('climate_model','rule3','DATA'),('rule3','rule4','ORDER'),('irrigation_inputs','rule4','DATA'),('disease_model','rule5','DATA'),('rule5','environment_review','ADVISORY'),('decision_engine','simulator_feedback','SIM_ONLY')}


def load_json(path:Path):
    with path.open(encoding='utf-8') as f:return json.load(f)


def digest(path:Path):
    h=sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def check_package_manifest(folder:Path):
    manifest=folder/'GATE02_FILES_SHA256.txt'
    results=[]
    if not manifest.is_file():return False,['missing SHA256 manifest']
    for row in manifest.read_text(encoding='utf-8').splitlines():
        if not row.strip():continue
        bits=row.split('  ',1)
        if len(bits)!=2:return False,['invalid manifest row']
        expected,name=bits
        p=(folder/name).resolve()
        if p.parent != folder.resolve() or not p.is_file():
            results.append('invalid/missing: '+name)
        elif digest(p)!=expected:
            results.append('digest mismatch: '+name)
    return not results,results


def verify(project:Path,gate01_path:Path,spec_path:Path,output:Path)->dict:
    project=project.resolve(strict=True)
    spec_path=spec_path.resolve(strict=True)
    gate01_path=gate01_path.resolve(strict=True)
    output=output.resolve()
    if output == project or project in output.parents:
        raise ValueError('Refusing to write evidence inside the source project')
    if output == spec_path or output == gate01_path:
        raise ValueError('Output must not overwrite any input')
    spec=load_json(spec_path)
    gate01=load_json(gate01_path)
    graph=load_json(project/'config/workflow_graph.json')
    cases=load_json(project/'examples/unified_10_workflow_requests.json')
    crop_profiles=load_json(project/'config/profiles_dynamic_draft.json')
    checks={}
    def ck(name,condition,detail=None):
        checks[name]={'pass':bool(condition)}
        if detail is not None:checks[name]['detail']=detail

    ck('gate01_verified',gate01.get('result')=='PASS' and gate01.get('critical_files_same_as_step06') is True)
    ck('gate01_project_path',Path(gate01.get('project_root','')).resolve()==project)
    ck('baseline_sha256',gate01.get('source_baseline_sha256')==spec.get('baseline_sha256'))
    original=gate01.get('critical_file_comparisons',[])
    verified=[]; mismatches=[]
    for row in original:
        name=row.get('file','')
        # Path traversal protection because filenames are from imported evidence
        p=(project/name).resolve()
        if project not in p.parents:
            mismatches.append(name+' path outside project');continue
        if p.is_file() and digest(p)==row.get('sha256_step06') and row.get('status')=='MATCH':
            verified.append(name)
        else:mismatches.append(name)
    ck('critical_file_sha256_31_of_31',len(original)==31 and len(verified)==31 and not mismatches,{'matched':len(verified),'mismatch':mismatches})
    ck('design_schema_and_status',spec.get('schema_version')=='gate02-final-2.0' and spec.get('status')=='DESIGN_CANDIDATE_PENDING_WINDOWS_EVIDENCE_AND_REVIEW')
    ck('six_journeys',spec.get('user_journeys_count')==6 and len(spec.get('user_journeys',[]))==6)
    sj=spec.get('user_journeys',[])
    sj_ids={x.get('id') for x in sj}
    ck('six_journey_ids_exact',sj_ids==EXPECTED_GRAPH)
    ck('current_graph_six',graph.get('schema_version')=='1.0' and set(graph.get('plans',{}))==EXPECTED_GRAPH)
    ck('ten_concrete_design_cases',spec.get('concrete_baseline_cases_count')==10 and len(spec.get('concrete_baseline_cases',[]))==10)
    ids_design={x.get('id') for x in spec.get('concrete_baseline_cases',[])}
    ids_current={x.get('id') for x in cases}
    ck('ten_cases_match_existing_http_examples',ids_design==ids_current and len(cases)==10)
    ck('all_journeys_have_weather_contract',spec.get('weather_policy',{}).get('required_in_all_journeys') is True and all(x.get('weather')=='required_in_contract_with_explicit_unavailable_state' for x in sj))
    ck('auto_weather_is_not_claimed_existing',spec.get('weather_policy',{}).get('current_baseline_auto_fetch_complete') is False)
    ck('no_default_weather_location',spec.get('weather_policy',{}).get('location')=='explicit_farm_coordinates_no_default_location')
    ck('weather_error_states',{'location_required','weather_unavailable','weather_stale','weather_partial'}<=set(spec.get('weather_policy',{}).get('fallback_states',[])))
    ck('preplant_forbidden_components',all(FORBIDDEN_PREPLANT<=set(x.get('forbidden_components',[])) for x in sj if x.get('scenario')!='monitor_existing_crop'))
    ck('open_field_gh_forbidden',all(FORBIDDEN_OUTDOOR<=set(x.get('forbidden_components',[])) for x in sj if x.get('environment')=='open_field'))
    ck('monitor_with_image_optional',all('leaf_image' in x.get('optional_inputs',[]) for x in sj if x.get('scenario')=='monitor_existing_crop'))
    ck('gh_climate_opt_in',any('climate_model_then_rule3_if_six_readings_and_opt_in' in x.get('conditional_execution',[]) for x in sj))
    ck('scope_id_policy',set(spec.get('state_policy',{}).get('scope_keys',[]))=={'farm_id','plot_id','crop_id','device_id','session_id'})
    ck('readings_not_interchanged',spec.get('state_policy',{}).get('require_context_match') is True and spec.get('state_policy',{}).get('reject_stale_and_out_of_order') is True)
    ck('baseline_crop_count_is_two',set(crop_profiles.get('crops',{}))=={'tomato','cucumber'} and spec.get('crop_policy',{}).get('crop_catalog_exists_now_for_additional_egyptian_crops') is False)
    ck('catalog_independent_of_monitoring',spec.get('crop_policy',{}).get('recommendation_without_monitoring_models') is True and set(spec.get('crop_policy',{}).get('active_monitoring_models',[]))=={'tomato','cucumber'})
    ck('catalog_sources_required',spec.get('crop_policy',{}).get('profile_requires_sources_units_methods_soil_medium_season_region_environments') is True)
    es=spec.get('dependency_edges',[]);edges={(e.get('from'),e.get('to'),e.get('kind')) for e in es}
    ck('required_dependencies',REQUIRED_EDGES<=edges,{'required':len(REQUIRED_EDGES),'present':len(REQUIRED_EDGES & edges)})
    ck('no_rule3_result_to_rule4',('rule3','rule4','DATA') not in edges and spec.get('domain_policy',{}).get('rule3_to_rule4')=='ORDER_NOT_DIRECT_DATA_DEPENDENCY')
    ck('no_disease_to_irrigation',not any(e.get('from') in {'rule5','disease_model','environment_review'} and e.get('to') in {'rule4','pump','esp32','physical_actuator'} for e in es))
    ck('exclude_severity',spec.get('excluded_features')==['disease_severity'] and all('severity' not in str(e).lower() for e in es))
    ck('physical_off',spec.get('domain_policy',{}).get('physical_actuation_enabled') is False and spec.get('domain_policy',{}).get('physical_driver_not_commissioned') is True)
    ck('rule4_hard_guard',spec.get('domain_policy',{}).get('rule4_requires_independent_soil_water_threshold_guards') is True)
    ck('safety_priority',spec.get('priority_policy',[])[0]=='P0_hardware_emergency_and_interlock')
    ck('sim_only',('decision_engine','simulator_feedback','SIM_ONLY') in edges and spec.get('domain_policy',{}).get('simulation_feedback_only') is True)
    ck('gate_design_only',spec.get('gate02_is_design_not_implementation') is True and spec.get('forbidden_to_change_model_weights_or_rules_in_gate02') is True)
    ck('source_code_path_markers',(project/'api/unified_workflow.py').is_file() and (project/'rules/backend_adapter.py').is_file() and (project/'iot/adapters.py').is_file())
    tests=spec.get('acceptance_tests',[])
    ck('52_tests_planned',len(tests)==52 and len({x.get('id') for x in tests})==52 and all(x.get('state')=='planned_not_executed' for x in tests) and spec.get('acceptance_tests_executed')==0)
    with (spec_path.parent/'GATE02_ACCEPTANCE_TESTS.csv').open(encoding='utf-8-sig',newline='') as f:
        csv_tests=list(csv.DictReader(f))
    ck('test_csv_agrees_with_json',{x.get('id') for x in csv_tests}=={x.get('id') for x in tests} and len(csv_tests)==52)
    with (spec_path.parent/'GATE02_SIX_JOURNEYS.csv').open(encoding='utf-8-sig',newline='') as f:
        csv_journeys=list(csv.DictReader(f))
    ck('six_journeys_csv_agrees_with_json',{x.get('journey_id') for x in csv_journeys}==sj_ids and len(csv_journeys)==6)
    manifest_ok,issues=check_package_manifest(spec_path.parent)
    ck('package_sha256_manifest',manifest_ok,issues)
    failures=[k for k,v in checks.items() if not v['pass']]
    evidence={'schema_version':'gate02-windows-evidence-2.0','gate':'GATE02_RULE_DEPENDENCIES','result':'PASS' if not failures else 'FAIL',
        'evidence_kind':'STATIC_DESIGN_AND_BASELINE_ONLY','project_root':str(project), 'baseline_sha256':spec.get('baseline_sha256'),
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),'checks_total':len(checks),'checks_passed':sum(v['pass'] for v in checks.values()),
        'checks_failed':len(failures),'failed_check_ids':failures,'checks':checks,'critical_files_matched':len(verified),'graph_groups':len(graph.get('plans',{})),
        'concrete_cases':len(cases),'design_journeys':len(sj),'dependencies':len(es),'planned_acceptance_tests':len(tests),
        'new_orchestrator_implemented':False,'weather_service_auto_fetch_implemented':False,'new_crop_catalog_implemented':False,
        'simulator_connected_to_cycle':False,'physical_hardware_commissioned':False,'modifies_project':False,
        'warning':'A PASS proves baseline/design consistency only, never full implementation or field readiness.'}
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return evidence


def main():
    p=argparse.ArgumentParser(description='Static read-only Gate02 checker')
    p.add_argument('--project',type=Path,required=True);p.add_argument('--gate01',type=Path,required=True)
    p.add_argument('--design',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    try:
        result=verify(args.project,args.gate01,args.design,args.output)
        print(f"GATE02 STATIC DESIGN: {result['result']}")
        print(f"CHECKS: {result['checks_passed']}/{result['checks_total']}  FAILED: {result['checks_failed']}")
        print(f"BASELINE: {result['critical_files_matched']}/31  JOURNEYS: {result['design_journeys']}/6  CASES: {result['concrete_cases']}/10")
        print(f"EDGES: {result['dependencies']}  PLANNED FUTURE TESTS: {result['planned_acceptance_tests']}")
        print('PROJECT MODIFIED: NO   NEW FEATURES IMPLEMENTED: NO')
        print('EVIDENCE:',args.output.resolve())
        if result['failed_check_ids']:
            print('FAILED CHECKS:',', '.join(result['failed_check_ids']))
        return 0 if result['result']=='PASS' else 1
    except Exception as exc:
        print(f'GATE02 VERIFY ERROR: {type(exc).__name__}: {exc}',file=sys.stderr)
        return 2
if __name__=='__main__':raise SystemExit(main())
