#!/usr/bin/env python3
"""CP05 finite synthetic causal suite, not strict F01 or actual JPEG/hardware tests."""
import sys
sys.dont_write_bytecode=True
import argparse,ast,copy,hashlib,importlib.util,json,subprocess,types
from dataclasses import replace
from pathlib import Path
P=Path(__file__).resolve().parents[1]
MODEL=P/'conformance/camera_indicator_reference/model.py'
ENTRY='295b3b78942cd69bce58da4c5765c262ecb15180'
def module(path,name):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
m=module(MODEL,'cp05_model');CASES={};ASSERTIONS=[]
def need(value,reason):
 ASSERTIONS.append(reason)
 if not value:raise AssertionError(reason)
def case(id,group):
 def wrap(fn):
  if id in CASES:raise AssertionError('duplicate case ID')
  CASES[id]=(group,fn);return fn
 return wrap
def fixture(m):
 # Accepted CP02 prevalidated claims; NOT strict validator execution.
 wire=json.loads((P/'vectors/valid/v3-capture_request.wire').read_bytes())
 x=m.Context(synthetic=True,authority=True,recipient=True,configured=True,network=True,g03_fixture=True)
 c=m.CaptureClaim(capture_id=wire['content']['body']['capture_id'],content_digest=wire['sha256'],prevalidated=True)
 r=m.Camera(context=x);r.boot();sample=m.Sample();r.capture_adapter.sample=replace(sample,declared_length=len(sample.data),declared_digest=m.digest(sample.data))
 return r,c
def captured(m):
 r,c=fixture(m);need(r.admit(c)=='RESERVED','eligible synthetic reservation');need(r.capture(c.capture_id)=='CAPTURED_CLAIM','valid synthetic byte capture');return r,c
def uploaded(m,outcome='handed'):
 r,c=captured(m);r.upload_adapter.outcome=outcome;r.upload(c.capture_id);return r,c
def receipt(m,r,c):
 d=r.journal.entries[c.capture_id]['descriptor'];return m.Receipt(c.capture_id,'receipt-1',d['bytes_sha256'],d['byte_length'],trusted_g03_fixture=True)
def durable(m):
 r,c=uploaded(m);z=receipt(m,r,c);need(r.receipt(z)=='DURABLE_CLAIM','correlated synthetic durable receipt');return r,c,z
def healthy(m):
 i=m.Indicators();i.health(True,0,True);return i
@case('cam_eligible','camera')
def eligible(m):
 r,c=captured(m);need(r.states[c.capture_id]=='UPLOAD_PENDING' and len(r.buffers)==1,'capture owns one buffer,not durable');need(not r.upload_adapter.requests and r.notice(c.capture_id)is None,'capture is not upload/durable receipt')
@case('cam_default','camera')
def default(m):
 _,c=fixture(m);r=m.Camera();need(r.admit(c)=='LIVE_DISABLED' and not r.capture_adapter.requests,'default refuses live')
for id,field,value,reason in [('cam_wrong_identity','identity',('main-node',),'IDENTITY_BINDING'),('cam_wrong_binding','identity',('sim-camera-1','camera-boot-1','camera-session-1',4,'camera-credential-1','simulation','lab-sim'),'IDENTITY_BINDING'),('cam_wrong_resource','resource','other','IDENTITY_BINDING'),('cam_unvalidated','prevalidated',False,'WIRE_PRECONDITION'),('cam_expired','expires',0,'EXPIRED')]:
 def test(m,field=field,value=value,reason=reason):
  r,c=fixture(m);need(r.admit(replace(c,**{field:value}))==reason and not r.journal.entries and not r.capture_adapter.requests,'admission:'+reason)
 case(id,'camera')(test)
for id,field,reason in [('cam_authority','authority','AUTHORITY'),('cam_recipient','recipient','AUTHORITY'),('cam_live_gate','g03_fixture','G03_PENDING'),('cam_network_admission','network','CONTEXT')]:
 def test(m,field=field,reason=reason):
  r,c=fixture(m);setattr(r.context,field,False);need(r.admit(c)==reason and not r.journal.entries,'context:'+reason)
 case(id,'camera')(test)
