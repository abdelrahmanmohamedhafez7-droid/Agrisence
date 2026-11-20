"""AgriSense Gate04 P6: read-only evidence/source closure audit, no imports from project.
Outputs a bounded status, never claims that external simulator or agronomic
validation have passed. Python 3.9+; stdlib only.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
INPUT_FILES = {
    'P6_CLOSURE_VERIFY.py', 'RUN_P6_WINDOWS.ps1',
    'P2B_ACCEPTED_SOURCE_SHA256.json', 'README_START_HERE_AR.md',
    'P6_SCOPE_AND_DECISION.md',
}
EVIDENCE = {
    'M11A': ('M11A_SCOPED_JOURNEY', 'GATE04_M11A_WINDOWS_EVIDENCE.json', 'M11A_SCOPED_SIX_JOURNEY_DECISION_BUNDLE'),
    'M11B': ('M11B_SCOPED_IMAGE', 'GATE04_M11B_WINDOWS_EVIDENCE.json', 'M11B_SCOPED_IMAGE_RULE5_FUSION'),
    'M11C': ('M11C_DECISION_HISTORY', 'GATE04_M11C_WINDOWS_EVIDENCE.json', 'M11C_SCOPED_ADVISORY_DECISION_HISTORY'),
    'M11D': ('M11D_REAL_DISEASE_SMOKE', 'GATE04_M11D_REAL_DISEASE_WINDOWS_EVIDENCE.json', 'M11D_READ_ONLY_REAL_DISEASE_WEIGHTS_SMOKE'),
    'P1A': ('P1A_WEATHER_CONTRACT', 'GATE04_P1A_WINDOWS_EVIDENCE.json', 'P1A_WEATHER_GRAPH_CONTRACT'),
    'P1A_SMOKE': ('P1A_WEATHER_CONTRACT', 'GATE04_P1A_WEATHER_SMOKE_WINDOWS_EVIDENCE.json', 'P1A_DETERMINISTIC_SIX_JOURNEY_WEATHER_SMOKE'),
    'P1B': ('P1B_LIVE_WEATHER', 'GATE04_P1B_LIVE_WEATHER_WINDOWS_EVIDENCE.json', 'P1B_LIVE_OPEN_METEO_SIX_JOURNEY_PROBE'),
    'P2B': ('P2B_SIMPLE_SENSOR', 'GATE04_P2B_WINDOWS_EVIDENCE.json', 'P2B_SIMPLE_SENSOR_ONLY_RESEARCH_SCREEN'),
    'P2B_SMOKE': ('P2B_SIMPLE_SENSOR', 'GATE04_P2B_SENSOR_SMOKE_WINDOWS_EVIDENCE.json', 'P2B_SIMPLE_SENSOR_RESEARCH_HTTP_SMOKE'),
    'P3': ('P3_CROSS_RULE_ACCEPTANCE', 'GATE04_P3_CROSS_RULE_WINDOWS_EVIDENCE.json', 'P3_CROSS_RULE_SIX_JOURNEY_ACCEPTANCE'),
    'P4A': ('P4A_HF01_TEST_FILENAME_FIX', 'GATE04_P4A_HF01_SIMULATION_SOFTWARE_LOOP_WINDOWS_EVIDENCE.json', 'P4A_EXISTING_SOFTWARE_SIMULATION_LOOP_ACCEPTANCE'),
    'P5': ('P5_COMPONENT_LIFECYCLE', 'GATE04_P5_COMPONENT_LIFECYCLE_WINDOWS_EVIDENCE.json', 'P5_COMPONENT_LIFECYCLE_ACCEPTANCE'),
}
JOURNEYS = {(env, scenario) for env in ('open_field', 'greenhouse')
            for scenario in ('plant_selected_crop', 'recommend_crop', 'monitor_existing_crop')}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk: break
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def parse_sums(path: Path):
    items = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip(): continue
        m = re.fullmatch(r'([0-9a-f]{64})  ([^\r\n]+)', line)
        if not m: raise ValueError('Malformed SHA256SUMS entry')
        value, name = m.groups()
        p = Path(name)
        if not name or p.is_absolute() or '..' in p.parts or ':' in name or name in items:
            raise ValueError('Unsafe/duplicate SHA256SUMS path')
        items[name] = value
    return items


def check_kit():
    sums = parse_sums(HERE / 'KIT_SHA256SUMS.txt')
    if set(sums) != INPUT_FILES:
        raise ValueError('Kit membership mismatch')
    for rel, expected in sums.items():
        p = HERE / rel
        if not p.is_file() or p.is_symlink() or digest(p) != expected:
            raise ValueError('Kit SHA mismatch: ' + rel)
    return len(sums)


def check_source(root: Path, expected: dict):
    if len(expected) != 292: raise ValueError('Pinned source count must be 292')
    manifest = parse_sums(root / 'SHA256SUMS.txt')
    if not set(expected).issubset(manifest):
        raise ValueError('Project SHA256SUMS missing pinned files')
    for rel, want in expected.items():
        p = Path(rel)
        if p.is_absolute() or '..' in p.parts or ':' in rel:
            raise ValueError('Unsafe pinned file name')
        f = root / rel
        if f.is_symlink() or not f.is_file() or manifest[rel] != want or digest(f) != want:
            raise ValueError('Source SHA mismatch: ' + rel)
    app = (root / 'api/app.py').read_text(encoding='utf-8')
    if 'iot_adapter = DisabledESP32Adapter()' not in app:
        raise ValueError('Physical ESP32 adapter safety guard changed')
    return len(expected)


def snapshot_db(root: Path):
    """Read-only fingerprints; do not create or open database connections."""
    out = {}
    for base in (root/'data', root/'artifacts'):
        if not base.is_dir(): continue
        for f in base.rglob('*'):
            name=f.name.lower()
            if f.is_file() and (name.endswith(('.sqlite','.sqlite3','.db',
                    '.sqlite-wal','.sqlite-shm','.sqlite3-wal','.sqlite3-shm',
                    '.db-wal','.db-shm'))):
                out[str(f.relative_to(root))] = digest(f)
    return out


def insist(ok, msg):
    if not ok: raise ValueError(msg)


def test_evidence(e: dict, root: Path):
    for key, (_, _, expected_slice) in EVIDENCE.items():
        d = e[key]
        insist(d.get('gate') == 'GATE04_IMPLEMENTATION' and d.get('slice') == expected_slice,
               'Incorrect gate/slice in ' + key)
        insist(d.get('result', d.get('status')) == 'PASS', key + ' lacks PASS')
        # Some read-only smoke evidence does not serialize project_root; verify where present.
        if 'project_root' in d:
            insist(d['project_root'] == str(root), key + ' project path mismatch')
    a, b, c, d = (e[k] for k in ('M11A', 'M11B', 'M11C', 'M11D'))
    insist(a.get('full_test_exit_code') == 0 and a.get('pytest_passed', 0) >= 790 and
           a.get('six_journey_weather_called_in_http_tests') is True,
           'M11A six-journey baseline unverified')
    insist(b.get('full_test_exit_code') == 0 and b.get('pytest_passed', 0) >= 817 and
           b.get('disease_rule5_multipart_route_implemented') is True,
           'M11B Rule5 image integration unverified')
    insist(c.get('full_test_exit_code') == 0 and c.get('pytest_passed', 0) >= 855 and
           c.get('advisory_decision_history_implemented') is True and
           c.get('no_automatic_history_writes') is True,
           'M11C advisory history unverified')
    rr = d.get('results') or {}
    insist(d.get('real_disease_predictor_mocked') is False and
           d.get('no_project_source_changes') is True and
           all(rr.get(crop, {}).get('result') == 'PASS' and
               rr.get(crop, {}).get('safety_contract_passed') is True and
               rr.get(crop, {}).get('http_status') == 200 for crop in ('cucumber', 'tomato')),
           'M11D real-weights smoke unverified')
    p1a, s1a, w = (e[k] for k in ('P1A', 'P1A_SMOKE', 'P1B'))
    insist(p1a.get('static_passed') is True and p1a.get('full_test_exit_code') == 0 and
           p1a.get('pytest_passed', 0) >= 877 and
           p1a.get('static_checks', {}).get('six_weather_nodes') is True,
           'P1A Weather graph not accepted')
    insist(s1a.get('full_test_exit_code') == 0 and s1a.get('pytest_passed', 0) >= 109,
           'P1A deterministic Weather smoke unverified')
    journeys = w.get('journeys') or []
    observed = [(x.get('environment'), x.get('scenario')) for x in journeys]
    insist(w.get('live_external_weather_verified') is True and
           w.get('all_six_http_journeys_tested') is True and
           w.get('real_open_meteo_fetch_calls') == 1 and
           len(journeys) == 6 and set(observed) == JOURNEYS and len(set(observed)) == 6 and
           all(x.get('result') == 'PASS' and x.get('weather_status') == 'completed' and
               x.get('forecast_available') is True and x.get('scope_exact') is True and
               x.get('weather_scored') is False for x in journeys),
           'P1B live six-journey Weather not accepted')
    p2, s2 = e['P2B'], e['P2B_SMOKE']
    insist(p2.get('static_passed') is True and p2.get('full_test_exit_code') == 0 and
           p2.get('pytest_passed', 0) >= 897 and
           p2.get('enabled_new_crops') is False and
           p2.get('hardware_enabled') is False,
           'P2B research screening unverified')
    insist(s2.get('selected_tests_exit_code') == 0 and s2.get('pytest_passed', 0) == 20,
           'P2B HTTP screening smoke unverified')
    p3 = e['P3']; m3 = p3.get('matrix_tests') or {}; f3 = p3.get('full_regression') or {}
    insist(p3.get('project_source_unchanged') is True and
           p3.get('project_database_unchanged') is True and
           f3.get('exit_code') == 0 and f3.get('passed', 0) >= 897 and
           m3.get('exit_code') == 0 and m3.get('passed') == 24 and m3.get('skipped') == 0,
           'P3 cross-rule matrix unverified')
    p4 = e['P4A']; f4 = p4.get('full_regression') or {}; s4 = p4.get('p4a_software_tests') or {}
    insist(p4.get('source_unchanged') is True and p4.get('project_database_unchanged') is True and
           f4.get('exit_code') == 0 and f4.get('passed', 0) >= 897 and
           s4.get('exit_code') == 0 and s4.get('passed') == 26 and s4.get('skipped') == 0 and
           p4.get('physical_hardware_enabled') is False and
           p4.get('actuator_command_executed') is False and
           p4.get('production_simulator_ingestion_bridge_created') is False,
           'P4A simulation software-loop evidence incomplete')
    p5 = e['P5']; f5 = p5.get('full_regression') or {}
    l5 = p5.get('existing_lifecycle_tests') or {}; m5 = p5.get('p5_matrix_tests') or {}
    insist(p5.get('source_files_pinned') == 292 and p5.get('project_source_unchanged') is True and
           p5.get('project_database_unchanged') is True and
           p5.get('active_registries_unchanged') is True and
           p5.get('physical_hardware_enabled') is False and
           f5.get('exit_code') == 0 and f5.get('passed', 0) >= 897 and
           l5.get('exit_code') == 0 and l5.get('passed') >= 54 and l5.get('skipped') == 0 and
           m5.get('exit_code') == 0 and m5.get('passed') == 19 and m5.get('skipped') == 0,
           'P5 component lifecycle not accepted')
    return len(e)


def closure_table():
    return [
      {'workstream':'04A_weather','status':'PASS_TESTED_SCOPE',
       'evidence':['P1A','P1A_SMOKE','P1B'],
       'limits':'Live Cairo demo test; Weather is context, not approved planting scoring; future availability not guaranteed.'},
      {'workstream':'04B_crop_selection_and_ranking','status':'PARTIAL_RESEARCH_ONLY',
       'evidence':['P2B','P2B_SMOKE'],
       'limits':'Opt-in sensor screening only. Eight research candidates not activated; no field-approved comparable multi-crop recommendation.'},
      {'workstream':'04C_decision_engine','status':'PASS_STRUCTURAL_ONLY',
       'evidence':['M11A','M11B','M11C','M11D','P3'],
       'limits':'Branching and safety accepted; agronomic conflict resolution/field thresholds unvalidated; disease weights smoke not accuracy validation.'},
      {'workstream':'04D_component_lifecycle','status':'PASS_TESTED_SCOPE',
       'evidence':['P5'],
       'limits':'Temporary profile/registry lifecycle and rollback only; new research crop promotion not tested as approved production activation.'},
      {'workstream':'04E_simulation_iot','status':'PARTIAL_TEST_DRIVER_NOOP',
       'evidence':['P4A'],
       'limits':'Test driver with virtual no-op ACK; no production simulator ingestion bridge or external simulator, no agronomic dynamics, no physical commands.'},
    ]


def render_md(evidence, source_count: int, evidence_hashes: dict, result: dict):
    s = [
      '# AgriSense — Gate04 P6 Formal Closure Audit (Windows)', '',
      'التاريخ UTC: ' + result['verified_at_utc'],
      '',
      '**القرار:** `' + result['decision'] + '`',
      '',
      'هذا التقرير يعتمد على Evidence محفوظة في مجلد `_GATES` وفحص SHA-256 مباشر للـSource الحالي؛ لا يُعيد تشغيل الاختبارات أو Open-Meteo ولا يثبت دقة زراعية.',
      '',
      '- Source hashes: **' + str(source_count) + ' / ' + str(source_count) + '**، Hardware adapter ما زال Disabled.',
      '- Previous Windows regression (P5): **' + str(evidence['P5']['full_regression']['passed']) + ' passed, ' + str(evidence['P5']['full_regression']['skipped']) + ' skipped**.',
      '- Previous P5 Lifecycle: **54 passed**؛ P5 Matrix: **19 passed**.',
      '- Current project source/reg DB not modified by P6. No model inference, sensor ingestion or network call during P6.',
      '',
      '| Workstream | نتيجة قبول نطاق البرمجيات | القيود المعلنة |',
      '|---|---|---|',
    ]
    labels = {'04A_weather':'04A Weather','04B_crop_selection_and_ranking':'04B Crop Ranking',
              '04C_decision_engine':'04C Decision Engine','04D_component_lifecycle':'04D Component Lifecycle',
              '04E_simulation_iot':'04E Simulation / IoT'}
    for c in result['workstreams']:
        s.append('| ' + labels[c['workstream']] + ' | `' + c['status'] + '` | ' + c['limits'].replace('|','/') + ' |')
    s += [
      '',
      '## قرار Gate04',
      '',
      '**لا نعلن `FULL_GATE04_COMPLETE` أو صلاحية زراعية ميدانية.**',
      'الجزء البرمجي الحالي ذو حدود محددة مؤهل للدخول في اختبارات Gate05 المشروطة، ولا يعني إغلاق البنود غير المنفذة.',
      '',
      '## العناصر المفتوحة (لا تتحول إلى PASS باجتياز Tests)',
      '',
      '1. Crop Profiles للمحاصيل الجديدة لم تعتمد لمصر أو Calibration; الـP2B Screening فقط بحثية وتعمل عند Opt-in.',
      '2. تعارضات القواعد الزراعية والعتبات لم تُثبت بالميدان؛ Safety blocking ناجح على مستوى العقد البرمجي.',
      '3. Simulator الفريق الخارجي / Production Ingestion Bridge / Feedback الزراعية الفعلية لم تنفذ؛ P4A مجرد Software Test Driver وNo-op.',
      '4. أوزان Disease Models اختبرت تشغيليًا بصور صناعية فقط؛ لم تثبت دقة ميدانية.',
      '5. 2 Skipped من Regression الأساسية قائمة في نتائج Windows المقبولة؛ يجب توثيق سببها في Gate05 ولا يُعدان Passed.',
      '6. لا توجد موافقة لتشغيل Physical ESP32 أو مضخات أو أوامر ري.',
      '',
      '## Gate05 — Next',
      '',
      'تبدأ Gate05 باختبارات E2E للست رحلات/10 variations، وحالات weather failure, scope, stale samples, image/Rule5, climate guard, crop screening, history, lifecycle, virtual ACK، مع فصل external dependencies في التقرير النهائي.',
      '',
      '## Evidence snapshots (SHA-256 of files read at audit time)', '',
      '| Stage | SHA-256 |', '|---|---|',
    ]
    for key in EVIDENCE:
        s.append('| '+key+' | `'+evidence_hashes[key]+'` |')
    s += ['', 'تقرير P6 لا يعدّل Step06 المرجعي أو الكود/الأوزان/قواعد بيانات Step07.']
    return '\n'.join(s)+'\n'


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--gates',type=Path,required=True)
    ap.add_argument('--output-json',type=Path,required=True)
    ap.add_argument('--output-md',type=Path,required=True)
    args=ap.parse_args()
    root=args.project.resolve()
    gates=args.gates.resolve()
    insist(root.is_dir() and not args.project.is_symlink() and
           root.name=='AgriSense_Unified_Integration_V2' and root.parent.name=='STEP07_ACTIVE' and
           gates.name=='_GATES' and root.parent == gates.parent,
           'Wrong Step07 / _GATES workspace')
    insist(HERE.name == 'P6_GATE04_CLOSURE_AUDIT' and HERE.parent.name=='GATE04_IMPLEMENTATION' and
           HERE.parent.parent.resolve()==gates, 'Wrong P6 kit location')
    for p in (args.output_json,args.output_md):
        insist(p.parent.resolve()==HERE and not p.exists(), 'P6 output must be new in kit folder: '+str(p))
    print('[1/4] Verifying P6 kit integrity and pinned project source (read-only)',flush=True)
    kit_count=check_kit()
    expected=read_json(HERE/'P2B_ACCEPTED_SOURCE_SHA256.json')
    source_count=check_source(root,expected)
    db_before=snapshot_db(root)
    print('[2/4] Checking P1–P5 and M11 evidence from accepted Windows runs',flush=True)
    evidence={}; hashes={}
    for key,(folder,name,_) in EVIDENCE.items():
        path = gates/'GATE04_IMPLEMENTATION'/folder/name
        insist(path.is_file() and not path.is_symlink(), 'Missing evidence '+key+': '+str(path))
        hashes[key]=digest(path)
        evidence[key]=read_json(path)
    evidence_count=test_evidence(evidence,root)
    print('[3/4] Classifying tested scope vs open blockers (no field claims)',flush=True)
    result={'gate':'GATE04_IMPLEMENTATION','slice':'P6_FORMAL_CLOSURE_READ_ONLY',
            'verified_at_utc':datetime.now(timezone.utc).isoformat(),
            'project_root':str(root), 'kit_sha_verified_files':kit_count,
            'source_sha_verified_files':source_count, 'evidence_files_checked':evidence_count,
            'evidence_sha256':hashes,
            'latest_windows_full_regression':{'passed':evidence['P5']['full_regression']['passed'],
                        'skipped':evidence['P5']['full_regression']['skipped']},
            'workstreams':closure_table(),
            'decision':'CONDITIONAL_SOFTWARE_BASELINE_ACCEPTED_OPEN_LIMITATIONS',
            'unconditional_gate04_complete':False,
            'gate05_scoped_testing_can_begin':True,
            'real_external_simulator_accepted':False,
            'production_multi_crop_approved':False,
            'field_validation_claimed':False,
            'physical_hardware_enabled':False,
            'p6_project_source_modified':False,
            'p6_project_database_modified':False,
            'p6_db_files_checked':len(db_before),
            'result':'PASS_WITH_DECLARED_LIMITATIONS'}
    print('[4/4] Rechecking source and evidence hashes, saving P6 reports outside project',flush=True)
    insist(check_source(root,expected)==source_count,'Source changed during audit')
    insist(snapshot_db(root)==db_before,'Project database changed during P6 audit')
    for key,(folder,name,_) in EVIDENCE.items():
        path=gates/'GATE04_IMPLEMENTATION'/folder/name
        insist(digest(path)==hashes[key], 'Evidence changed during audit: '+key)
    json_content=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    md_content=render_md(evidence,source_count,hashes,result)
    # Write outputs only to kit directory, never project. Do not overwrite.
    with args.output_json.open('x',encoding='utf-8') as f: f.write(json_content)
    with args.output_md.open('x',encoding='utf-8') as f: f.write(md_content)
    print('GATE04 P6 FORMAL CLOSURE AUDIT: PASS_WITH_DECLARED_LIMITATIONS',flush=True)
    print('FULL_GATE04_COMPLETE: FALSE (external/agronomic requirements remain)',flush=True)
    print('GATE05_SCOPED_TESTING_READY: TRUE',flush=True)
    print('EVIDENCE: '+str(args.output_json),flush=True)
    print('REPORT: '+str(args.output_md),flush=True)
    return 0

if __name__=='__main__':
    try: raise SystemExit(main())
    except (ValueError,OSError,KeyError,TypeError,json.JSONDecodeError) as exc:
        print('GATE04 P6 AUDIT: BLOCKED — '+str(exc),file=sys.stderr,flush=True)
        raise SystemExit(1)
