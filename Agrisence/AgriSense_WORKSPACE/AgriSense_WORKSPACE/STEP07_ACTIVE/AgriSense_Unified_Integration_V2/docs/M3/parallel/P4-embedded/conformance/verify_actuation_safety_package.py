#!/usr/bin/env python3
"""Deterministic MOCK-ONLY safety cases, not hardware or strict wire conformance."""
import sys
sys.dont_write_bytecode=True
import argparse,ast,copy,hashlib,importlib.util,json,subprocess,types
from dataclasses import replace
from pathlib import Path
P=Path(__file__).resolve().parents[1]
B='ad0ee98dfd76346f7e0e341b0558d8a023cf08d3'
ENTRY='1b1c90c179d31118efe582c822e23e4c4ca9f0f3'
MODEL=P/'conformance/actuation_reference/model.py'
def module(path,name):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
m=module(MODEL,'p4_actuation_model')
f=module(P/'conformance/actuation_reference/synthetic_fixtures.py','p4_synthetic_fixtures')
CAPTURE=[]
def need(v,reason):
    CAPTURE.append(reason)
    if not v:raise AssertionError(reason)
def fx(m,which='v3-command_pump'):return f.fixture(m,which)
def no_action(r):return not any(action!='LOCAL_PROTECTION_REQUIRED' for _,action,_ in r.hal.requests)
def handoff(r,c):need(r.admit(c)=='MOCK_HANDOFF_ONLY','eligible mock handoff');need(r.hal.requests[-1]==(c.resource,c.intent,c.command_id),'exact resource handoff')
CASES={}
def case(id,category):
    def wrap(fn):
        need(id not in CASES,'duplicate scenario id');CASES[id]=(category,fn);return fn
    return wrap
@case('default_refusal','admission')
def default_refusal(m):
    _,c=fx(m);r=m.Reference();need(r.admit(c)=='LIVE_DISABLED' and no_action(r),'default must refuse live')
@case('pump_run','pump')
def pump_run(m):
    r,c=fx(m);handoff(r,c);need(r.journal.entries[c.command_id]['stage']=='POSSIBLY_HANDED_OFF','handoff not physical evidence');need(r.live_outputs_enabled is False,'no live output')
@case('physical_flag_refused','admission')
def physical_flag_refused(m):
    r,c=fx(m);r.context.physical_approval=True;need(r.admit(c)=='LIVE_DISABLED' and no_action(r),'physical flag cannot enable')
# Every generated scenario has its own exact causal assertion and unique identifier.
for id,field,value,expected in [('missing_identity','command_id','','IDENTITY'),('missing_operation','operation_id','','IDENTITY'),('wrong_node','node','foreign','RECIPIENT_BINDING'),('wrong_boot','boot','foreign','RECIPIENT_BINDING'),('changed_session','session','foreign','RECIPIENT_BINDING'),('changed_binding','binding',4,'RECIPIENT_BINDING'),('wrong_credential','credential',2,'RECIPIENT_BINDING'),('wrong_mode','mode','physical','RECIPIENT_BINDING'),('wrong_environment','environment','field','RECIPIENT_BINDING'),('version_zero','operation_version',0,'OPERATION_VERSION'),('version_bool','operation_version',True,'OPERATION_VERSION'),('version_unsafe','operation_version',2**53,'OPERATION_VERSION'),('wrong_resource','resource','pump_a','RESOURCE'),('unsupported_intent','intent','servo_angle','INTENT'),('parameters','parameters',(('pulse_count',20),),'PARAMETERS'),('malformed_parameters','parameters',None,'PARAMETERS'),('bool_runtime','parameters',(('authorized_runtime_s',True),),'PARAMETERS'),('nonfinite_runtime','parameters',(('authorized_runtime_s',float('inf')),),'PARAMETERS'),('expired','expires',0.0,'EXPIRED'),('content_only','complete_wrapper',False,'WIRE_PRECONDITION'),('unverified_parse','parsed_f01_and_digest_verified',False,'WIRE_PRECONDITION'),('legacy_protocol','protocol','f01-msg/1.0','WIRE_PRECONDITION')]:
    def check(m,field=field,value=value,expected=expected):
        r,c=fx(m);need(r.admit(replace(c,**{field:value}))==expected and no_action(r),'admission:'+expected)
    case(id,'admission')(check)