@case('cam_duplicate','camera')
def duplicate(m):
 r,c=captured(m);before=copy.deepcopy(r.journal.entries);need(r.admit(c)=='DUPLICATE_NO_OUTPUT' and len(r.capture_adapter.requests)==1 and r.journal.entries==before,'duplicate capture no output/evidence change')
@case('cam_conflict','camera')
def conflict(m):
 r,c=captured(m);before=copy.deepcopy(r.journal.entries);need(r.admit(replace(c,content_digest='b'*64))=='CONFLICT' and r.journal.entries==before,'conflicting capture retains evidence')
@case('cam_queue_full','camera')
def queue(m):
 r,c=fixture(m);r.max_queue=1;need(r.admit(c)=='RESERVED','queue setup');need(r.admit(replace(c,capture_id='other'))=='QUEUE_FULL' and len(r.journal.entries)==1,'bounded capture queue')
@case('cam_buffer_full','camera')
def buffer(m):
 r,c=captured(m);r.max_buffers=1;need(r.admit(replace(c,capture_id='other'))=='BUFFER_FULL' and len(r.buffers)==1,'bounded buffer ownership')
@case('cam_capture_failure','camera')
def failure(m):
 r,c=fixture(m);r.admit(c);r.capture_adapter.fail=True;need(r.capture(c.capture_id)=='CAPTURE_FAILED' and not r.buffers,'capture failure no fake image')
for id,field,value in [('cam_missing_bytes','data',b''),('cam_digest_mismatch','declared_digest','0'*64),('cam_length_mismatch','declared_length',999),('cam_wrong_mime','media','image/png'),('cam_wrong_format','format','PNG'),('cam_decode_failure','decoded',False),('cam_tiny_dimensions','width',95),('cam_pixel_cap','width',300000),('cam_memory_cap','data',b'x'*257)]:
 def test(m,field=field,value=value):
  r,c=fixture(m);r.admit(c);r.capture_adapter.sample=replace(r.capture_adapter.sample,**{field:value});need(r.capture(c.capture_id)=='CAPTURE_FAILED' and not r.buffers and not r.upload_adapter.requests,'invalid image rejected:'+field)
 case(id,'camera')(test)
@case('cam_upload','camera')
def upload(m):
 r,c=uploaded(m);d=r.upload_adapter.requests[0][1];need(r.states[c.capture_id]=='AWAITING_RECEIPT' and not any(isinstance(v,bytes)for v in d.values()),'upload metadata only,not durable');need(r.notice(c.capture_id)is None,'transport handoff not durable notice')
@case('cam_missing_receipt','camera')
def missing(m):
 r,c=uploaded(m);r.monitor();need(r.states[c.capture_id]=='AWAITING_RECEIPT' and c.capture_id in r.buffers,'missing receipt stays pending')
@case('cam_receipt','camera')
def good_receipt(m):
 r,c,z=durable(m);need(not r.buffers and r.notice(c.capture_id)==z,'receipt releases owned buffer only after correlation')
for field,value in [('capture_id','foreign'),('bytes_sha256','0'*64),('byte_length',1),('identity',('foreign',)),('resource','foreign'),('media','image/png'),('trusted_g03_fixture',False),('status','captured')]:
 def test(m,field=field,value=value):
  r,c=uploaded(m);z=replace(receipt(m,r,c),**{field:value});before=copy.deepcopy(r.journal.entries);a=r.receipt(z);need(a in ('UNKNOWN_CAPTURE','RECEIPT_CORRELATION')and r.journal.entries==before and c.capture_id in r.buffers,'receipt correlation:'+field)
 case('cam_receipt_wrong_'+field,'camera')(test)
@case('cam_receipt_conflict','camera')
def receipt_conflict(m):
 r,c,z=durable(m);before=copy.deepcopy(r.journal.entries);need(r.receipt(z)=='DUPLICATE_RECEIPT','duplicate receipt classified');need(r.receipt(replace(z,receipt_id='different'))=='CONFLICTING_RECEIPT' and r.journal.entries==before,'conflicting receipt cannot erase evidence')
