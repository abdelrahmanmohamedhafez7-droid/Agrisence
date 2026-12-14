"""New CP06 cases only. No prior campaign entry point invoked."""
from dataclasses import replace
import copy,hashlib,json
CHECKS={};ASSERTIONS=[];OBSERVATIONS={}
def need(value,reason):
    ASSERTIONS.append(reason)
    if not value:raise AssertionError(reason)
def case(id,layer):
    def wrap(fn):CHECKS[id]=(layer,fn);return fn
    return wrap
def main(x,id='v3-command_pump',**flags):
    b=x.Bridge();ctx=x.main_context(b.a,**flags);b.initialize_main(ctx,b.a.Clock(now=x.NOW));r,c=b.main(*x.vector(id),ctx,1);return b,r,c
def camera(x,upload=None):
    b=x.Bridge();r,c=x.capture_fixture(b);need(r.admit(c)=='RESERVED','camera setup reservation');need(r.capture(c.capture_id)=='CAPTURED_CLAIM','camera setup synthetic bytes')
    if upload is not None:r.upload_adapter.outcome=upload;r.upload(c.capture_id)
    return b,r,c
def receipt(b,r,c):
    d=r.journal.entries[c.capture_id]['descriptor'];return b.c.Receipt(c.capture_id,'integration-receipt',d['bytes_sha256'],d['byte_length'],trusted_g03_fixture=True)
def healthy(b):
    i=b.c.Indicators(clock=b.c.Clock(now=b.c.Clock().now));i.health(True,0,True);return i
@case('BRIDGE-JCS-PROBE','L2_STRICT_WIRE_AND_CANONICALIZATION')
def jcs(x):
    import rfc8785
    q=json.loads((x.P/'vectors/canonicalization/unicode-key-order-probe.json').read_text());raw=rfc8785.dumps(q['input']);need(raw.decode()==q['expected_canonical_utf8'] and hashlib.sha256(raw).hexdigest()==q['expected_sha256'],'actual RFC8785 UTF16 key ordering')
for id in ['invalid-utf8','duplicate-key','nonfinite','wrong-explicit-version','wrong-digest','content-only','extra-wrapper','legacy-pulse-count']:
    def test(x,id=id):
        b=x.Bridge();raw,protocol=x.vector(id)
        try:b.main(raw,protocol,x.main_context(b.a),1)
        except b.f.ContractRejected:pass
        else:raise AssertionError('invalid raw must not reach mapping')
        need(not b.validations,'rejected raw never reaches mock mapping')
    case('BRIDGE-REJECT-'+id,'L2_STRICT_WIRE_AND_CANONICALIZATION')(test)
@case('BRIDGE-MAIN-FIELDS','L3_PINNED_BASE_COMPONENT_BEHAVIOR')
def fields(x):
    b,r,c=main(x);msg=b.validate(*x.vector('v3-command_pump'));need((c.command_id,c.operation_version,c.resource,c.digest,c.expires)==(msg.body.command_id,msg.body.operation_version,msg.body.resource.resource_key,msg.content_sha256,1767348060),'exact validated fields,absolute expiry not replaced');need(r.admit(c)=='MOCK_HANDOFF_ONLY','strict validated command with explicit synthetic context')
@case('BRIDGE-CAMERA-MISSING-SEMANTICS','L4_SYNTHETIC_HOST_COMPOSITION')
def cam_missing(x):
    b=x.Bridge()
    try:b.camera(*x.vector('v3-capture_request'))
    except x.MappingUnavailable as e:need('credential/resource' in str(e),'missing semantics explicit')
    else:raise AssertionError('missing sidecar not defaulted')
    ctx=x.camera_context(b.c);b.initialize_camera(ctx,b.c.Clock(now=x.NOW))
    r,c=b.camera(*x.vector('v3-capture_request'),ctx,'camera-credential-1',b.c.CAMERA)
    need(r.admit(c)=='IDENTITY_BINDING','original camera boot/session not silently aliased')
@case('BRIDGE-CAMERA-DERIVED','L4_SYNTHETIC_HOST_COMPOSITION')
def cam_derived(x):
    b,r,c=camera(x);need(c.identity==b.c.IDENTITY and c.expires==1767348060,'explicit derived structural camera identity matches reference,absoluteexpiry intact')
@case('D1-MAIN-CAMERA-ISOLATION','L4_SYNTHETIC_HOST_COMPOSITION')
def main_to_camera(x):
    b=x.Bridge();ctx=x.camera_context(b.c);b.initialize_camera(ctx,b.c.Clock(now=x.NOW));raw=x.derived('v3-capture_request',{'node_id':'sim-main-1','boot_id':'camera-boot-1'},session='camera-session-1');r,c=b.camera(raw,'f01-msg/3.0',ctx,'camera-credential-1',b.c.CAMERA)
    need(r.admit(c)=='IDENTITY_BINDING' and not r.capture_adapter.requests,'main identity cannot capture')
