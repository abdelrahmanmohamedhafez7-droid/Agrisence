"""Finite P4-SAF-05 regressions. Pure synthetic fixtures; no output provider."""
from dataclasses import replace
import copy

def register(v):
    case,need,fx=v.case,v.need,v.fx
    fixtures=('v3-command_pump','v3-command_window_a','v3-command_window_b')
    def refuse(r,c,reason):
        before=copy.deepcopy(r.journal.entries);requests=list(r.hal.requests);events=list(r.events)
        need(r.admit(c)=='LOCAL_PROTECTION_LATCHED',reason)
        need(r.journal.entries==before and r.hal.requests==requests and r.events==events,'R3 refusal has no reservation handoff or ACK')
        need(c.resource in r.cutoff_required and not r.live_outputs_enabled,'R3 latch retained without physical confirmation')
    for id,fixture in zip(('R3-01','R3-02','R3-03'),fixtures):
        def test(m,fixture=fixture):
            r,c=fx(m,fixture);r.protect(c.resource,'emergency_inhibit')
            need(r.state[c.resource]=='INHIBITED','R3 initially inactive protected resource')
            refuse(r,c,'R3 protected resource veto')
        case(id,'r3_latch')(test)
    @case('R3-04','r3_latch')
    def healthy(m):
        for fixture in fixtures:
            r,c=fx(m,fixture);r.protect(c.resource,'inhibit');fresh,_=fx(m,fixture);r.context=fresh.context
            refuse(r,c,'R3 healthy context cannot clear latch')
            need(r.result(c.command_id,c.digest,c.resource,'completed','running')=='LATE_UNKNOWN_COMMAND','R3 result cannot enable inactive protected resource')
            refuse(r,c,'R3 result cannot clear latch')
    @case('R3-05','r3_latch')
    def repeated(m):
        for fixture in fixtures:
            r,c=fx(m,fixture);r.protect(c.resource,'inhibit')
            for i in range(12):refuse(r,replace(c,command_id='r3-repeat-'+str(i)),'R3 repeated command veto')
    @case('R3-06','r3_latch')
    def boundary(m):
        for fixture in fixtures:
            r,c=fx(m,fixture);r.protect_after_reserve=True
            need(r.admit(c)=='LOCAL_PROTECTION_LATCHED','R3 boundary protection veto')
            need(r.journal.entries[c.command_id]['stage']=='RESERVED','R3 reservation evidence retained')
            need(all(a=='LOCAL_PROTECTION_REQUIRED'for _,a,_ in r.hal.requests),'R3 boundary no run or movement')
            need(not any(e[0]=='DEVICE_ACK_CLAIM'for e in r.events),'R3 boundary no false ACK')
            need(c.resource in r.cutoff_required and r.state[c.resource]=='UNCERTAIN','R3 boundary remains inhibited uncertain')
    @case('R3-07','r3_latch')
    def same_boot(m):
        for fixture in fixtures:
            r,c=fx(m,fixture);r.protect(c.resource,'inhibit');before=list(r.hal.requests)
            need(r.boot()=='RECOVERY_REQUIRED','R3 same object requires recovery')
            refuse(r,c,'R3 boot retains veto');need(r.hal.requests==before,'R3 boot marker idempotent')
    @case('R3-08','r3_latch')
    def isolation(m):
        for fixture in fixtures:
            r,c=fx(m,fixture);_,a=fx(m,'v3-command_window_a');_,b=fx(m,'v3-command_window_b');_,p=fx(m)
            other=next(x for x in (p,a,b)if x.resource!=c.resource)
            before=(r.state[other.resource],dict(r.position));r.protect(c.resource,'local_inhibit')
            need((r.state[other.resource],r.position)==before,'R3 protection stays resource local')
            need(r.admit(other)=='MOCK_HANDOFF_ONLY','R3 independent resource remains eligible')
            refuse(r,c,'R3 independent execution cannot clear protected latch')
    @case('R3-09','r3_latch')
    def bounded(m):
        for fixture in fixtures:
            r,c=fx(m,fixture);r.protect(c.resource,'inhibit');requests=list(r.hal.requests);events=list(r.events)
            for _ in range(100):r.monitor();r.protect(c.resource,'repeat')
            need(r.hal.requests==requests and r.events==events,'R3 bounded protection monitoring')
            refuse(r,c,'R3 monitor cannot reenable')
    @case('R3-10','r3_latch')
    def unavailable(m):
        for fixture in fixtures:
            r,c=fx(m,fixture);r.journal.fail_writes=True;r.context.network=False;r.clock.valid=False;r.protect(c.resource,'inhibit')
            r.context.network=True;r.clock.valid=True
            refuse(r,c,'R3 protection independent of journal writes')
    @case('R3-11','r3_latch')
    def restart(m):
        for fixture in fixtures:
            r,c=fx(m,fixture);r.protect(c.resource,'inhibit');saved=copy.deepcopy(r.journal.entries)
            for unavailable in (False,True):
                r.journal.fail_writes=unavailable
                q=m.Reference(context=r.context,journal=r.journal)
                need(q.boot()=='RECOVERY_REQUIRED','R3 snapshot restart requires requalification')
                refuse(q,c,'R3 restart snapshot retains veto')
                need(q.journal.entries==saved,'R3 recovery preserves prior execution evidence')
            q=m.Reference();need(q.admit(c)=='LIVE_DISABLED','R3 absent snapshot is not release authority')
        r,c=fx(m);need(r.admit(c)=='MOCK_HANDOFF_ONLY','R3 evidence setup')
        r.result(c.command_id,c.digest,c.resource,'completed','running');r.protect(c.resource,'inhibit');saved=copy.deepcopy(r.journal.entries)
        refuse(r,replace(c,command_id='r3-new-run'),'R3 existing evidence remains protected')
        need(r.journal.entries==saved,'R3 existing result evidence intact')