@case('cam_definite_refusal','camera')
def refusal(m):
 r,c=uploaded(m,'refused');need(r.states[c.capture_id]=='REFUSED' and r.journal.entries[c.capture_id]['upload_outcome']=='refused','definite refusal distinct from unknown')
@case('cam_indeterminate','camera')
def indeterminate(m):
 r,c=uploaded(m,'unknown');need(r.states[c.capture_id]=='UNCERTAIN','indeterminate not definite refusal');before=list(r.upload_adapter.requests);need(r.upload(c.capture_id,True)=='UNRESOLVED' and before==r.upload_adapter.requests,'unknown cannot retry');need(r.receipt(receipt(m,r,c))=='DURABLE_CLAIM','trusted receipt can reconcile indeterminate attempt')
@case('cam_late_receipt','camera')
def late(m):
 r,c=uploaded(m);z=receipt(m,r,c);r.clock.advance(100);need(r.receipt(z)=='LATE_OR_UNAUTHORIZED','late receipt never success');r.monitor();need(r.states[c.capture_id]=='EXPIRED' and not r.buffers,'expiry releases RAM not evidence')
@case('cam_restart','camera')
def restart(m):
 for stage in ('reserved','captured','upload'):
  r,c=fixture(m);r.admit(c)
  if stage!='reserved':r.capture(c.capture_id)
  if stage=='upload':r.upload(c.capture_id)
  saved=copy.deepcopy(r.journal.entries);q=m.Camera(context=r.context,journal=r.journal);need(q.boot()=='RECOVERY_REQUIRED','restart requires reconciliation');q.monitor()
  need(q.states[c.capture_id]=='UNCERTAIN' and not q.capture_adapter.requests and not q.upload_adapter.requests and not q.buffers,'restart no replay or upload success');need(q.journal.entries==saved,'restart evidence intact');need(q.capture(c.capture_id)=='UNRESOLVED' and q.upload(c.capture_id)=='UNRESOLVED','no automatic unresolved resume')
@case('cam_missing_snapshot','camera')
def missing_snapshot(m):
 r,c=fixture(m);r.boot(missing_snapshot=True);need(r.admit(c)=='LOCAL_INHIBIT','missing snapshot not safe startup')
@case('cam_corrupt_journal','camera')
def corrupt(m):
 r,c=fixture(m);r.journal.corrupt=True;r.boot();need(r.admit(c)=='LOCAL_INHIBIT' and r.journal.corrupt,'corrupt journal never repaired')
@case('cam_retry','camera')
def retry(m):
 r,c=uploaded(m,'refused');before=copy.deepcopy(r.upload_adapter.requests);need(r.upload(c.capture_id)=='RETRY_NOT_AUTHORIZED','no implicit retry authority');need(r.upload(c.capture_id,True)=='REFUSED','explicit synthetic retry');need(r.upload(c.capture_id,True)=='RETRY_NOT_AUTHORIZED' and len(r.upload_adapter.requests)==2,'bounded retry attempts');need(r.upload_adapter.requests[0]==r.upload_adapter.requests[1],'retry preserves image identity')
@case('cam_network_loss','camera')
def network(m):
 r,c=uploaded(m);r.context.network=False;r.monitor();need(r.states[c.capture_id]=='UNCERTAIN','network loss not upload success')
@case('cam_boundary_fault','composition')
def boundary(m):
 r,c=fixture(m);r.admit(c);r.fault_before_capture=True;need(r.capture(c.capture_id)=='LOCAL_INHIBIT' and not r.capture_adapter.requests and r.journal.entries[c.capture_id]['state']=='RESERVED','fault before capture blocks handoff')
@case('cam_upload_boundary_fault','composition')
def upload_boundary(m):
 r,c=captured(m);r.fault_before_upload=True;need(r.upload(c.capture_id)=='LOCAL_INHIBIT' and not r.upload_adapter.requests,'fault before upload blocks handoff')
@case('cam_storage_failure','camera')
def storage(m):
 r,c=fixture(m);r.journal.fail_writes=True;need(r.admit(c)=='STORAGE_REFUSED' and not r.capture_adapter.requests,'storage before capture refuses');r,c=captured(m);r.journal.fail_writes=True;need(r.upload(c.capture_id)=='STORAGE_REFUSED' and not r.upload_adapter.requests,'storage before upload refuses')