for id,field,expected in [('authority_revoked','authority','AUTHORITY'),('wrong_device_context','recipient','AUTHORITY'),('open_shared','sc01','SHARED_DEPENDENCY'),('sc02_open','sc02','SHARED_DEPENDENCY'),('sc03_open','sc03','SHARED_DEPENDENCY'),('sc04_open','sc04','SHARED_DEPENDENCY'),('ttl_open','ttl','SHARED_DEPENDENCY'),('unresolved_configuration','configured','SAFETY_CONTEXT'),('local_inhibit','safe','SAFETY_CONTEXT'),('safety_missing','tank_valid','PUMP_INPUT'),('flow_missing','flow_valid','PUMP_INPUT'),('network_absent','network','SAFETY_CONTEXT')]:
    def check(m,field=field,expected=expected):
        r,c=fx(m);setattr(r.context,field,False);need(r.admit(c)==expected and no_action(r),'context:'+expected)
    case(id,'admission')(check)
@case('unknown_clock','admission')
def unknown_clock(m):
    r,c=fx(m);r.clock.valid=False;need(r.admit(c)=='CLOCK' and no_action(r),'clock required')
@case('handoff_expiry_recheck','admission')
def handoff_expiry_recheck(m):
    r,c=fx(m);r.advance_after_reserve=101;need(r.admit(c)=='EXPIRED' and no_action(r) and r.state[m.PUMP]=='UNCERTAIN','recheck before handoff')
@case('non_v1_version','admission')
def non_v1_version(m):
    r,c=fx(m);handoff(r,replace(c,operation_version=7))
@case('duplicate','deduplication')
def duplicate(m):
    r,c=fx(m);handoff(r,c);before=list(r.hal.requests);need(r.admit(c)=='DUPLICATE_NO_OUTPUT' and before==r.hal.requests,'duplicate no repeat')
@case('conflict','deduplication')
def conflict(m):
    r,c=fx(m);handoff(r,c);before=list(r.hal.requests);need(r.admit(replace(c,digest='1'*64))=='CONFLICT' and before==r.hal.requests,'conflicting identity refused')
@case('same_digest_changed_fields','deduplication')
def same_digest_changed_fields(m):
    r,c=fx(m);handoff(r,c);need(r.admit(replace(c,parameters=(('authorized_runtime_s',21),)))=='CONFLICT','field conflict with same claimed digest')
@case('older_version','deduplication')
def older_version(m):
    r,c=fx(m);handoff(r,replace(c,operation_version=4));need(r.admit(replace(c,command_id='older',operation_version=3))=='STALE_VERSION','version downgrade refused')
@case('cross_resource_attempt','deduplication')
def cross_resource_attempt(m):
    r,c=fx(m);handoff(r,c);w=replace(c,command_id='foreign-resource',resource=m.A,intent='set_state',parameters=(('desired_state','open'),));need(r.admit(w)=='OPERATION_RESOURCE','operation resource cannot change')
@case('correlated_stop','pump')
def correlated_stop(m):
    r,c=fx(m);handoff(r,c);_,s=fx(m,'v3-command_pump_stop');handoff(r,s);need(s.operation_id==c.operation_id and s.operation_version==2 and len(r.hal.requests)==2,'legitimate stop separate command')
@case('wrong_stop','pump')
def wrong_stop(m):
    r,s=fx(m,'v3-command_pump_stop');need(r.admit(s)=='STOP_CORRELATION' and no_action(r),'stop correlation required')
@case('stop_foreign_operation','pump')
def stop_foreign_operation(m):
    r,c=fx(m);handoff(r,c);_,s=fx(m,'v3-command_pump_stop');need(r.admit(replace(s,operation_id='foreign'))=='UNRESOLVED','foreign stop refused; protection separate')
@case('recovery_before_reserve','recovery')
def recovery_before_reserve(m):
    r,c=fx(m);r.crash_at='before_reserve';need(r.admit(c)=='CRASH_BEFORE_RESERVE' and no_action(r) and not r.journal.entries,'crash before reserve');s=m.Reference(r.context,journal=r.journal);need(s.boot()=='STARTUP_INHIBITED' and no_action(s),'no automatic before-reserve replay')
