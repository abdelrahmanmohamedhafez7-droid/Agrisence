"""Targeted Central CAM01/02/03 synthetic regressions, no I/O providers."""
from dataclasses import replace
import copy

def register(v):
    case,need=v.case,v.need
    fixture,captured,uploaded,receipt,durable,healthy=v.fixture,v.captured,v.uploaded,v.receipt,v.durable,v.healthy
    for mode in ('network','restart','expiry_restart'):
        def test(m,mode=mode):
            r,c=uploaded(m,'refused');before=copy.deepcopy(r.journal.entries[c.capture_id]['attempt_history'])
            if mode=='network':
                r.context.network=False;r.monitor()
                need(r.states[c.capture_id]=='REFUSED','CAM01 definite refusal survives readiness loss')
                r.context.network=True
            else:
                if mode=='expiry_restart':r.clock.advance(100);r.monitor()
                r=m.Camera(context=r.context,journal=r.journal);r.boot()
            need(r.receipt(receipt(m,r,c))=='CONTRADICTORY_RECEIPT','CAM01 refused attempt cannot become receipt success')
            need(r.journal.entries[c.capture_id]['attempt_history']==before and r.notice(c.capture_id)is None,'CAM01 attempt evidence unchanged and no notice')
        case('r2_cam01_'+mode,'r2_attempt')(test)
    @case('r2_cam01_contradictory_receipts','r2_attempt')
    def contradiction(m):
        r,c=uploaded(m,'refused');z=receipt(m,r,c);i=healthy(m)
        for a in (z,z,replace(z,receipt_id='different')):need(r.receipt(a)=='CONTRADICTORY_RECEIPT','contradictory receipt requires reconciliation')
        row=r.journal.entries[c.capture_id]
        need(row['receipt']is None and row['reconciliation_required'] and row['contradictions']==[z,replace(z,receipt_id='different')],'bounded contradiction evidence retained')
        need(i.notify(r,c.capture_id)=='NO_DURABLE_RECEIPT' and i.update()[0]!='YELLOW_NOTICE','no yellow from contradiction')
        need(r.upload(c.capture_id,True)=='RECONCILIATION_REQUIRED','contradiction blocks normal retry')
    @case('r2_cam01_retry_success','r2_attempt')
    def retry(m):
        r,c=uploaded(m,'refused');first=copy.deepcopy(r.journal.entries[c.capture_id]['attempt_history'][0]);r.upload_adapter.outcome='handed'
        need(r.upload(c.capture_id,True)=='AWAITING_RECEIPT','explicit bounded retry establishes new eligible attempt')
        row=r.journal.entries[c.capture_id];need(row['attempt_history'][0]==first and row['attempt_history'][1]['descriptor']==first['descriptor'],'retry retains old outcome and original immutable bytes')
        need(r.receipt(receipt(m,r,c))=='DURABLE_CLAIM','only legitimate retry admits receipt')
    @case('r2_cam01_retry_failure','r2_attempt')
    def retry_failure(m):
        r,c=uploaded(m,'refused');r.upload(c.capture_id,True);row=r.journal.entries[c.capture_id]
        need([a['phase']for a in row['attempt_history']]==['DEFINITELY_REFUSED','DEFINITELY_REFUSED'],'failed retry retains both refusals')
        need(r.receipt(receipt(m,r,c))=='CONTRADICTORY_RECEIPT','failed retry not a successful attempt')
    @case('r2_cam01_unknown_no_retry','r2_attempt')
    def unknown(m):
        r,c=uploaded(m,'unknown');before=copy.deepcopy(r.upload_adapter.requests)
        need(r.upload(c.capture_id,True)=='UNRESOLVED' and r.upload_adapter.requests==before,'indeterminate attempt never blind retry')
    @case('r2_cam01_missing_attempt','r2_attempt')
    def missing(m):
        r,c=captured(m);r.states[c.capture_id]='AWAITING_RECEIPT';r.journal.entries[c.capture_id]['attempts']=1
        need(r.receipt(receipt(m,r,c))=='RECONCILIATION_REQUIRED' and r.notice(c.capture_id)is None,'CAM01 receipt needs eligible causal attempt')
    @case('r2_cam01_post_handoff_write_failure','r2_attempt')
    def post_failure(m):
        r,c=captured(m);write=r.journal.write
        def injected(key,row):
            if row['attempt_history'] and row['attempt_history'][-1]['phase']=='HANDED_OFF':raise IOError('injected after handoff')
            write(key,row)
        r.journal.write=injected
        need(r.upload(c.capture_id)=='STORAGE_UNCERTAIN' and len(r.upload_adapter.requests)==1,'posthandoff write loss conservatively uncertain')
        need(r.journal.entries[c.capture_id]['attempt_history'][-1]['phase']=='POSSIBLY_HANDED_OFF','last durable boundary retained')
        need(r.receipt(receipt(m,r,c))=='RECONCILIATION_REQUIRED' and r.upload(c.capture_id,True)=='UNRESOLVED','lost handoff outcome requires reconciliation,not success or retry')
    @case('r2_cam01_receipt_evidence','r2_attempt')
    def evidence(m):
        r,c,z=durable(m);before=copy.deepcopy(r.journal.entries[c.capture_id]);need(r.receipt(z)=='DUPLICATE_RECEIPT','duplicate durable receipt retained')
        need(r.receipt(replace(z,receipt_id='conflict'))=='CONFLICTING_RECEIPT' and r.journal.entries[c.capture_id]==before,'conflicting receipt never erases original result')
    @case('r2_cam01_buffer_ownership','r2_attempt')
    def ownership(m):
        r,c=captured(m);d=replace(c,capture_id='second');r.admit(d);r.capture(d.capture_id);r.upload_adapter.outcome='refused';r.upload(c.capture_id)
        before=copy.deepcopy(r.journal.entries[d.capture_id]);r.receipt(receipt(m,r,c));need(set(r.buffers)=={c.capture_id,d.capture_id} and r.journal.entries[d.capture_id]==before,'contradiction never consumes another capture buffer')
    @case('r2_cam02_expired_rollback','r2_time')
    def expired(m):
        r,c=fixture(m);r.clock.now=101;need(r.admit(c)=='EXPIRED','expired refusal setup');r.clock.now=99
        need(r.admit(c)=='CLOCK' and not r.journal.entries,'CAM02 rollback cannot restore capture eligibility')
    for stage in ('upload','retry','receipt'):
        def test(m,stage=stage):
            r,c=uploaded(m,'refused') if stage=='retry'else uploaded(m) if stage=='receipt'else captured(m)
            r.clock.now=10;r.monitor();r.clock.now=9
            a=r.upload(c.capture_id,stage=='retry') if stage!='receipt'else r.receipt(receipt(m,r,c))
            need(a==('LATE_OR_UNAUTHORIZED'if stage=='receipt'else'CLOCK'),'rollback blocks '+stage)
            need(r.notice(c.capture_id)is None,'rollback cannot manufacture durable notice')
        case('r2_cam02_rollback_'+stage,'r2_time')(test)
    @case('r2_cam02_stale_health','r2_time')
    def stale(m):
        i=healthy(m);i.clock.now=6;need(i.update()[0]=='RED_UNAVAILABLE','stale health setup');i.clock.now=1
        need(i.update()[0]=='RED_UNAVAILABLE','CAM02 stale health cannot revalidate after rollback')
    @case('r2_cam02_expired_notice','r2_time')
    def notice(m):
        r,c,z=durable(m);i=healthy(m);i.notify(r,c.capture_id);i.clock.now=3;need(i.update()[0]=='GREEN_HEALTHY','expired notice setup');i.clock.now=1
        need(i.update()[0]=='RED_UNAVAILABLE','expired yellow cannot restart after rollback')
    for value,label in [(float('nan'),'nan'),(float('inf'),'inf'),(-1,'negative'),(None,'none'),('bad','string'),(True,'bool'),(10**400,'huge_int')]:
        def test(m,value=value):
            r,c=fixture(m);r.clock.now=value;need(r.admit(c)=='CLOCK','invalid observation failclosed');r.clock.now=1
            need(r.admit(c)=='CLOCK','invalid clock is latched until external qualification')
        case('r2_cam02_invalid_'+label,'r2_time')(test)
    @case('r2_cam02_advance_overflow','r2_time')
    def overflow(m):
        clock=m.Clock(now=1.7e308);clock.advance(1.7e308);need(not clock.valid and not clock.ok(),'overflowed clock advancement failclosed')
    @case('r2_cam02_recovery_floor','r2_time')
    def recover(m):
        r,c=uploaded(m);r.clock.now=50;r.monitor()
        q=m.Camera(context=r.context,journal=r.journal,clock=m.Clock(now=49));q.boot();need(q.receipt(receipt(m,q,c))=='LATE_OR_UNAUTHORIZED' and not q.clock.valid,'retained time floor blocks rollback after recovery')
        q=m.Camera(context=r.context,journal=r.journal);q.boot();need(q.receipt(receipt(m,q,c))=='LATE_OR_UNAUTHORIZED' and not q.clock.qualified,'default zero recovery clock is not qualified')
        q=m.Camera(context=r.context,journal=r.journal,clock=m.Clock(now=51));q.boot();need(q.receipt(receipt(m,q,c))=='DURABLE_CLAIM','explicit monotonic synthetic recovery time can reconcile eligible attempt')
    @case('r2_cam02_indicator_recovery','r2_time')
    def ind_recover(m):
        i=healthy(m);i.clock.now=6;i.update();q=m.Indicators(snapshot=i.snapshot);q.health(True,0,True);need(q.update()[0]=='RED_UNAVAILABLE','recovery indicator clock unqualified')
        q=m.Indicators(snapshot=i.snapshot,clock=m.Clock(now=1));q.health(True,0,True);need(q.update()[0]=='RED_UNAVAILABLE' and not q.clock.valid,'indicator recovery retains time floor')
    @case('r2_cam02_monotonic','r2_time')
    def monotonic(m):
        r,c=captured(m);r.clock.advance(1);need(r.upload(c.capture_id)=='AWAITING_RECEIPT','monotonic upload allowed');r.clock.advance(1);need(r.receipt(receipt(m,r,c))=='DURABLE_CLAIM','monotonic receipt allowed')
    changes=[('inhibit','LOCAL_INHIBIT'),('authority','AUTHORITY'),('recipient','AUTHORITY'),('expiry','EXPIRED'),('network','CONTEXT'),('configured','CONTEXT'),('buffer','IMAGE_IDENTITY'),('descriptor','DESCRIPTOR_IDENTITY'),('claim','CAPTURE_IDENTITY'),('attempt','ATTEMPT_BOUNDARY')]
    for change,expected in changes:
        def test(m,change=change,expected=expected):
            r,c=captured(m);write=r.journal.write;once=[]
            def injected(key,row):
                write(key,row)
                if row['state']=='UPLOADING' and not once:
                    once.append(True)
                    if change=='inhibit':r.inhibited=True
                    elif change in ('authority','recipient','network','configured'):setattr(r.context,change,False)
                    elif change=='expiry':r.clock.now=100
                    elif change=='buffer':r.buffers[key]=b'changed'
                    elif change=='descriptor':r.journal.entries[key]['descriptor']['capture_id']='foreign'
                    elif change=='claim':r.journal.entries[key]['claim']=replace(c,resource='foreign')
                    elif change=='attempt':r.journal.entries[key]['attempt_history'][-1]['phase']='INDETERMINATE'
            r.journal.write=injected
            need(r.upload(c.capture_id)==expected and not r.upload_adapter.requests,'CAM03 post-reservation '+change+' blocks handoff')
            need(r.journal.entries[c.capture_id]['attempt_history'][-1]['phase']=='DEFINITELY_NOT_HANDED_OFF','blocked prehandoff boundary retained')
            need(r.receipt(receipt(m,r,c))=='CONTRADICTORY_RECEIPT' and r.notice(c.capture_id)is None,'blocked attempt cannot yield success/notice')
        case('r2_cam03_'+change,'r2_handoff')(test)
    @case('r2_cam03_refusal_write_failure','r2_handoff')
    def refusal_failure(m):
        r,c=captured(m);write=r.journal.write
        def injected(key,row):
            write(key,row)
            if row['state']=='UPLOADING':r.inhibited=True;r.journal.fail_writes=True
        r.journal.write=injected
        need(r.upload(c.capture_id)=='REFUSAL_STORAGE_UNCERTAIN' and not r.upload_adapter.requests,'refusal persistence failure no handoff')
        need(r.states[c.capture_id]=='UNCERTAIN' and r.receipt(receipt(m,r,c))=='RECONCILIATION_REQUIRED' and r.notice(c.capture_id)is None,'failed refusal storage does not imply receipt eligibility')
    @case('r2_cam03_last_write_fault','r2_handoff')
    def last_fault(m):
        r,c=captured(m);write=r.journal.write
        def injected(key,row):
            write(key,row)
            if row['attempt_history'] and row['attempt_history'][-1]['phase']=='POSSIBLY_HANDED_OFF':r.inhibited=True
        r.journal.write=injected
        need(r.upload(c.capture_id)=='LOCAL_INHIBIT' and not r.upload_adapter.requests,'last durable write still followed by final eligibility check')
    @case('r2_cam03_capture_handoff','r2_handoff')
    def capture(m):
        r,c=fixture(m);write=r.journal.write
        def injected(key,row):
            write(key,row)
            if row['state']=='RESERVED':r.inhibited=True
        r.journal.write=injected;r.admit(c)
        need(r.capture(c.capture_id)=='LOCAL_INHIBIT' and not r.capture_adapter.requests and not r.buffers,'capture rechecks after durable reservation')
    @case('r2_cam03_capture_identity','r2_handoff')
    def capture_identity(m):
        r,c=fixture(m);write=r.journal.write
        def injected(key,row):
            write(key,row)
            if row['state']=='RESERVED':r.journal.entries[key]['claim']=replace(c,capture_id='foreign')
        r.journal.write=injected;r.admit(c)
        need(r.capture(c.capture_id)=='CAPTURE_IDENTITY' and not r.capture_adapter.requests,'capture retained original identity after reservation')

    @case('r2_cam03_reserved_descriptor','r2_handoff')
    def reserved_descriptor(m):
        r,c=captured(m);write=r.journal.write
        def injected(key,row):
            write(key,row)
            if row['state']=='UPLOADING':r.journal.entries[key]['attempt_history'][-1]['descriptor']['capture_id']='foreign'
        r.journal.write=injected
        need(r.upload(c.capture_id)=='ATTEMPT_BOUNDARY' and not r.upload_adapter.requests,'reserved attempt descriptor ownership rechecked')
    @case('r2_cam03_missing_reserved_evidence','r2_handoff')
    def missing_reserved(m):
        r,c=captured(m);write=r.journal.write
        def injected(key,row):
            write(key,row)
            if row['state']=='UPLOADING':r.journal.entries[key]['attempt_history']=[]
        r.journal.write=injected
        need(r.upload(c.capture_id)=='ATTEMPT_BOUNDARY' and not r.upload_adapter.requests,'missing reserved evidence cannot bypass gate or abort refusal')
    @case('r2_cam01_changed_original_claim','r2_attempt')
    def changed_claim(m):
        r,c=uploaded(m);r.journal.entries[c.capture_id]['claim']=replace(c,expires=200)
        need(r.receipt(receipt(m,r,c))=='RECONCILIATION_REQUIRED' and r.notice(c.capture_id)is None,'original attempt claim cannot be silently replaced')

    @case('r2_cam02_missing_recovery_floor','r2_time')
    def missing_floor(m):
        r,c=uploaded(m);r.journal.time_floor=None
        q=m.Camera(context=r.context,journal=r.journal,clock=m.Clock(now=1));q.boot()
        need(q.receipt(receipt(m,q,c))=='LATE_OR_UNAUTHORIZED' and not q.clock.qualified,'missing retained time evidence cannot qualify old operation')
        need(r.journal.time_floor is None,'unqualified observation cannot manufacture missing recovery evidence')
        again=m.Camera(context=r.context,journal=r.journal,clock=m.Clock(now=2));again.boot()
        need(again.receipt(receipt(m,again,c))=='LATE_OR_UNAUTHORIZED','repeated recovery cannot launder missing time floor')
        snapshot=m.IndicatorSnapshot();i=m.Indicators(snapshot=snapshot,clock=m.Clock(now=1));i.health(True,1,True)
        need(i.update()[0]=='RED_UNAVAILABLE' and snapshot.time_floor is None,'missing indicator time floor failclosed')
    @case('r2_cam02_invalid_recovery_floor','r2_time')
    def invalid_floor(m):
        r,c=uploaded(m);r.journal.time_floor=float('nan');q=m.Camera(context=r.context,journal=r.journal,clock=m.Clock(now=1));q.boot()
        need(q.receipt(receipt(m,q,c))=='LATE_OR_UNAUTHORIZED','invalid retained time evidence failclosed')