@case('cam_receipt_storage','camera')
def receipt_storage(m):
 r,c=uploaded(m);r.journal.fail_writes=True;need(r.receipt(receipt(m,r,c))=='STORAGE_UNCERTAIN' and r.notice(c.capture_id)is None and c.capture_id in r.buffers,'receipt persistence before notice/release')
@case('cam_history_full','camera')
def history(m):
 r,c=fixture(m);r.max_history=1;r.admit(c);r.capture_adapter.fail=True;r.capture(c.capture_id);need(r.admit(replace(c,capture_id='next'))=='HISTORY_FULL','history never silently evicts identity')
@case('ind_unknown','indicator')
def unknown(m):
 i=m.Indicators();need(i.update()==('RED_UNAVAILABLE',False),'unknown health never green')
@case('ind_healthy','indicator')
def green(m):
 i=healthy(m);need(i.update()==('GREEN_HEALTHY',False),'explicit fresh healthy context')
@case('ind_critical','indicator')
def critical(m):
 r,c,z=durable(m);i=healthy(m);i.notify(r,c.capture_id);i.fault(True);need(i.update()==('RED_CRITICAL',True),'critical overrides notice')
@case('ind_mute','indicator')
def mute(m):
 i=healthy(m);i.fault(True);i.muted=True;need(i.update()==('RED_CRITICAL',False) and i.snapshot.critical and i.snapshot.fault,'mute does not resolve fault')
@case('ind_capture_only','indicator')
def capture_only(m):
 r,c=captured(m);i=healthy(m);need(i.notify(r,c.capture_id)=='NO_DURABLE_RECEIPT' and i.update()[0]=='GREEN_HEALTHY','capture not durable notification')
@case('ind_receipt','indicator')
def notice(m):
 r,c,z=durable(m);i=healthy(m);need(i.notify(r,c.capture_id)=='NOTICE_PENDING' and i.update()==('YELLOW_NOTICE',False),'eligible durable receipt notice')
@case('ind_duplicate_receipt','indicator')
def dup_notice(m):
 r,c,z=durable(m);i=healthy(m);i.notify(r,c.capture_id);i.clock.advance(1);before=i.notice_until;need(i.notify(r,c.capture_id)=='DUPLICATE_NOTICE' and before==i.notice_until,'duplicate notice no prolongation')
@case('ind_wrong_capture','composition')
def wrong_capture(m):
 r,c,z=durable(m);i=healthy(m);need(i.notify(r,'other')=='NO_DURABLE_RECEIPT' and i.notice_until is None,'different capture cannot consume receipt')
@case('ind_expiry','indicator')
def notice_expiry(m):
 r,c,z=durable(m);i=healthy(m);i.notify(r,c.capture_id);i.clock.advance(2);need(i.update()[0]=='GREEN_HEALTHY','notification expires nonblocking')
@case('ind_stale','indicator')
def stale(m):
 i=healthy(m);i.clock.advance(6);need(i.update()[0]=='RED_UNAVAILABLE','stale health not green')
@case('ind_network_loss','indicator')
def ind_network(m):
 i=healthy(m);i.network=False;need(i.update()[0]=='RED_UNAVAILABLE','network loss not green')
@case('ind_restart','indicator')
def ind_restart(m):
 i=healthy(m);i.fault(True);q=m.Indicators(snapshot=i.snapshot);need(q.boot()==('RED_CRITICAL',True),'restart retains unresolved critical');q.health(True,0,True);need(q.update()[0]=='RED_CRITICAL','new healthy cannot clear unresolved fault');z=m.Indicators();z.boot(missing_snapshot=True);z.health(True,0,True);need(z.update()[0]=='RED_UNAVAILABLE','missing fault snapshot not resolved')
@case('ind_boundary_fault','composition')
def ind_boundary(m):
 i=healthy(m);i.fault_before_output=True;need(i.update()==('RED_CRITICAL',True),'fault before indicator handoff rechecked')