@case('D1-CAMERA-MAIN-ISOLATION','L4_SYNTHETIC_HOST_COMPOSITION')
def camera_to_main(x):
    b=x.Bridge();ctx=x.main_context(b.a);b.initialize_main(ctx,b.a.Clock(now=x.NOW));raw=x.derived('v3-command_pump',{'node_id':'sim-camera-1'});r,c=b.main(raw,'f01-msg/3.0',ctx,1)
    need(r.admit(c)=='RECIPIENT_BINDING' and not r.hal.requests,'camera identity cannot actuate')
@case('D1-WINDOWS-INDEPENDENT','L4_SYNTHETIC_HOST_COMPOSITION')
def windows(x):
    b,r,a=main(x,'v3-command_window_a');_,bb=b.main(*x.vector('v3-command_window_b'),r.context,1)
    need((a.resource,bb.resource)==(b.a.A,b.a.B),'window A/B wire ownership distinct')
    need(r.admit(a)=='MOCK_HANDOFF_ONLY' and r.admit(bb)=='MOCK_HANDOFF_ONLY','scoped windows setup')
    need({q[0]for q in r.hal.requests}=={b.a.A,b.a.B},'window A/B wire ownership distinct')
    r.protect(b.a.A,'composition fault');need(b.a.B not in r.cutoff_required and r.state[b.a.B]=='MOCK_ACTIVE','window protection resource-local')
@case('D1-RESOURCE-INTENT','L2_STRICT_WIRE_AND_CANONICALIZATION')
def resource_intent(x):
    b=x.Bridge();raw=x.derived('v3-command_pump',body_changes={'resource_type':'window','resource_key':'vent_v1:["demo-farm","demo-plot","a"]'})
    try:b.main(raw,'f01-msg/3.0',x.main_context(b.a),1)
    except b.f.ContractRejected:pass
    else:raise AssertionError('pump intent cannot target window')
@case('D1-BINDING-VERSION','L4_SYNTHETIC_HOST_COMPOSITION')
def binding(x):
    b=x.Bridge();ctx=x.main_context(b.a);b.initialize_main(ctx,b.a.Clock(now=x.NOW));raw=x.derived('v3-command_pump',{'binding_revision':4});r,c=b.main(raw,'f01-msg/3.0',ctx,1);need(r.admit(c)=='RECIPIENT_BINDING' and not r.hal.requests,'wrong current binding refused')
    b,r,c=main(x);r.admit(c);raw=x.derived('v3-command_pump',body_changes={'command_id':'version2','operation_version':2});_,new=b.main(raw,'f01-msg/3.0',r.context,1)
    need(r.admit(new)=='UNRESOLVED' and len(r.hal.requests)==1,'structural new version not new operation authority')
@case('D2-STRUCTURE-NOT-AUTHORITY','L4_SYNTHETIC_HOST_COMPOSITION')
def authority(x):
    b,r,c=main(x,authority=False);need(r.admit(c)=='AUTHORITY' and not r.hal.requests,'structural validity not authority')
@case('D2-AUTHORITY-NOT-SAFETY','L4_SYNTHETIC_HOST_COMPOSITION')
def safety(x):
    b,r,c=main(x,safe=False);need(r.admit(c)=='SAFETY_CONTEXT' and not r.hal.requests,'transport/authority not local safety')
@case('D2-NO-LIVE-GATE','L4_SYNTHETIC_HOST_COMPOSITION')
def live(x):
    b,r,c=main(x,sc01=False);need(r.admit(c)=='SHARED_DEPENDENCY','open final gate refuses');b,r,c=main(x,physical_approval=True);need(r.admit(c)=='LIVE_DISABLED' and not r.live_outputs_enabled,'synthetic approval cannot enable live output')
@case('D2-ABSOLUTE-EXPIRY','L4_SYNTHETIC_HOST_COMPOSITION')
def expiry(x):
    b,r,c=main(x);r.clock.now=1767348060;need(r.admit(c)=='EXPIRED' and not r.hal.requests,'device absolute expiry independent of TTL')
@case('D2-DUPLICATE-CONFLICT','L4_SYNTHETIC_HOST_COMPOSITION')
def dup(x):
    b,r,c=main(x);r.admit(c);before=list(r.hal.requests);need(r.admit(c)=='DUPLICATE_NO_OUTPUT','duplicate no dispatch');need(r.admit(b.main(x.derived('v3-command_pump',body_changes={'operation_version':2}),'f01-msg/3.0',r.context,1)[1])=='CONFLICT' and before==r.hal.requests,'conflicting identity never repeats activity')