@case('recovery_after_reserve','recovery')
def recovery_after_reserve(m):
    r,c=fx(m);r.crash_at='after_reserve';need(r.admit(c)=='CRASH_AFTER_RESERVE' and no_action(r),'reserved before handoff');s=m.Reference(r.context,journal=r.journal);s.boot();need(s.state[m.PUMP]=='UNCERTAIN' and no_action(s),'reserved restart uncertain no replay')
@case('crash_after_handoff','recovery')
def crash_after_handoff(m):
    r,c=fx(m);r.crash_at='after_handoff';need(r.admit(c)=='CRASH_AFTER_HANDOFF' and len(r.hal.requests)==1,'crash after abstract handoff');s=m.Reference(r.context,journal=r.journal);s.boot();need(s.state[m.PUMP]=='UNCERTAIN' and no_action(s),'posthandoff restart uncertain')
@case('unresolved_restart','recovery')
def unresolved_restart(m):
    r,c=fx(m);handoff(r,c);s=m.Reference(r.context,journal=r.journal);s.boot();need(no_action(s),'restart cannot auto resume');need(s.admit(replace(c,command_id='new-run'))=='LOCAL_PROTECTION_LATCHED' and no_action(s),'unresolved cannot resume')
@case('corrupt_journal','recovery')
def corrupt_journal(m):
    r,c=fx(m);r.journal.corrupt=True;r.boot();need(r.admit(c)=='LOCAL_PROTECTION_LATCHED' and no_action(r) and r.journal.corrupt,'corrupt journal not repaired')
@case('storage_before','recovery')
def storage_before(m):
    r,c=fx(m);r.journal.fail_writes=True;need(r.admit(c)=='STORAGE_BEFORE_HANDOFF' and no_action(r),'storage failure inhibits new output')
@case('storage_after','recovery')
def storage_after(m):
    r,c=fx(m);r.journal.fail_on_write={2};need(r.admit(c)=='STORAGE_AFTER_HANDOFF' and m.PUMP in r.cutoff_required,'posthandoff failure requires protection');need(r.classify_delivery(True)=='UNKNOWN_RECONCILIATION_REQUIRED','indeterminate not clean refusal')
@case('cutoff_storage_down','pump')
def cutoff_storage_down(m):
    r,c=fx(m);handoff(r,c);r.context.network=False;r.clock.valid=False;r.journal.fail_writes=True;r.protect(m.PUMP,'emergency');need(m.PUMP in r.cutoff_required and r.hal.requests[-1][1]=='LOCAL_PROTECTION_REQUIRED','cutoff independent of storage network clock')
for id,field in [('network_loss','network'),('flow_invalid','flow_valid'),('tank_ambiguity','tank_valid'),('active_local_inhibit','safe'),('authority_loss_active','authority')]:
    def check(m,field=field):
        r,c=fx(m);handoff(r,c);setattr(r.context,field,False);r.monitor();need(m.PUMP in r.cutoff_required and r.state[m.PUMP]=='FAULT','active safety loss protection')
    case(id,'pump')(check)
@case('clock_loss_active','pump')
def clock_loss_active(m):
    r,c=fx(m);handoff(r,c);r.clock.valid=False;r.monitor();need(m.PUMP in r.cutoff_required,'clock loss protection')
@case('clock_rollback','pump')
def clock_rollback(m):
    r,c=fx(m);handoff(r,c);r.clock.advance(-1);r.monitor();need(not r.clock.valid and m.PUMP in r.cutoff_required,'rollback protection')
@case('runtime_deadline','pump')
def runtime_deadline(m):
    r,c=fx(m);r.clock.advance(30);handoff(r,c);r.clock.advance(19);r.monitor();need(not r.cutoff_required,'runtime measured from handoff');r.clock.advance(1);r.monitor();need(m.PUMP in r.cutoff_required,'authorized runtime cutoff required')
@case('application_deadline','pump')
def application_deadline(m):
    r,c=fx(m);handoff(r,replace(c,expires=2));r.clock.advance(2);r.monitor();need(m.PUMP in r.cutoff_required,'application deadline protection')
@case('no_volume','reporting')
def no_volume(m):
    r,c=fx(m);handoff(r,c);e=r.delivery_evidence(pulses=9000,quality='good');need(e['volume_litres'] is None and e['water_delivery']=='UNQUALIFIED' and e['physical_confirmation']is False,'no pulse to physical delivery')