@case('ind_nonblocking','indicator')
def nonblocking(m):
 i=healthy(m)
 for _ in range(100):i.update()
 need(i.clock.now==0 and len(i.adapter.requests)==1,'nonblocking bounded indication updates')
@case('ind_no_actuation','composition')
def no_actuation(m):
 # Do not import/reexecute CP04. Sentinel and static interface isolation only.
 latch={'pump':True,'a':True,'b':True};before=dict(latch);i=healthy(m);i.fault(True);i.muted=True;i.update()
 need(latch==before and not hasattr(i,'admit') and not hasattr(i,'release') and not i.live_outputs_enabled,'indicator no actuation or safety release interface')
@case('cam_resource_buffer_isolation','composition')
def buffer_isolation(m):
 r,c=captured(m);other=replace(c,capture_id='second');r.admit(other);r.capture(other.capture_id);need(set(r.buffers)=={c.capture_id,other.capture_id},'independent bounded buffer ownership');r.upload(c.capture_id);r.receipt(receipt(m,r,c));need(set(r.buffers)=={other.capture_id},'receipt releases only matching buffer')
for label,value in [('nan',float('nan')),('inf',float('inf')),('neginf',float('-inf')),('none',None),('string','bad'),('bool',True),('negative',-1)]:
 def test(m,value=value):
  r,c=fixture(m);r.clock.now=value;need(r.admit(c)=='CLOCK','invalid clock refuses capture');i=healthy(m);i.clock.now=value;need(i.update()[0]=='RED_UNAVAILABLE','invalid clock never green')
 case('clock_'+label,'composition')(test)
@case('clock_rollback','composition')
def rollback(m):
 r,c=uploaded(m);r.clock.advance(-1);r.monitor();need(r.states[c.capture_id]=='UNCERTAIN','rollback retains transfer uncertainty')


@case('cam_retry_expired','camera')
def retry_expired(m):
 r,c=uploaded(m,'refused');r.clock.advance(100);before=list(r.upload_adapter.requests);need(r.upload(c.capture_id,True)=='EXPIRED' and before==r.upload_adapter.requests,'retry never extends original expiry')
@case('cam_buffer_tamper','camera')
def buffer_tamper(m):
 r,c=captured(m);r.buffers[c.capture_id]=b'changed';need(r.upload(c.capture_id)=='IMAGE_IDENTITY' and not r.upload_adapter.requests,'byte identity rechecked before upload')
@case('cam_missing_journal_record','camera')
def missing_record(m):
 r,c=fixture(m);r.admit(c);del r.journal.entries[c.capture_id];need(r.capture(c.capture_id)=='UNRESOLVED' and not r.capture_adapter.requests,'missing record cannot handoff')
@case('cam_clock_loss_pending','camera')
def pending_clock(m):
 r,c=uploaded(m);r.clock.valid=False;r.monitor();need(r.states[c.capture_id]=='UNCERTAIN' and r.notice(c.capture_id)is None,'clock loss not durable image')
@case('cam_durable_restart_no_renotify','composition')
def durable_restart(m):
 r,c,z=durable(m);i=healthy(m);i.notify(r,c.capture_id);q=m.Camera(context=r.context,journal=r.journal);q.boot();j=m.Indicators(snapshot=i.snapshot,clock=m.Clock(now=0));j.health(True,0,True)
 need(j.notify(q,c.capture_id)=='DUPLICATE_NOTICE' and j.update()[0]=='GREEN_HEALTHY','restart no repeated durable notification')
@case('ind_notice_history_bound','indicator')
def notice_history(m):
 i=healthy(m);i.snapshot.seen_receipts={('old'+str(k),'receipt','hash')for k in range(4)};r,c,z=durable(m);need(i.notify(r,c.capture_id)=='NOTICE_HISTORY_FULL' and i.notice_until is None,'bounded notification identity history')
@case('ind_muted_red_survives_health','composition')
def muted_health(m):
 i=healthy(m);i.fault(True);i.muted=True;i.health(True,0,True);need(i.update()==('RED_CRITICAL',False) and i.snapshot.fault,'fresh health and mute cannot resolve fault')