@case('D2-PROTECTION-RESTART','L4_SYNTHETIC_HOST_COMPOSITION')
def protection(x):
    b,r,c=main(x);r.protect(c.resource,'independent emergency');need(r.admit(c)=='LOCAL_PROTECTION_LATCHED','active protection veto');q=b.restart_main();_,c=b.main(*x.vector('v3-command_pump'),q.context,1);need(q.admit(c)=='LOCAL_PROTECTION_LATCHED' and all(a=='LOCAL_PROTECTION_REQUIRED'for _,a,_ in q.hal.requests),'restart protection not cleared')
@case('D2-ACK-RESULT-EVIDENCE','L4_SYNTHETIC_HOST_COMPOSITION')
def evidence(x):
    b,r,c=main(x);r.admit(c);cmd=b.validate(*x.vector('v3-command_pump'));ack=b.validate(x.derived('v3-ack',body_changes={'command_id':c.command_id,'command_sha256':c.digest}),'f01-msg/3.0');b.f.correlate_command_claims(cmd,ack)
    need(r.state[c.resource]=='MOCK_ACTIVE' and not any(e[0]=='PHYSICAL_CONFIRMATION'for e in r.events),'device ACK not completion/physical execution')
    result=b.validate(*x.vector('v3-result_pump'));b.f.correlate_command_claims(cmd,result)
    need(r.result(c.command_id,c.digest,c.resource,result.body.outcome,result.body.evidence.reported_state)=='STATE_CLAIM_ONLY','validated result remains state claim')
    need(r.delivery_evidence(pulses=300)['volume_litres'] is None,'pump state not water delivery');need(r.observed_position(b.a.A,pwm=180)=='unknown','desired/PWM not observed position')
@case('D3-CAPTURE-NOT-DURABLE','L4_SYNTHETIC_HOST_COMPOSITION')
def capture_only(x):
    b,r,c=camera(x);i=healthy(b);need(x.notify_indicator(i,r,c.capture_id)=='NO_DURABLE_RECEIPT' and x.indicator_output(i)[0]!='YELLOW_NOTICE','capture not durable upload')
@case('D3-REFUSAL-CONTRADICTION','L4_SYNTHETIC_HOST_COMPOSITION')
def contradiction(x):
    b,r,c=camera(x,'refused');r.context.network=False;r.monitor();r.context.network=True
    need(r.receipt(receipt(b,r,c))=='CONTRADICTORY_RECEIPT','definite refusal not durable success');i=healthy(b);need(x.notify_indicator(i,r,c.capture_id)=='NO_DURABLE_RECEIPT','contradiction no yellow')
@case('D3-CORRELATED-RECEIPT-FAULT','L4_SYNTHETIC_HOST_COMPOSITION')
def receipt_fault(x):
    b,r,c=camera(x,'handed');z=receipt(b,r,c);need(r.receipt(replace(z,bytes_sha256='0'*64))=='RECEIPT_CORRELATION','actual byte digest must correlate');need(r.receipt(replace(z,capture_id='foreign'))=='UNKNOWN_CAPTURE','receipt belongs to own capture')
    need(r.receipt(z)=='DURABLE_CLAIM','eligible synthetic durable claim');i=healthy(b);x.notify_indicator(i,r,c.capture_id);need(x.indicator_output(i)[0]=='YELLOW_NOTICE','correlated receipt yields synthetic notice')
    i.fault(True);i.health(True,0,True);need(x.indicator_output(i)==('RED_CRITICAL',True),'unresolved critical overrides receipt and healthy observation')
    need(not hasattr(r,'predict') and not hasattr(i,'admit'),'durable upload not inference or actuation')
@case('D3-CP04-PROTECTION-ISOLATION','L4_SYNTHETIC_HOST_COMPOSITION')
def isolation(x):
    b,mainref,cmd=main(x);mainref.protect(cmd.resource,'fault');before=copy.deepcopy(mainref.journal.entries);latched=set(mainref.cutoff_required)
    _,cam,c=camera(x,'handed');cam.receipt(receipt(b,cam,c));i=healthy(b);x.notify_indicator(i,cam,c.capture_id);x.indicator_output(i)
    need(mainref.cutoff_required==latched and mainref.journal.entries==before and mainref.admit(cmd)=='LOCAL_PROTECTION_LATCHED','camera/indicator cannot clear CP04 protection')
@case('D4-CAMERA-ROLLBACK','L4_SYNTHETIC_HOST_COMPOSITION')
def rollback(x):
    b=x.Bridge();r,c=x.capture_fixture(b);r.clock.now=1767348061;need(r.admit(c)=='EXPIRED','expiry setup');r.clock.now=1767348059;need(r.admit(c)=='CLOCK','rollback not renewed capture authority')
    i=healthy(b);i.clock.now=6;i.update();i.clock.now=1;need(x.indicator_output(i)[0]=='RED_UNAVAILABLE','stale health cannot become green via rollback')