@case('result_claim','reporting')
def result_claim(m):
    r,c=fx(m);handoff(r,c);need(r.result(c.command_id,c.digest,c.resource,'completed','running')=='STATE_CLAIM_ONLY','result is claim only');need(not any('PHYSICAL' in e[0]for e in r.events),'received is not physical success')
@case('ack_not_completion','reporting')
def ack_not_completion(m):
    r,c=fx(m);handoff(r,c);need(r.events==[('DEVICE_ACK_CLAIM',c.command_id)] and r.state[m.PUMP]=='MOCK_ACTIVE','ACK not completion')
@case('puback_not_ack','reporting')
def puback_not_ack(m):
    r,c=fx(m);need(r.classify_delivery(True)=='UNKNOWN_RECONCILIATION_REQUIRED' and r.events==[],'PUBACK/transport not device ACK')
@case('unknown_result','reporting')
def unknown_result(m):
    r,c=fx(m);handoff(r,c);r.result(c.command_id,c.digest,c.resource,'unknown');need(r.state[m.PUMP]=='UNCERTAIN','unknown remains unknown')
@case('late_result','reporting')
def late_result(m):
    r,c=fx(m);handoff(r,c);r.protect(m.PUMP,'fault');before=list(r.events);need(r.result(c.command_id,c.digest,c.resource,'completed','running')=='LATE_UNRESOLVED' and r.events==before,'late cannot clear fault')
@case('conflicting_result','reporting')
def conflicting_result(m):
    r,c=fx(m);handoff(r,c);r.result(c.command_id,c.digest,c.resource,'completed','running');need(r.result(c.command_id,c.digest,c.resource,'failed')=='CONFLICTING_RESULT','result conflict preserved')
@case('duplicate_result','reporting')
def duplicate_result(m):
    r,c=fx(m);handoff(r,c);r.result(c.command_id,c.digest,c.resource,'completed','running');need(r.result(c.command_id,c.digest,c.resource,'completed','running')=='DUPLICATE_RESULT','result duplicate no new evidence')
@case('wrong_result_identity','reporting')
def wrong_result_identity(m):
    r,c=fx(m);handoff(r,c);need(r.result(c.command_id,'0'*64,m.PUMP,'completed','running')=='RESULT_CORRELATION','receipt digest correlation')
@case('result_storage_failure','recovery')
def result_storage_failure(m):
    r,c=fx(m);handoff(r,c);r.journal.fail_writes=True;need(r.result(c.command_id,c.digest,m.PUMP,'completed','running')=='RESULT_STORAGE_UNCERTAIN' and m.PUMP in r.cutoff_required,'outcome write failure protection')
@case('windows_independent','window')
def windows_independent(m):
    r,a=fx(m,'v3-command_window_a');_,b=fx(m,'v3-command_window_b');handoff(r,a);handoff(r,b);need(r.hal.requests==[(m.A,'set_state',a.command_id),(m.B,'set_state',b.command_id)],'independent A B outputs')
@case('wrong_window','window')
def wrong_window(m):
    r,a=fx(m,'v3-command_window_a');need(r.admit(replace(a,resource='vent_v1:["demo-farm","demo-plot","legacy"]'))=='RESOURCE' and no_action(r),'no fallback window')
@case('window_duplicate','window')
def window_duplicate(m):
    r,a=fx(m,'v3-command_window_a');handoff(r,a);need(r.admit(a)=='DUPLICATE_NO_OUTPUT' and len(r.hal.requests)==1,'window duplicate no motion')
@case('window_conflict','window')
def window_conflict(m):
    r,a=fx(m,'v3-command_window_a');handoff(r,a);need(r.admit(replace(a,parameters=(('desired_state','closed'),)))=='CONFLICT','window conflicting command')
@case('window_expired','window')
def window_expired(m):
    r,a=fx(m,'v3-command_window_a');need(r.admit(replace(a,expires=0))=='EXPIRED' and no_action(r),'window expiry')
for id,field in [('window_no_feedback','feedback_valid'),('window_mechanism','mechanism_reviewed')]:
    def check(m,field=field):
        r,a=fx(m,'v3-command_window_a');setattr(r.context,field,False);need(r.admit(a)=='WINDOW_FEEDBACK' and no_action(r),'window feedback and mechanical gate')
    case(id,'window')(check)