def package():
 trace=json.loads((P/'evidence/CP05_SOURCE_TRACEABILITY.json').read_text())
 root=Path(subprocess.check_output(['git','-C',str(P),'rev-parse','--show-toplevel'],text=True).strip())
 for source in trace['source_pins']+trace['accepted_reference_pins']:
  raw=subprocess.check_output(['git','-C',str(root),'show',source['subject']+':'+source['path']]);blob=subprocess.check_output(['git','-C',str(root),'rev-parse',source['subject']+':'+source['path']],text=True).strip()
  need(blob==source['blob'] and hashlib.sha256(raw).hexdigest()==source['sha256'],'exact source pin')
 relative=str(P.relative_to(root));allowed={'README.md','STATUS.md','STATUS.json','RECOVERY.md','CHANGELOG.md','CENTRAL_REVIEW_PACKET.md','HANDOFF_MANIFEST.json'}
 for path in subprocess.check_output(['git','-C',str(root),'ls-tree','-r','--name-only',ENTRY,'--',relative],text=True).splitlines():
  if str(Path(path).relative_to(relative))not in allowed:need((root/path).read_bytes()==subprocess.check_output(['git','-C',str(root),'show',ENTRY+':'+path]),'all accepted package bytes preserved')
 need((P/'vectors/invalid/invalid-utf8.wire').read_bytes()==b'\xff','original binary vector')
 r2_entry='b0e5e1f571b9d842a6608b6be08b4107698e405b'
 for name in subprocess.check_output(['git','-C',str(root),'ls-tree','-r','--name-only',r2_entry,'--',relative+'/evidence'],text=True).splitlines():
  if name!=relative+'/evidence/CP05_SOURCE_TRACEABILITY.json':need((root/name).read_bytes()==subprocess.check_output(['git','-C',str(root),'show',r2_entry+':'+name]),'R1 and prior historical evidence byte preservation')
 original=json.loads((P/'evidence/CP05_VERIFICATION_RESULTS.json').read_text())
 all_ids=set(CASES)|{'package_integrity'}|{'mutation:'+x[0]for x in MUTANTS}
 need(len(original['checks'])==100 and {c['check_id']for c in original['checks']}<=all_ids,'all 100 R1 identities retained')

 local=trace['local_design_source'];raw=(root/local['path']).read_bytes()
 need(hashlib.sha256(raw).hexdigest()==local['sha256'] and subprocess.check_output(['git','-C',str(root),'hash-object',local['path']],text=True).strip()==local['blob'],'exact local design source')
 ids=set(CASES)|{'package_integrity'}|{'mutation:'+x[0]for x in MUTANTS}
 need(len({r['requirement_id']for r in trace['requirements']})==len(trace['requirements']),'unique requirement identities')
 for requirement in trace['requirements']:
  need(set(requirement['supporting_scenarios'])<=ids and requirement['local_design_source']['blob']==local['blob'],'requirement causal/source references')

 tree=ast.parse(MODEL.read_text())
 imports={n.module for n in ast.walk(tree)if isinstance(n,ast.ImportFrom)}|{a.name for n in ast.walk(tree)if isinstance(n,ast.Import)for a in n.names}
 need(imports<={'dataclasses','copy','hashlib','math'},'inert imports only')
 need(not any(isinstance(n,ast.Call)and isinstance(n.func,ast.Name)and n.func.id in ('open','exec','eval','__import__')for n in ast.walk(tree)),'no live escape')
 ids=set(CASES)|{'package_integrity'}|{'mutation:'+x[0]for x in MUTANTS}
 for path in ['camera/CAMERA_TRANSITION_TABLE.json','indicators/INDICATOR_TRANSITION_TABLE.json']:
  for row in json.loads((P/path).read_text())['transitions']:need(set(row['verification_scenarios'])<=ids,'transition scenario reference')
 matrix=json.loads((P/'camera/CAPTURE_JOURNEY_APPLICABILITY_MATRIX.json').read_text());need(len(matrix['rows'])==6 and {x['journey']for x in matrix['rows']if x['capture_optional']}=={'J3','J6'},'accepted journey applicability')
 prior=json.loads((P/'evidence/CP01_R3_JOURNEY_ROUTING_MATRIX.json').read_text());original=prior['rows'] if 'rows'in prior else prior['journeys']
 need([(r['journey'],r['environment'],r['scenario'])for r in matrix['rows']]==[(r['journey'],r['environment'],r['scenario'])for r in original],'exact six journey identities')

 for path in ['camera/UNRESOLVED_CAMERA_CONFIGURATION_TEMPLATE.json','indicators/UNRESOLVED_INDICATOR_CONFIGURATION_TEMPLATE.json']:
  need(all(v is None for k,v in json.loads((P/path).read_text()).items()if k!='classification'),'physical values unresolved')