@case('D4-RECOVERY-EVIDENCE','L4_SYNTHETIC_HOST_COMPOSITION')
def recovery(x):
    b,r,c=main(x);r.admit(c);q=b.restart_main();need(all(a=='LOCAL_PROTECTION_REQUIRED'for _,a,_ in q.hal.requests),'recovered operation no replay')
    cb,cam,cc=camera(x,'handed');saved=copy.deepcopy(cam.journal.entries);qc=cb.restart_camera();qc.clock.qualified=False;need(not qc.upload_adapter.requests and not qc.capture_adapter.requests,'camera recovery no replay');need(qc.receipt(receipt(cb,qc,cc))=='LATE_OR_UNAUTHORIZED','default recovery time not receipt proof');need(qc.journal.entries==saved and q.journal.entries!=qc.journal.entries,'camera receipt and execution journals distinct')
@case('D4-MISSING-STATE-PERSISTENCE','L4_SYNTHETIC_HOST_COMPOSITION')
def missing_state(x):
    b,r,c=main(x);r.journal.fail_writes=True;need(r.admit(c)=='STORAGE_BEFORE_HANDOFF' and not r.hal.requests,'persistence failure not successful execution')
    _,cam,cc=camera(x);cam.journal.fail_writes=True;need(cam.upload(cc.capture_id)=='STORAGE_REFUSED' and not cam.upload_adapter.requests,'upload persistence failure no success');i=b.c.Indicators();i.boot(missing_snapshot=True);i.health(True,0,True);need(i.update()[0]=='RED_UNAVAILABLE','missing state not proof of safety')
@case('D5-SIX-JOURNEYS','L4_SYNTHETIC_HOST_COMPOSITION')
def journeys(x):
    matrix=json.loads((x.P/'safety/JOURNEY_ACTUATION_ELIGIBILITY_MATRIX.json').read_text());need(len(matrix['rows'])==6,'accepted six journeys reused')
    for j in ('J1','J2','J4','J5'):
        need(not x.journey_permits_mock(j,'pump',True) and not x.journey_permits_mock(j,'window_a',True),'preplant cannot authorize mock actuation')
    need(not x.journey_permits_mock('J3','window_a',True) and x.journey_permits_mock('J3','pump',True),'field independent R4 not greenhouse window')
    need(x.journey_permits_mock('J6','window_a',True) and not x.journey_permits_mock('J6','pump',False),'existing greenhouse retains conditional independent branches')
    need(not x.disease_applicable('J6','pepper') and x.disease_applicable('J3','tomato',{'crop':'tomato','registered':True,'model_version':'explicit-test-version','provenance':'explicit_synthetic_fixture'}),'simulation never adds unsupported crop/model')
    need(all(row['physical_authorized'] is False and not row['actual_BASE_physical_actuators']for row in matrix['rows']),'workflow not physical authority')
@case('D5-DISEASE-NOT-COMMAND','L4_SYNTHETIC_HOST_COMPOSITION')
def disease_branch(x):
    b,r,c=main(x,authority=False);_,cam,cc=camera(x,'handed');cam.receipt(receipt(b,cam,cc));need(r.admit(c)=='AUTHORITY' and not r.hal.requests,'optional camera flow not irrigation authority')
@case('L1-PORTABLE-INTEGRITY','L1_SOURCE_AND_PACKAGE_INTEGRITY')
def integrity(x):
    manifest=json.loads((x.P/'vectors/VECTOR_MANIFEST.json').read_text());need(len(manifest['vectors'])==45,'all45 portable originals')
    for v in manifest['vectors']:
        raw=(x.P/v['raw_file']).read_bytes();need(len(raw)==v['raw_byte_count'] and hashlib.sha256(raw).hexdigest()==v['raw_sha256'],'original raw size/hash')
    need((x.P/'vectors/invalid/invalid-utf8.wire').read_bytes()==b'\xff','historical ff exact byte')
    import subprocess
    root=x.Path(subprocess.check_output(['git','-C',str(x.P),'rev-parse','--show-toplevel'],text=True).strip());relative=str(x.P.relative_to(root));entry='ace3699447c407981b04b54a3f88ece5f962dd09'
    allowed={'README.md','STATUS.md','STATUS.json','RECOVERY.md','CHANGELOG.md','CENTRAL_REVIEW_PACKET.md','HANDOFF_MANIFEST.json'}
    for path in subprocess.check_output(['git','-C',str(root),'ls-tree','-r','--name-only',entry,'--',relative],text=True).splitlines():
        if str(x.Path(path).relative_to(relative))not in allowed:need((root/path).read_bytes()==subprocess.check_output(['git','-C',str(root),'show',entry+':'+path]),'accepted package byte preservation')