@case('window_partial','window')
def window_partial(m):
    r,a=fx(m,'v3-command_window_a');_,b=fx(m,'v3-command_window_b');handoff(r,a);handoff(r,b);r.protect(m.A,'one window fault');need(r.state[m.A]=='FAULT' and r.state[m.B]=='MOCK_ACTIVE' and m.B not in r.cutoff_required,'one window fault not copied')
@case('window_clock','window')
def window_clock(m):
    r,a=fx(m,'v3-command_window_a');handoff(r,a);r.clock.valid=False;r.monitor();need(m.A in r.cutoff_required and r.position[m.A]=='unknown','window clock unknown')
@case('window_restart','window')
def window_restart(m):
    r,a=fx(m,'v3-command_window_a');handoff(r,a);s=m.Reference(r.context,journal=r.journal);s.boot();need(s.state[m.A]=='UNCERTAIN' and s.position[m.A]=='unknown' and no_action(s),'window restart no blind motion');need(s.admit(replace(a,command_id='new-window'))=='LOCAL_PROTECTION_LATCHED','window unresolved inhibited')
@case('window_result','window')
def window_result(m):
    r,a=fx(m,'v3-command_window_a');handoff(r,a);need(r.result(a.command_id,a.digest,m.A,'completed','open')=='STATE_CLAIM_ONLY' and r.position[m.A]=='unknown','window claim not observed position')
@case('window_late','window')
def window_late(m):
    r,a=fx(m,'v3-command_window_a');handoff(r,a);r.protect(m.A,'fault');need(r.result(a.command_id,a.digest,m.A,'completed','closed')=='LATE_UNRESOLVED','window late unresolved')
@case('window_unknown','window')
def window_unknown(m):
    r,a=fx(m,'v3-command_window_a');handoff(r,a);r.result(a.command_id,a.digest,m.A,'unknown');need(r.state[m.A]=='UNCERTAIN' and r.position[m.A]=='unknown','window unknown preserved')
@case('no_pwm_position','window')
def no_pwm_position(m):
    r,a=fx(m,'v3-command_window_a');handoff(r,a);need(r.observed_position(m.A,pwm=90)=='unknown','PWM not confirmed position')

@case('active_corrupt_journal','recovery')
def active_corrupt_journal(m):
    r,c=fx(m);handoff(r,c);r.journal.corrupt=True;r.monitor();need(m.PUMP in r.cutoff_required,'corrupt active journal requires protection')
@case('late_run_after_stop','reporting')
def late_run_after_stop(m):
    r,c=fx(m);handoff(r,c);_,stop=fx(m,'v3-command_pump_stop');handoff(r,stop);need(r.result(c.command_id,c.digest,m.PUMP,'completed','running')=='LATE_UNRESOLVED' and r.current[m.PUMP]==stop,'old run cannot replace current stop')
@case('wrong_result_resource','reporting')
def wrong_result_resource(m):
    r,a=fx(m,'v3-command_window_a');handoff(r,a);need(r.result(a.command_id,a.digest,m.B,'completed','open')=='RESULT_CORRELATION' and r.state[m.B]=='INHIBITED','no cross-window result')
@case('operation_evidence_separate','reporting')
def operation_evidence_separate(m):
    r,c=fx(m);handoff(r,c);r.result(c.command_id,c.digest,m.PUMP,'completed','running');e=r.delivery_evidence(pulses=100,quality='good');need(e['kind']=='operation_evidence' and e['volume_litres'] is None and not e['physical_confirmation'],'state claim cannot fill water evidence')
# Injected fault RESPONSE requirements only; detection/timing/hardware not implemented.
for _id in ['watchdog','backpressure','sensor_conflict','switch_stale','brownout','mechanical_unapproved','emergency_inhibit']:
    def injected(m,cause=_id):
        r,c=fx(m);handoff(r,c);r.protect(m.PUMP,cause);need(m.PUMP in r.cutoff_required and r.state[m.PUMP]=='FAULT','injected fault protection requirement')
    case('injected_'+_id,'local_fault')(injected)
@case('inactive_emergency_inhibit','local_fault')
def inactive_emergency_inhibit(m):
    r,c=fx(m);r.protect(m.A,'inhibit');need(r.state[m.A]=='INHIBITED' and r.position[m.A]=='unknown' and all(a[1]!='set_state'for a in r.hal.requests),'inactive inhibit no movement')