MUTANTS=[
('authority_bypass','cam_authority',"if not x.authority or not x.recipient:","if False:",'context:AUTHORITY'),
('expiry_bypass','cam_expired','self.clock.now>=c.expires','False','admission:EXPIRED'),
('capture_fault_bypass','cam_boundary_fault',"if self.inhibited:return 'LOCAL_INHIBIT'","if False:return 'LOCAL_INHIBIT'",'fault before capture blocks handoff'),
('digest_ignored','cam_digest_mismatch',"sample.declared_digest==digest(sample.data)","True",'invalid image rejected:declared_digest'),
('receipt_digest_ignored','cam_receipt_wrong_bytes_sha256',"r.capture_id,r.bytes_sha256,r.byte_length,r.media,r.identity,r.resource","r.capture_id,d['bytes_sha256'],r.byte_length,r.media,r.identity,r.resource",'receipt correlation:bytes_sha256'),
('unknown_as_refused','cam_indeterminate',".get(outcome,'UNCERTAIN')",".get(outcome,'REFUSED')",'indeterminate not definite refusal'),
('restart_success','cam_restart',"else 'UNCERTAIN')for key,row","else 'DURABLE_CLAIM')for key,row",'restart no replay or upload success'),
('retry_unbounded','cam_retry',"row['attempts']>=2","False",'bounded retry attempts'),
('unknown_green','ind_unknown',"not(self.healthy and fresh and self.network)","False",'unknown health never green'),
('healthy_clears_fault','ind_restart',"self.healthy=healthy is True;self.observed=observed;self.network=network","self.healthy=healthy is True;self.observed=observed;self.network=network;self.snapshot.critical=False;self.snapshot.fault=False",'new healthy cannot clear unresolved fault'),
('mute_resolves','ind_mute',"if self.snapshot.critical:","if self.snapshot.critical and not self.muted:",'mute does not resolve fault'),
('duplicate_notice','ind_duplicate_receipt',"if token in self.snapshot.seen_receipts:","if False:",'duplicate notice no prolongation'),
('indicator_boundary_bypass','ind_boundary_fault',"proposed=self.choose() # re-evaluate immediately before fake output","pass # deliberately omit final check",'fault before indicator handoff rechecked')]

MUTANTS += [
('upload_fault_bypass','cam_upload_boundary_fault',"if self.fault_before_upload:self.inhibited=True","if False:self.inhibited=True",'fault before upload blocks handoff'),
('queue_bound_removed','cam_queue_full',"if active>=self.max_queue:","if False:",'bounded capture queue'),
('capture_notice_forged','ind_capture_only',"if row is None or self.states.get(key)!='DURABLE_CLAIM' or row['receipt']is None:return None", "if row is None:return None\n        if row['receipt']is None:\n            d=row['descriptor'];return Receipt(key,'forged',d['bytes_sha256'],d['byte_length'],trusted_g03_fixture=True)",'capture not durable notification'),
('conflicting_receipt_erased','cam_receipt_conflict',"if row['receipt'] is not None:return 'DUPLICATE_RECEIPT' if row['receipt']==r else 'CONFLICTING_RECEIPT'", "if row['receipt'] is not None:return 'DUPLICATE_RECEIPT' if row['receipt']==r else 'DURABLE_CLAIM'",'conflicting receipt cannot erase evidence'),
('buffer_identity_ignored','cam_buffer_tamper',"if data is None or desc is None or digest(data)!=desc['bytes_sha256'] or len(data)!=desc['byte_length']:","if False:",'byte identity rechecked before upload')]

