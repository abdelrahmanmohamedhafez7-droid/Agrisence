"""Build additive, explicitly partial R3 census evidence. Never mutates source."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'config/workflow_graph.json').is_file())
REPO = Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],text=True).strip())
D = ROOT / 'docs/M3/parallel/P4-embedded'
E = D / 'evidence'
BASE = 'ad0ee98dfd76346f7e0e341b0558d8a023cf08d3'
A4 = '40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9'
PUBLISHED = '34d01675efeff6078541c9c1e0a26c6f147da906'

def git(*args): return subprocess.check_output(['git',*args],cwd=REPO,text=True).strip()
def save(name,obj): (E/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def pin(path,commit=BASE):
    p=str((ROOT/path).relative_to(REPO))
    return {'path':p,'commit_sha':commit,'blob_sha':git('rev-parse',f'{commit}:{p}')}
def load(name): return json.loads((E/name).read_text())

journey_sources = ['api/unified_workflow.py','services/workflow_graph.py','config/workflow_graph.json','models/crop_model_router.py','config/crop_models.json','agrisense/registry.py','agrisense/api.py','api/app.py','services/preplanting_service.py','data_collection/data_buffer.py','config/settings.py','config/model_config.json']
rows=[]
for idx,(env,scenario) in enumerate([('open_field','plant_selected_crop'),('open_field','recommend_crop'),('open_field','monitor_existing_crop'),('greenhouse','plant_selected_crop'),('greenhouse','recommend_crop'),('greenhouse','monitor_existing_crop')],1):
    monitor=scenario=='monitor_existing_crop'
    rows.append({'journey':f'J{idx}','environment':env,'scenario':scenario,
      'entry':'/api/v1/workflow/evaluate; /api/v1/workflow/monitor (multipart monitoring only)',
      'plan':json.loads((ROOT/'config/workflow_graph.json').read_text())['plans'][f'{env}:{scenario}']['sequence'],
      'executable_owner':'api/unified_workflow.py::_result (branches, not a generic dynamic graph interpreter)',
      'required_inputs':['enabled supported crop'] if monitor else ['soil object']+(['enabled supported selected crop'] if scenario=='plant_selected_crop' else ['selected crop must be absent']),
      'rule1':'optional soil monitoring; missing soil reported, typed incompatible soil withheld' if monitor else 'evaluate_preplanting -> guarded analyze_soil -> registered Rule 1',
      'rule2':'not rerun' if monitor else 'guarded evaluate_crops; advisory ranking, no planting clearance; optional nutrition does not change score',
      'rule3':'greenhouse only; explicit run_climate_cycle, six cadenced scope readings then run_cycle/evaluate_request' if monitor and env=='greenhouse' else 'prohibited/not applicable',
      'rule4':'optional item.irrigation -> _independent_rule4; independent of climate and disease; open-field explicit software simulation' if monitor else 'prohibited',
      'rule5':'optional real uploaded image -> disease_predict -> evaluate_disease_prediction; advisory-only environmental handoff' if monitor else 'prohibited',
      'models':'tomato/cucumber only where registered; profile crop support is not model support; unknown model/version is not defaulted' if monitor else 'no climate/disease invocation',
      'degradation':'no image -> awaiting_leaf_image; only dedicated unavailable exceptions degrade optional branches; invalid image/MIME/version and unexpected errors are not fabricated absence' if monitor else 'missing optional evidence -> partial advisory, no invented weather/location/NPK',
      'allowed_physical_actuators':[], 'prohibited_physical_actuators':['pump','window_a','window_b','chemical/treatment delivery'],
      'backend_responsibility':'input validation, registered decisions, independent branch degradation; simulation ledgers are separate routes',
      'firmware_responsibility':'future commissioned independent local safety and bounded command execution; not executed by workflow',
      'verification':'STATIC_EXECUTABLE_ROUTING_REVIEW; seven bounded host graph/router checks separately recorded; no new six HTTP journey or real-model run'})
save('CP01_R3_JOURNEY_ROUTING_MATRIX.json',{'subject_sha':BASE,'disposition':'CLOSED_WITH_DOCUMENTED_QUALIFICATION','source_pins':[pin(x) for x in journey_sources],'rows':rows,
 'source_ranges':{'api/unified_workflow.py':['69-262','950-1205','1206-1403 (executable AST routing reviewed; comments not fully reviewed)','1406-1518'],'api/app.py':['2400-2485; remainder executable AST output truncated, not full function signoff'],'services/preplanting_service.py':['guard/invocation symbols indexed; not full implementation signoff']},
 'material_findings':['Historical M3-A open-field Rule 4 not-wired claim is superseded by BASE optional independent Rule 4 branch.', 'Graph validates six allowed plans and order but does not dynamically execute arbitrary JSON node implementations.', 'Default crop is registry configuration, not unknown-crop inference fallback.', 'Workflow has no physical command dispatch; F03 command authorization cannot be inferred from advisory output.'],
 'qualifications':['Closure is executable journey routing census, not full scientific implementation review (R3-C) or end-to-end command review (R3-B).','No new model loads, six-journey HTTP requests, device interoperability or physical checks.','G03 durable capture/image ownership and G04 automation/command integration remain future separately authorized work.']})

science_sources=['iot/sensor_math_reference.py','iot/sensor_profile_catalog.py','iot/f02c_contracts.py','iot/f02c_read.py','iot/f02c_worker.py','preprocessing/feature_compatibility.py','data_collection/data_buffer.py','preprocessing/data_validator.py','config/model_config.json','config/settings.py']
save('CP01_R3_SCIENCE_AND_FRESHNESS_CENSUS.json',{'subject_sha':BASE,'status':'PARTIAL_SOURCE_REVIEW_NARROWED','source_pins':[pin(x) for x in science_sources],
 'reviewed_ranges':{'iot/sensor_math_reference.py':['490-753','939-985'],'iot/f02c_contracts.py':['56-181','412-589','596-694'],'iot/f02c_read.py':['460-509','674-824'],'iot/sensor_profile_catalog.py':['71-217 (complete output)','297-432 output truncated: not signed off'],'data_collection/data_buffer.py':['full file'],'preprocessing/data_validator.py':['1-100 only']},
 'raw_representations':[
 {'type':'register','actual':'SourceEvidence raw tuple[int,...], each 0..65535, unit register; RegisterSpec width 16/32, signed, byte/word order, dimensional scale/offset, limits, variant/method/profile','boundary':'offline typed reference, not proof of F01 wire or current ingress support'},
 {'type':'counter','actual':'SourceEvidence flow_pulses integer count <= 2^53-1; CounterObservation boot; counter_delta requires same source/profile/boot, increasing time, explicit modulus, no_wrap/confirmed_single_wrap and classification evidence','boundary':'reset/ambiguous/cross-boot delta refused; count not volume'},
 {'type':'switch','actual':'SourceEvidence float_switch boolean or None; explicit independent polarity/commissioned config, scope and skew; derived discrete tank state','boundary':'no percentage fabricated; not proof of wire support'},
 {'type':'ADC','actual':'No generic raw ADC encoding accepted by reviewed SourceEvidence raw branches; raw register and illuminance/flow count branches are explicit','boundary':'does not establish absence from every firmware/source file; native driver/ADC contract remains future or unreviewed'}],
 'eligibility_layers':{'structural':'F01 envelope/type validation only','bound':'current server principal/session/boot/credential/binding/resource; device claim cannot grant authority','normalized':'reviewed profile, matching kind/method/unit/stage/range, transformation outcome; not calibration or model authority','fresh_consumer':'F02-C approved synthetic policy; source-at-receipt and source-at-evaluation distinct from receipt age; current read requires authorized FRESH current_available','model':'independent consumer contract guard, feature shape/method/scope/time/provenance; offline MeasurementResult explicitly requires model_eligible=False','physical':'separate commissioning, calibration, electrical and measured physical evidence; none established'},
 'freshness_findings':['Source chronology uses parsed source time; sequence cannot order different boots.','Latest attempt, eligible selection and historical last-known are different. Newer unusable attempt withholds old current value.','STALE selection is history only, never current_available. Historical entitlement is separately revalidated.','Read authorization compares originating event authority with current session, boot, credential, binding, tenant and resource; denied current value/provenance are redacted.','Device quality fault/bad/error withholds; reassuring good cannot rescue unsupported normalization.','Policy approved=True alone is insufficient: synthetic_simulation qualification, configuration digest/registered durable identity and per-type windows apply. No universal MCU sampling policy follows.'],
 'climate':{'ordered_features':json.loads((ROOT/'config/model_config.json').read_text())['input']['features'],'readings':6,'interval_minutes':5,'interval_tolerance_seconds':6,'forecast_horizon_minutes':10,'latest_input_max_age_seconds':600,'tomato_engineered_features':120,'cucumber_engineered_features':122,'qualification':'source contract, not validated forecast quality. Tomato CatBoost diagnostic-only persistence_fallback is explicit, not arbitrary cross-model fallback. MCU cadence is not set by this model history contract.'},
 'non_equivalences':['MQ135 is not independently calibrated CO2 ppm','lux is not PPFD/DLI/Iglob','pulses are not litres','floats are not tank percent','PWM is not actual window position','one BME280 is not independent indoor/outdoor evidence','device NPK is not a laboratory plant-available result'],
 'remaining_exact':['iot/sensor_profile_catalog.py: ProfileAuthority current registry resolution/integration and execute-reference paths after line 297 require nontruncated review.','iot/f02c_worker.py: full projection producer/transaction/identity path has not been reviewed in R3.','preprocessing/feature_compatibility.py: complete R1–R5/model consumer contract mapping, not just invocation guards.','Remaining scientific reference transformations outside listed ranges and their calibration/profile consumers; preprocess validator lines 101 onward.']})

tracked=git('ls-tree','-r','--name-only',BASE,str(ROOT.relative_to(REPO))).splitlines()
chain=[]
for path in tracked:
 rel=str(Path(path).relative_to(ROOT.relative_to(REPO)))
 if rel.startswith(('iot/f03','iot/f04','scripts/f04_broker/')):
  chain.append({**pin(rel),'lines':len((REPO/path).read_text().splitlines()),'review_status':'DISCOVERED_EXACT_SOURCE_NOT_FULL_R3_SEMANTIC_SIGNOFF'})
save('CP01_R3_F03_F04_CONSUMER_CHAIN.json',{'subject_sha':BASE,'status':'OPEN_ESSENTIAL_CENSUS_GAP','discovered_sources':chain,'preserved_findings':'CP01_R2_SEMANTIC_FINDINGS.json; CP01_R2_SEMANTIC_SOURCE_REVIEW.md',
 'supported_command_mapping_from_R2':{'pump_run':'F03 issued wire -> F01 run with authorized_runtime_s','pump_stop':'F03 ledger-side stop target -> F01 stop','window_state':'F03 -> F01 set_state desired_state'},
 'not_yet_verified_end_to_end':'No R3 claim that all producer->validation->authorization->storage/effect/refusal->test chains are complete.',
 'precise_resume_boundary':['Read iot/f03_prepare.py + f03_authority.py before connected/outbox issuance, then f03_inbox.py/f03_domain.py/f03_ledger.py/f03_reconciliation.py storage/effects and schema consumers. These are discovered owners, not only the three wire intents.','Read f04_mqtt_principal.py/f04_principal.py/f04_tls.py with gateway/runtime/stages and scripts/f04_broker/f04_identity_forward.c (477 lines), broker_harness.py (362), build_f04_plugin.sh (36). R2 transport/verifier tests do not cover every owner.'],
 'preserved_qualifications':['PUBACK != device ACK != result != durable receipt != physical confirmation.','SENT is dispatch evidence, unknown remains uncertain.','Payload node/client ID/subscriber TLS cannot establish publisher identity.','G03 capture durable owner and G04 automation are future dependencies, not reasons by themselves to keep census open. Actual unread effect/identity consumers above are the gap.']})

prior=load('CP01_R2_A4_ARTIFACT_CLASSIFICATION.json')
a4root=ROOT.relative_to(REPO)/'docs/M3/parallel/A4'
a4paths=git('ls-tree','-r','--name-only',A4,str(a4root)).splitlines()
known={x['source']['path']:x for x in prior['artifacts']}
artifacts=[]
for p in a4paths:
 if any(s in p for s in ['/packages/embedded/','/conformance/','interface-inventory','interface-status']) or p in known:
  old=known.get(p)
  artifacts.append({'path':p,'blob_sha':git('rev-parse',f'{A4}:{p}'),'commit_sha':A4,'disposition':old['classification'] if old else None,'reason':old['reason'] if old else 'Exact path discovered; semantic review not complete. No reusable disposition invented.','classification_provenance':'preserved R2, artifact-level not per-entry completion' if old else 'UNREVIEWED','current_authority':'BASE F01/F02/F03/F04 and actual registered consumers, not A4 prose','future_usage':'No firmware authority granted; only specifically reconciled fixtures can later be selected.'})
save('CP01_R3_A4_FINAL_CROSSWALK.json',{'A4_FINAL':A4,'status':'INCOMPLETE_PER_ENTRY_REVIEW','artifacts':artifacts,'remaining_exact':['PACKAGE_MANIFEST.json, PACKAGE_SOURCES.json and README.md still lack complete content reconciliation.','contract-coverage.json, interface-inventory.json and interface-status-matrix.json require per-entry, not file-level, comparison.','Conformance tooling listed here is discovered, not all semantically reviewed. Embedded fixture references must be followed from manifests/inventories; this list is not claimed to exhaust transitive embedded fixture dependencies.'],'qualification':'Null disposition deliberately denotes unfinished review, not BLOCKED and not an allowed final disposition. No full A4/A7 campaign run.'})

save('CP01_R3_TEST_RESULTS.json',{'subject_sha':BASE,'new_R3':{'suite':'tools/check_cp01_r3_routing.py','command':'PYTHONDONTWRITEBYTECODE=1 AGRISENSE_DB_PATH=/tmp/p4-cp01-r3-review.sqlite3 /tmp/p4-cp01-r2-venv/bin/python <P4>/tools/check_cp01_r3_routing.py','framework':'stdlib unittest','executed':7,'passed':7,'failed':0,'duration_seconds_reported':0.001,'exit_code':0,'qualification':'Six-plan validation, prohibited routing, dependency order, unknown node/crop rejection and registry horizons only. No api.app import/model load/HTTP/device/physical test.'},'preserved_R2':{'path':'CP01_R2_TEST_RESULTS.json','pytest_passed':617,'rerun':False,'A4_reference_rerun':False},'production_or_hardware_claim':False})

plan_sources=['docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md','docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md','docs/M3/M3_A_ACCEPTANCE_REPORT.md','docs/M3/M3_B_OWNER_CONDITIONAL_ACCEPTANCE.md','docs/M3/M3_C_NPK_AND_NUTRITION_CONTRACT.md','docs/M3/M3_D_WATER_SOURCE_AND_FLOW_CONTRACT.md','docs/M3/M3_E_INPUT_AND_SAFETY_CONTRACT.md','docs/M3/M3_F_F01_OWNER_BASELINE_ACCEPTANCE.md']
findings={
'R3-A':['F01 owner Gate A explicitly structural/offline; target C/C++/ESP32/Dart verification remains mandatory.','M3-B exception does not approve deployment; historical counts are not new evidence.','M3-D float polarity must be explicit; flow decision feedback not delivered-volume confirmation.','V4 roadmap does not authorize downstream implementation.'],
'R3-B':['Discovered 12 F03 modules and 12 F04 modules plus four broker scripts; initial ledger omitted several identity/schema/effect owners.','R2 command mapping retained without full-chain promotion.'],
'R3-C':['Typed raw register/counter/switch reference representations identified; generic raw ADC is not accepted by reviewed SourceEvidence.','Freshness source/receipt/history and current authority redaction traced; model and physical eligibility remain separate.'],
'R3-D':['Exact A4 artifact paths/blobs now enumerated beyond R2 selected files; file-level classifications are not per-entry closure.'],
'R3-E':['Actual branch routing, routes, graph gate and crop routers reconciled; historical open-field Rule 4 absence superseded.']}
unresolved={
'R3-A':['V4 full sections 3–9 and 11–12 are not completely read; bounded 6.1/7.1/9 and selected M4/M5 portions cannot stand for all mandatory sections.','V3 mandatory sections and M3-A/C/E remaining ranges; full CP02/CP02-R2/CP03 qualification chain beyond preserved G7/G8 must still be reconciled.'],
'R3-B':load('CP01_R3_F03_F04_CONSUMER_CHAIN.json')['precise_resume_boundary'],
'R3-C':load('CP01_R3_SCIENCE_AND_FRESHNESS_CENSUS.json')['remaining_exact'],
'R3-D':load('CP01_R3_A4_FINAL_CROSSWALK.json')['remaining_exact'],
'R3-E':[]}
ledger=[]
for key,sources,evidence in [('R3-A',plan_sources,'CP01_R3_PLAN_AND_HISTORICAL_RECONCILIATION.md'),('R3-B',[str(Path(p['path']).relative_to(ROOT.relative_to(REPO))) for p in chain],'CP01_R3_F03_F04_CONSUMER_CHAIN.json'),('R3-C',science_sources,'CP01_R3_SCIENCE_AND_FRESHNESS_CENSUS.json'),('R3-D',[],'CP01_R3_A4_FINAL_CROSSWALK.json'),('R3-E',journey_sources,'CP01_R3_JOURNEY_ROUTING_MATRIX.json')]:
 ledger.append({'obligation_id':key,'required_sources':sources if sources else [str(a4root)],'reviewed_sources':{'evidence':evidence,'qualification':'Use explicit ranges/partial review distinctions, not all listed pins as review claims.'},'source_pins':[pin(x) for x in sources], 'material_findings':findings[key],'applicable_tests':['CP01_R3_TEST_RESULTS.json' if key=='R3-E' else 'CP01_R2_TEST_RESULTS.json (preserved, not rerun)'],'verification_class':'STATIC_ROUTING_PLUS_BOUNDED_HOST_TESTS' if key=='R3-E' else 'PARTIAL_STATIC_SOURCE_REVIEW','documented_future_dependencies':['G03 durable image/capture owner','G04 automation/authorization integration','F05 final integration and M4-A/M4-C/M5 separate acceptance; no implementation required for census closure'],'unresolved_census_items':unresolved[key],'disposition':'CLOSED_WITH_DOCUMENTED_QUALIFICATION' if key=='R3-E' else 'OPEN_ESSENTIAL_CENSUS_GAP'})
save('CP01_R3_CLOSURE_LEDGER.json',{'subject_sha':BASE,'verdict':'PARTIAL_RECOVERABLE_CHECKPOINT','obligations':ledger,'reason':'R3-E routing census closed with explicit verification limits; four obligations retain unread required sources, not mere future implementation debt.','lane_accepted':False,'project_accepted':False,'cp02_authorized':False,'arena_remote_push_authorized':False})

(E/'CP01_R3_PLAN_AND_HISTORICAL_RECONCILIATION.md').write_text('''# R3 plan and historical reconciliation — partial

Source authority is immutable BASE; A4 is pinned separately. V4 blob is
`dd0b05dd8c8dafb9057603d67d5ed5d7bf791ae3` (entry verified).

## Material reconciliation
- V3 architectural registries/typed contracts and V4 staged milestones are obligations,
  not proof all planned firmware, auth, image storage or automation exists.
- Historical M3-A says open-field Rule 4 is not wired. Actual BASE workflow graph
  declares Rule 4 and `_result` invokes optional `_independent_rule4`; the historical
  report is not current behavior. J1/J2 are selected/recommend field preplant;
  J3 field monitoring; J4/J5 greenhouse selected/recommend preplant; J6 greenhouse monitoring.
- M3-B conditional software acceptance preserves its runtime exception; no deployment
  or commissioning authority follows. Do not infer its current closure from that old record.
- M3-C nutrition is separate from Rule 2 ranking; device registers/EC placeholders do
  not become laboratory plant-available nutrition. Production criterion collection is empty
  in the historical contract, not independently re-audited as current code here.
- M3-D water-source switch polarity is explicit; switch cannot fabricate percentage;
  post-dose decision feedback is not lifecycle or physical delivered-volume proof.
- M3-E desired state, simulated reported state and command status are distinct. Current
  dual-window implementation supersedes historical single-window shorthand; no wiring
  or electrical commissioning established by software policy.
- F01 owner Gate A accepts offline structural simulation reference, not target-language
  compatibility or transport security. G7/G8 preserved results are historical broker
  simulation/qualified native environment evidence, not this turn's device tests.
- M4-A actual firmware build/interop, M4-C human wiring/calibration/measured physical
  acceptance and M5 release gates are separate. G03/G04/final F05 work is a future
  dependency, not automatically an open census item once precisely identified.

## Review boundary (not complete mandatory reading)
This turn fully displayed M3-B conditional acceptance, M3-D water-source/flow,
F01 owner baseline acceptance and V3 architecture lines 46–72; V4 lines 240–257,
303–325,378–418. M3-A/C/E and other plan displays were partly truncated.
Do not turn their pins or extracted statements into full-file semantic signoff.
The closure ledger lists remaining exact source families. R3-A stays open because
mandatory source is unread, not because later implementation is absent.
''')

# Additive current indexes; R1/R2 evidence is not rewritten.
for name,field,value in [('CP01_SOURCE_INVENTORY.json','r3_addendum',{'ledger':'CP01_R3_CLOSURE_LEDGER.json','routing':'CP01_R3_JOURNEY_ROUTING_MATRIX.json','science':'CP01_R3_SCIENCE_AND_FRESHNESS_CENSUS.json','qualification':'new pins/ranges are in R3 evidence; original source records retained'}),('CP01_INTERFACE_CENSUS.json','r3_addendum',{'consumer_chain':'CP01_R3_F03_F04_CONSUMER_CHAIN.json','routing':'CP01_R3_JOURNEY_ROUTING_MATRIX.json','status':'PARTIAL; no complete command consumer chain claim'})]:
 x=load(name);x[field]=value;save(name,x)
for name,text in [('CP01_A4_RECONCILIATION.md','R3 exact artifact discovery and unfinished per-entry review: CP01_R3_A4_FINAL_CROSSWALK.json. R2 classifications are preserved, not promoted to complete reconciliation.'),('CP01_DEPENDENCIES_AND_GAPS.md','R3-E executable routing is CLOSED_WITH_DOCUMENTED_QUALIFICATION. Four unread source obligations remain enumerated in CP01_R3_CLOSURE_LEDGER.json. G03/G04/final F05 are future implementation debt, distinct from these essential census gaps.')]:
 p=E/name
 with p.open('a') as f:f.write('\n\n## R3 additive reconciliation\n'+text+'\n')
status=json.loads((D/'STATUS.json').read_text())
status.update(checkpoint='P4_CP01_R3_FINAL_CENSUS_CLOSURE',status='PARTIAL_RECOVERABLE_CHECKPOINT',cp02_authorized=False,next_action='P4_CP01_R3_FINISH_EXACT_UNREAD_SOURCE_BOUNDARIES',prior_published_entry=PUBLISHED,remaining=[f"{x['obligation_id']}: {item}" for x in ledger for item in x['unresolved_census_items']])
status['completed']+=['R3 entry: published 34d01675 tree/ancestry/scope and 34 manifest entries verified; no synchronization needed.','R3-E executable six-journey routing census closed with documented qualification; seven new bounded graph/router host checks passed.','R3-C typed reference representations, current-vs-history freshness and climate cadence/horizon narrowed with explicit ranges.','R3-B actual source discovery expanded to omitted authority/schema/principal/TLS/plugin consumers; no full-chain promotion.']
status['dependency_pins']['PUBLISHED_ENTRY']=PUBLISHED
status['r3_test_results']='evidence/CP01_R3_TEST_RESULTS.json'
(D/'STATUS.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n')
(D/'STATUS.md').write_text('''<div dir="rtl">

# حالة P4 — مراجعة CP01 R3 جزئية

اتراجعت مسارات الرحلات الستة الفعلية واتقفلت R3-E بتحفظات واضحة.
٧ اختبارات محدودة للـ graph والـ router نجحت؛ اختبارات R2 الـ ٦١٧ محفوظة وماتعادتش.
R3-A/B/C/D لسه فيهم أجزاء مصدر إلزامية ماتقريتش بالكامل، ومحددة في سجل الإغلاق.
ده مش عطل نشر، ومش طلب لتنفيذ G03/G04. مفيش قبول CP01 ولا تصريح CP02.
النشر حصريًا لمسؤول P4 Central المستقل؛ مفيش push من Arena.

</div>

STATUS=PARTIAL_RECOVERABLE_CHECKPOINT
NEXT_ACTION=P4_CP01_R3_FINISH_EXACT_UNREAD_SOURCE_BOUNDARIES
''')
(D/'RECOVERY.md').write_text('''# R3 recovery — exact source boundaries, no publication blocker

Stay on `arena/bfee799d-agrisence`. Only this P4 root is writable. No push,
branch creation/switch, PR, deployment, flashing or physical output.
Verified publication: `34d01675efeff6078541c9c1e0a26c6f147da906`, tree
`07036d54aee8bee262cccc2974187f752166368e`. Immutable BASE remains
`ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`. Verify status/refs/manifest before resuming;
local ancestry can differ from Central while entire source tree is identical.

Read `evidence/CP01_R3_CLOSURE_LEDGER.json` first. R3-E routing is closed with
qualifications; do not repeat broad journey discovery. Remaining exact ranges and
owner modules are in R3 science/consumer-chain/crosswalk records. Initial obligation
ledger contains provisional assumed paths; discovered source pins supersede those
assumptions. Never infer existence of `system_orchestrator.py` or
`iot/f02_measurement_context.py` from that initial list.

Seven bounded stdlib graph/router checks passed. R2 617 pytest and A4 108/69/9
are preserved, NOT rerun. No new API/model/real-broker/device test. Set isolated
AGRISENSE_DB_PATH before any api.app import. Reuse `/tmp/p4-cp01-r2-venv` if present;
its environment evidence is historical and not a fully locked production runtime.

Do not run either evidence builder blindly after manual edits: they generate bounded
checkpoint records and may overwrite current mutable summaries. Preserve R1/R2.
No census item can close merely because a blob was indexed or output was truncated.
Conversely, precisely documented G03/G04/F05 future work does not require implementation
for census closure. Only independent Central can accept CP01. CP02 remains prohibited.

Exports use git diff --binary --full-index from verified publication and BASE.
Both must apply via separate isolated indexes and reproduce the exact final tree.
Export receipt is external to the containing commit to avoid circular hashes.
''')
(D/'CENTRAL_REVIEW_PACKET.md').write_text('''# Independent P4 Central review — R3 partial checkpoint

Verdict: PARTIAL_RECOVERABLE_CHECKPOINT. Not a complete CP01 candidate.
Entry publication `34d01675efeff6078541c9c1e0a26c6f147da906` independently verified;
no synchronization required. R3-E routing closed with qualification. R3-A/B/C/D
retain essential unread source/per-entry boundaries; exact ledger and evidence
are under `evidence/CP01_R3_*`. Seven new bounded host checks, no R2/A4 rerun.
No native/device/physical qualification or G03/G04/F05 implementation claimed.
No push performed; publication belongs to independent P4 Central. CP02 prohibited.
Patch/tree reproduction and hashes are in the external R3 export receipt.
''')
with (D/'README.md').open('a') as f:f.write('\n## R3 current checkpoint\nPartial, not final closure. Start at `evidence/CP01_R3_CLOSURE_LEDGER.json`; R3-E closed with qualification, A–D exact source review remains. Historical R1/R2 artifacts unchanged. New test count: seven bounded host checks, separate from R2.\n')
with (D/'CHANGELOG.md').open('a') as f:f.write('\n## R3 partial census progress\nVerified latest Central publication; additive closure ledger, executable journey routing, typed/freshness findings, actual consumer-owner discovery and A4 artifact pins. Corrected historical open-field Rule 4 absence without rewriting history. Seven bounded graph/router checks passed. No claim of complete plans, command effects, science consumers or A4 per-entry review.\n')
print('Built additive partial R3 records; refresh scope/manifest after verification.')