def package_check():
    # One integrity case, not one case per file read. Prior campaigns NOT rerun.
    for table in ['safety/PUMP_TRANSITION_TABLE.json','safety/WINDOW_TRANSITION_TABLE.json']:
        t=json.loads((P/table).read_text());need(len({r['transition_id']for r in t['transitions']})==len(t['transitions']),'unique transition IDs')
        for row in t['transitions']:need(set(row['verification_scenarios'])<=set(CASES),'transition scenario resolves')
    journeys=json.loads((P/'safety/JOURNEY_ACTUATION_ELIGIBILITY_MATRIX.json').read_text())['rows'];old=json.loads((P/'evidence/CP01_R3_JOURNEY_ROUTING_MATRIX.json').read_text())['rows']
    need([(r['journey'],r['environment'],r['scenario'],r['accepted_plan'])for r in journeys]==[(r['journey'],r['environment'],r['scenario'],r['plan'])for r in old],'journey source match')
    need(all(r['physical_authorized']is False and not r['actual_BASE_physical_actuators'] for r in journeys),'no journey physical authority')
    template=json.loads((P/'safety/UNRESOLVED_SAFETY_CONFIGURATION_TEMPLATE.json').read_text());need(template['approved']is False and template['physical_output_enabled']is False and all(v is None for k,v in template.items()if k not in ('classification','approved','physical_output_enabled')),'physical config unresolved')
    for fpath in [MODEL,P/'conformance/actuation_reference/synthetic_fixtures.py']:
        tree=ast.parse(fpath.read_text())
        for n in ast.walk(tree):
            if isinstance(n,(ast.Import,ast.ImportFrom)):
                names=[n.module]if isinstance(n,ast.ImportFrom)else[a.name for a in n.names]
                need(set(names)<=({'dataclasses','copy','math'}if fpath==MODEL else {'dataclasses','json','pathlib'}),'inert imports only')
        if fpath==MODEL:need(not any(isinstance(n,ast.Call)and isinstance(n.func,ast.Name)and n.func.id in ('open','exec','eval','__import__')for n in ast.walk(tree)),'no output escape')
    root=Path(subprocess.check_output(['git','-C',str(P),'rev-parse','--show-toplevel'],text=True).strip());relative=str(P.relative_to(root));allowed={'README.md','STATUS.md','STATUS.json','RECOVERY.md','CHANGELOG.md','CENTRAL_REVIEW_PACKET.md','HANDOFF_MANIFEST.json'}
    for name in subprocess.check_output(['git','-C',str(root),'ls-tree','-r','--name-only',ENTRY,'--',relative],text=True).splitlines():
        if str(Path(name).relative_to(relative))not in allowed:need((root/name).read_bytes()==subprocess.check_output(['git','-C',str(root),'show',ENTRY+':'+name]),'accepted byte preservation')
    need((P/'vectors/invalid/invalid-utf8.wire').read_bytes()==b'\xff','original invalid byte')
    r2_entry='094db52d61865b409515526ec6ca5cb47615728a'
    for name in subprocess.check_output(['git','-C',str(root),'ls-tree','-r','--name-only',r2_entry,'--',relative+'/evidence'],text=True).splitlines():
        need((root/name).read_bytes()==subprocess.check_output(['git','-C',str(root),'show',r2_entry+':'+name]),'R1 and historical evidence byte preservation')
    original=json.loads((P/'evidence/CP04_SAFETY_VERIFICATION_RESULTS.json').read_text())
    current_ids=set(CASES)|{'package_integrity_and_contract_consistency'}|{'mutation:'+x[0]for x in MUTANTS}
    need(len(original['checks'])==113 and {c['check_id']for c in original['checks']}<=current_ids,'all 113 R1 check identities retained')
    r2_original=json.loads((P/'evidence/CP04_R2_VERIFICATION_RESULTS.json').read_text())
    need(len(r2_original['checks'])==165 and {c['check_id']for c in r2_original['checks']}<=current_ids,'all 165 R2 check identities retained')

    trace=json.loads((P/'safety/ACTUATION_SOURCE_TRACEABILITY.json').read_text())
    need(len({r['requirement_id']for r in trace['requirements']})==len(trace['requirements']),'unique requirement IDs')
    all_checks=set(CASES)|{'package_integrity_and_contract_consistency'}|{'mutation:'+x[0]for x in MUTANTS}
    for requirement in trace['requirements']:
        need(set(requirement['test_scenario'])<=all_checks,'requirement scenario reference')
        need(requirement['source_blob']==trace['local_design_source']['blob'],'design blob trace')
    for source in trace['exact_BASE_sources']+trace['accepted_evidence_pins']+[trace['local_design_source']]:
        if source['subject']=='LOCAL_CP04_CANDIDATE_CONTENT':
            raw=(root/source['path']).read_bytes();blob=subprocess.check_output(['git','-C',str(root),'hash-object',source['path']],text=True).strip()
        else:
            raw=subprocess.check_output(['git','-C',str(root),'show',source['subject']+':'+source['path']]);blob=subprocess.check_output(['git','-C',str(root),'rev-parse',source['subject']+':'+source['path']],text=True).strip()
        need(blob==source['blob'] and hashlib.sha256(raw).hexdigest()==source['sha256'],'trace exact source pin')
    source=next(x for x in trace['exact_BASE_sources']if x['path'].endswith('/iot/f03_wire.py'))
    tree=ast.parse(subprocess.check_output(['git','-C',str(root),'show',B+':'+source['path']]).decode())
    intentmap=ast.literal_eval(next(n.value for n in tree.body if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='INTENT_TO_WIRE'for t in n.targets)))
    adm=json.loads((P/'safety/COMMAND_ADMISSION_MATRIX.json').read_text())
    need({r['backend']:(r['wire_resource'],r['wire_intent'])for r in adm['intents']}==intentmap,'exact command intent vocabulary')
    need([r['order']for r in adm['ordered_requirements']]==list(range(1,13)),'admission order unique and complete')