module(P/'conformance/camera_indicator_reference/r2_regressions.py','cp05_r2_regressions').register(sys.modules[__name__])
MUTANTS += [
('CAM01_REFUSAL_TO_UNCERTAINTY_PROMOTION','r2_cam01_network',"elif self.states.get(key)=='REFUSED':continue", "elif self.states.get(key)=='REFUSED':self.states[key]='UNCERTAIN'",'CAM01 definite refusal survives readiness loss'),
('CAM01_RECEIPT_WITHOUT_ELIGIBLE_ATTEMPT','r2_cam01_missing_attempt',"if not self.eligible_attempt(row) or r.capture_id in self.blocked_attempts:", "if False:",'CAM01 receipt needs eligible causal attempt'),
('CAM02_CLOCK_ROLLBACK_ACCEPTANCE','r2_cam02_expired_rollback',"(self.high_water is not None and self.now<self.high_water)","False",'CAM02 rollback cannot restore capture eligibility'),
('CAM02_STALE_HEALTH_REVALIDATION','r2_cam02_stale_health',"(self.high_water is not None and self.now<self.high_water)","False",'CAM02 stale health cannot revalidate after rollback'),
('CAM03_MISSING_POST_RESERVATION_RECHECK','r2_cam03_inhibit',"reason=self.handoff_check(key,row['claim'],desc)","reason=None",'CAM03 post-reservation inhibit blocks handoff')]

def run():
 results=[]
 for id,(group,fn)in CASES.items():
  ASSERTIONS.clear()
  try:fn(m);outcome='passed';error=None
  except Exception as e:outcome='failed';error=type(e).__name__+': '+str(e)
  results.append({'check_id':id,'category':group,'outcome':outcome,'causal_assertions':list(dict.fromkeys(ASSERTIONS)),'error':error})
 ASSERTIONS.clear()
 try:package();outcome='passed';error=None
 except Exception as e:outcome='failed';error=type(e).__name__+': '+str(e)
 results.append({'check_id':'package_integrity','category':'package_integrity','outcome':outcome,'causal_assertions':list(dict.fromkeys(ASSERTIONS)),'error':error})
 source=MODEL.read_text()
 for id,scenario,old,new,reason in MUTANTS:
  name='cp05_mutant_'+id
  try:
   need(old in source,'mutation pattern missing');mut=types.ModuleType(name);sys.modules[name]=mut;exec(compile(source.replace(old,new),'<inert-mutation>','exec'),mut.__dict__)
   try:CASES[scenario][1](mut)
   except AssertionError as e:need(str(e)==reason,'wrong causal assertion: '+str(e))
   else:raise AssertionError('mutant survived')
   outcome='passed';error=None
  except Exception as e:outcome='failed';error=type(e).__name__+': '+str(e)
  finally:sys.modules.pop(name,None)
  results.append({'check_id':'mutation:'+id,'category':'negative_control','scenario':scenario,'expected_causal_assertion':reason,'outcome':outcome,'error':error,'source_replacements':source.count(old)})
 need(len(results)==len({x['check_id']for x in results}),'unique check IDs')
 return {'checkpoint':'P4_CP05_R2_TARGETED_CAMERA_CORRECTION','runtime':{'executable':sys.executable,'python':sys.version,'dependencies':'standard library only'},'executed':len(results),'unique_check_ids':len({x['check_id']for x in results}),'passed':sum(x['outcome']=='passed'for x in results),'failed':sum(x['outcome']=='failed'for x in results),'skipped':0,'blocked':0,'negative_controls_executed':len(MUTANTS),'negative_controls_passed':sum(x['category']=='negative_control'and x['outcome']=='passed'for x in results),'checks':results,'strict_BASE_parser_executed':False,'actual_JPEG_decoder_executed':False,'real_camera_network_GPIO_access':False,'prior_campaigns_rerun':False,'qualification':'synthetic prevalidated claims and injected decoder/authority proof; no target/physical/backend runtime qualification'}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--results',type=Path);args=p.parse_args();r=run();text=json.dumps(r,indent=2)+'\n'
 if args.results:args.results.write_text(text)
 print(text,end='');sys.exit(1 if r['failed']else 0)
