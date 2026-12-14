"""Finite synthetic regressions for Central's four R1 findings. No physical I/O."""
from dataclasses import replace

def register(v):
    case,need,fx=v.case,v.need,v.fx
    def start(m,which='v3-command_pump',expires=100):
        r,c=fx(m,which)
        if which=='v3-command_pump':c=replace(c,parameters=(('authorized_runtime_s',20),),expires=expires)
        need(r.admit(c)=='MOCK_HANDOFF_ONLY','regression setup handoff')
        return r,c
    def stop(c,**kw):
        return replace(c,command_id='r2-stop',intent='stop',parameters=(),**kw)
    def no_replay(r):return all(a=='LOCAL_PROTECTION_REQUIRED' for _,a,_ in r.hal.requests)
    for mode in ('pending','failed','unknown','stopped','storage','earlier_expiry','newer','duplicate'):
        def test(m,mode=mode):
            r,c=start(m,expires=10 if mode=='earlier_expiry'else 100)
            r.clock.advance(9 if mode=='earlier_expiry'else 19)
            s=stop(c,operation_version=c.operation_version+1 if mode=='newer'else c.operation_version)
            if mode=='storage':r.journal.fail_writes=True
            admission=r.admit(s)
            need(admission==('STORAGE_BEFORE_HANDOFF' if mode=='storage'else'MOCK_HANDOFF_ONLY'),'stop admission boundary')
            if mode in ('failed','unknown','stopped'):r.result(s.command_id,s.digest,s.resource,'completed'if mode=='stopped'else mode,'stopped'if mode=='stopped'else None)
            if mode=='duplicate':
                requests=list(r.hal.requests);need(r.admit(s)=='DUPLICATE_NO_OUTPUT' and requests==r.hal.requests,'stop duplicate no repeat')
            r.clock.advance(1);r.monitor()
            need(m.PUMP in r.cutoff_required,'R2 original run deadline retained')
        case('r2_saf01_'+mode,'r2_supervision')(test)
    for which,label in [('v3-command_pump','run'),('v3-command_window_a','window_a'),('v3-command_window_b','window_b'),('stop','stop')]:
        for outcome in ('failed','unknown'):
            def test(m,which=which,outcome=outcome):
                r,c=start(m,'v3-command_pump'if which=='stop'else which)
                if which=='stop':c=stop(c);need(r.admit(c)=='MOCK_HANDOFF_ONLY','stop setup')
                need(r.result(c.command_id,c.digest,c.resource,outcome)=='STATE_CLAIM_ONLY','result accepted')
                r.monitor();need(c.resource in r.cutoff_required and r.state[c.resource]=='UNCERTAIN','R2 negative result requires protection')
                need(r.result(c.command_id,c.digest,c.resource,outcome)=='DUPLICATE_RESULT','duplicate evidence survives protection')
                need(r.result(c.command_id,c.digest,c.resource,'completed','other')=='CONFLICTING_RESULT','conflicting evidence survives protection')
                other=m.B if c.resource==m.A else m.A
                need(other not in r.cutoff_required and r.position[other]=='unknown','resource local protection isolation')
            case('r2_saf02_'+label+'_'+outcome,'r2_outcome')(test)
    @case('r2_saf02_journal_failure','r2_outcome')
    def journal_failure(m):
        r,c=start(m);r.journal.fail_writes=True;r.result(c.command_id,c.digest,c.resource,'unknown');r.monitor();need(c.resource in r.cutoff_required,'negative result storage failure protection')
    @case('r2_saf02_late_result','r2_outcome')
    def late_result(m):
        r,c=start(m);r.result(c.command_id,c.digest,c.resource,'unknown');saved=dict(r.journal.entries[c.command_id]);r.clock.advance(101)
        need(r.result(c.command_id,c.digest,c.resource,'completed','running')=='CONFLICTING_RESULT','late conflicting result retained')
        need(r.journal.entries[c.command_id]==saved and c.resource in r.cutoff_required,'late result cannot clear uncertainty')
    for mode in ('clean','before_reserve','after_reserve','after_handoff','stop_handoff','unknown','reported','corrupt','writes_down','window_a','window_b'):
        def test(m,mode=mode):
            r,c=fx(m,'v3-command_window_a'if mode=='window_a'else'v3-command_window_b'if mode=='window_b'else'v3-command_pump')
            if mode in ('before_reserve','after_reserve','after_handoff'):r.crash_at=mode;r.admit(c)
            elif mode not in ('clean','corrupt'):
                need(r.admit(c)=='MOCK_HANDOFF_ONLY','restart setup')
                if mode=='stop_handoff':r.crash_at='after_handoff';r.admit(stop(c))
                if mode in ('unknown','reported'):r.result(c.command_id,c.digest,c.resource,'unknown'if mode=='unknown'else'completed','running'if mode=='reported'else None)
            if mode=='corrupt':r.journal.corrupt=True
            if mode=='writes_down':r.journal.fail_writes=True
            import copy
            saved=copy.deepcopy(r.journal.entries);q=m.Reference(context=r.context,journal=r.journal);q.boot()
            if mode not in ('clean','before_reserve'):need(c.resource in q.cutoff_required,'R2 startup reconstructs protection')
            q.monitor()
            need(q.journal.entries==saved,'restart must preserve journal evidence')
            need(no_replay(q),'R2 restart no run or movement replay')
            if mode in ('clean','before_reserve'):need(not q.cutoff_required,'clean startup definitely no recorded handoff')
            else:need(c.resource in q.cutoff_required,'R2 startup reconstructs protection')
            if mode in ('window_a','window_b'):
                other=m.B if c.resource==m.A else m.A;need(other not in q.cutoff_required,'restart windows remain independent')
        case('r2_saf03_'+mode,'r2_recovery')(test)
    for mode in ('correct','wrong_operation','wrong_resource','stale_version','expired','authority','restart','new_run'):
        def test(m,mode=mode):
            r,c=start(m);need(r.result(c.command_id,c.digest,c.resource,'completed','running')=='STATE_CLAIM_ONLY','reported running setup')
            s=stop(c)
            if mode=='wrong_operation':s=replace(s,operation_id='unrelated')
            if mode=='wrong_resource':s=replace(s,resource=m.A)
            if mode=='stale_version':s=replace(s,operation_version=0)
            if mode=='expired':s=replace(s,expires=0)
            if mode=='authority':r.context.authority=False
            if mode=='restart':r=m.Reference(context=r.context,journal=r.journal);r.boot()
            if mode=='new_run':s=replace(c,command_id='fresh-run')
            before=sum(a in ('run','stop','set_state')for _,a,_ in r.hal.requests);a=r.admit(s)
            if mode=='correct':need(a=='MOCK_HANDOFF_ONLY','R2 reported running permits correlated stop')
            else:
                need(a!='MOCK_HANDOFF_ONLY' and sum(a in ('run','stop','set_state')for _,a,_ in r.hal.requests)==before,'invalid stop or new run refused without output')
                if mode!='new_run':need(m.PUMP in r.cutoff_required,'invalid stop requires independent protection')
        case('r2_saf04_'+mode,'r2_stop')(test)
    for value,label in [(float('nan'),'nan'),(float('inf'),'inf'),(-float('inf'),'negative_inf'),(None,'none'),('bad','string'),(True,'bool'),(-1,'negative')]:
        def test(m,value=value):
            r,c=fx(m);r.clock.now=value;need(r.admit(c)=='CLOCK','nonfinite clock refuses admission')
            r,c=start(m);r.clock.now=value;r.monitor();need(c.resource in r.cutoff_required,'nonfinite clock protection')
        case('r2_clock_'+label,'r2_adjacent')(test)
    @case('r2_missing_journal','r2_adjacent')
    def missing(m):
        r,c=start(m);del r.journal.entries[c.command_id];r.monitor();need(c.resource in r.cutoff_required,'missing journal does not abort protection')
    @case('r2_bounded_protection','r2_adjacent')
    def bounded(m):
        r,c=start(m);r.result(c.command_id,c.digest,c.resource,'unknown');before=list(r.hal.requests)
        for _ in range(100):r.monitor();r.protect(c.resource,'repeat')
        need(r.hal.requests==before,'latched protection bounded')
    @case('r2_protection_preserves_evidence','r2_adjacent')
    def evidence(m):
        import copy
        r,c=start(m);r.result(c.command_id,c.digest,c.resource,'completed','running');before=copy.deepcopy(r.journal.entries);r.protect(c.resource,'manual')
        need(r.journal.entries==before,'protection does not erase result evidence')
    @case('r2_two_windows_restart','r2_adjacent')
    def windows(m):
        r,a=start(m,'v3-command_window_a');_,b=fx(m,'v3-command_window_b');need(r.admit(b)=='MOCK_HANDOFF_ONLY','B setup');q=m.Reference(context=r.context,journal=r.journal);q.boot()
        need(q.cutoff_required=={m.A,m.B} and q.position=={m.A:'unknown',m.B:'unknown'} and no_replay(q),'both unresolved windows protected independently')