MUTANTS=[
('open_shared_bypass','open_shared',"if not all((x.sc01,x.sc02,x.sc03,x.sc04,x.ttl)):","if False:",'context:SHARED_DEPENDENCY'),
('ttl_ignored','ttl_open','all((x.sc01,x.sc02,x.sc03,x.sc04,x.ttl))','all((x.sc01,x.sc02,x.sc03,x.sc04))','context:SHARED_DEPENDENCY'),
('expiry_ignored','expired','c.expires<=self.clock.now','False','admission:EXPIRED'),
('restart_replay','unresolved_restart','self.current={}\n        self.position=',"self.current={}\n        for row in self.journal.entries.values():self.hal.record(row['command'].resource,'run',row['command'].command_id)\n        self.position=",'restart cannot auto resume'),
('conflict_accepted','conflict',"return 'CONFLICT'","return 'DUPLICATE_NO_OUTPUT'",'conflicting identity refused'),
('cross_window','windows_independent','self.hal.record(c.resource,c.intent,c.command_id)','self.hal.record(PUMP if c.resource==PUMP else A,c.intent,c.command_id)','exact resource handoff'),
('received_physical','result_claim',"self.events.append(('DEVICE_ACK_CLAIM',c.command_id))","self.events.append(('PHYSICAL_CONFIRMATION',c.command_id))",'received is not physical success'),
('pulse_volume','no_volume',"'volume_litres':None","'volume_litres':pulses / 1000",'no pulse to physical delivery'),
('pwm_position','no_pwm_position',"return self.position[resource] # PWM never changes observed position","return 'closed' if pwm is not None else self.position[resource]",'PWM not confirmed position'),
('unknown_refusal','puback_not_ack',"return 'UNKNOWN_RECONCILIATION_REQUIRED' if possibly_sent else 'DEFINITELY_NOT_HANDED_OFF'","return 'DEFINITELY_NOT_HANDED_OFF'",'PUBACK/transport not device ACK'),
('storage_blocks_cutoff','cutoff_storage_down','self.cutoff_required.add(resource)',"if self.journal.fail_writes:return\n        self.cutoff_required.add(resource)",'cutoff independent of storage network clock')]

# R2 targeted causal cases; retain all R1 identities.
module(P/'conformance/actuation_reference/r2_regressions.py','p4_r2_regressions').register(sys.modules[__name__])
MUTANTS += [
('r2_lost_deadline','r2_saf01_pending',"for resource,envelope in list(self.obligations.items()):","for resource,envelope in list(self.obligations.items()):\n            if self.current.get(resource) is not None and self.current[resource].intent=='stop':continue",'R2 original run deadline retained'),
('r2_negative_no_protection','r2_saf02_run_failed',"if outcome in ('failed','unknown'):self.protect(resource,'negative_or_unknown_result')","if False:self.protect(resource,'negative_or_unknown_result')",'R2 negative result requires protection'),
('r2_restart_no_protection','r2_saf03_after_handoff',"self.protect(resource,'startup_unresolved')","pass # deliberately omit startup protection",'R2 startup reconstructs protection'),
('r2_reported_stop_refused','r2_saf04_correct',"self.state[PUMP] in ('MOCK_ACTIVE','REPORTED')","self.state[PUMP]=='MOCK_ACTIVE'",'R2 reported running permits correlated stop')]

module(P/'conformance/actuation_reference/r3_regressions.py','p4_r3_regressions').register(sys.modules[__name__])
MUTANTS += [
('r3_latch_veto_removed','R3-01',"if c.intent in ('run','set_state') and c.resource in self.cutoff_required:return 'LOCAL_PROTECTION_LATCHED'","if False:return 'LOCAL_PROTECTION_LATCHED'",'R3 protected resource veto'),
('r3_boundary_veto_removed','R3-06',"reason=self.eligible(c)\n        if reason:\n            self.state[c.resource]='UNCERTAIN'", "reason=self.eligible(c)\n        if reason=='LOCAL_PROTECTION_LATCHED':reason=None\n        if reason:\n            self.state[c.resource]='UNCERTAIN'",'R3 boundary protection veto')]

def run():
    results=[]
    for id,(category,fn)in CASES.items():
        CAPTURE.clear()
        try:fn(m);outcome='passed';error=None
        except Exception as e:outcome='failed';error=type(e).__name__+': '+str(e)
        results.append({'check_id':id,'category':category,'outcome':outcome,'causal_assertions':list(dict.fromkeys(CAPTURE)),'error':error,'verification_layer':'SYNTHETIC_PREVALIDATED_CLAIM_MOCK_ONLY'})
    CAPTURE.clear()
    try:package_check();outcome='passed';error=None
    except Exception as e:outcome='failed';error=str(e)
    results.append({'check_id':'package_integrity_and_contract_consistency','category':'package_integrity','outcome':outcome,'error':error,'causal_assertions':list(dict.fromkeys(CAPTURE))})
    source=MODEL.read_text()
    for id,scenario,old,new,reason in MUTANTS:
        try:
            count=source.count(old);need(count>=1,'mutation pattern missing')
            # Deliberate global replacement for exact matching repeated predicates; recorded count.
            mutated=source.replace(old,new);name='p4_mutant_'+id;mut=types.ModuleType(name);sys.modules[name]=mut
            exec(compile(mutated,'<in-memory-mock-mutation>','exec'),mut.__dict__)
            try:CASES[scenario][1](mut)
            except AssertionError as e:need(str(e)==reason,'mutant failed wrong assertion: '+str(e))
            else:raise AssertionError('mutant survived')
            outcome='passed';error=None
        except Exception as e:outcome='failed';error=type(e).__name__+': '+str(e)
        finally:sys.modules.pop('p4_mutant_'+id,None)
        results.append({'check_id':'mutation:'+id,'category':'negative_control','scenario':scenario,'expected_causal_assertion':reason,'outcome':outcome,'error':error,'source_replacements':source.count(old)})
    need(len({r['check_id']for r in results})==len(results),'unique check identifiers required')
    return {'checkpoint':'P4_CP04_R3_PROTECTION_LATCH_CORRECTION','runtime':{'executable':sys.executable,'python':sys.version,'dependencies':'standard library only'},'executed':len(results),'unique_check_identifiers':len({r['check_id']for r in results}),'passed':sum(r['outcome']=='passed'for r in results),'failed':sum(r['outcome']=='failed'for r in results),'skipped':0,'blocked':0,'negative_controls_executed':len(MUTANTS),'negative_controls_passed':sum(r['category']=='negative_control'and r['outcome']=='passed'for r in results),'strict_BASE_parser_executed':False,'physical_output':False,'target_build':'NOT_EXECUTED','checks':results,'preserved_categories':{'CP01_host':628,'CP02_Arena':91,'CP02_Central_schema':28,'CP03_Arena':314,'CP03_unique_IDs':312,'CP03_Central_subset':22}}
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--results',type=Path);a=parser.parse_args();r=run();s=json.dumps(r,indent=2)+'\n'
    if a.results:a.results.write_text(s)
    print(s,end='');sys.exit(1 if r['failed']else 0)
