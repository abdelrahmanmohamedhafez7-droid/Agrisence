"""INTERNAL_REFERENCE_ONLY deterministic mock oracle, not firmware or a wire validator.
No I/O, no hardware/network/storage provider, no live-output implementation exists.
Inputs are already parsed synthetic F01 claims; cryptographic/transport authority is
an explicit injected test precondition, never inferred by this model.
"""
from dataclasses import dataclass, field
import copy
import math

PUMP='v1:["demo-farm","demo-plot"]'
A='vent_v1:["demo-farm","demo-plot","a"]'
B='vent_v1:["demo-farm","demo-plot","b"]'
STATES=('INHIBITED','IDLE','RESERVED','MOCK_ACTIVE','REPORTED','UNCERTAIN','FAULT')

@dataclass
class Clock:
    now: float = 0.0
    valid: bool = True
    def advance(self, seconds):
        if seconds < 0:
            self.valid=False
        else:
            self.now+=seconds

@dataclass
class Context:
    # All false by default; live operation has no implementing code path.
    synthetic_fixture: bool = False
    authority: bool = False
    recipient: bool = False
    configured: bool = False
    safe: bool = False
    flow_valid: bool = False
    tank_valid: bool = False
    feedback_valid: bool = False
    mechanism_reviewed: bool = False
    network: bool = False
    sc01: bool = False
    sc02: bool = False
    sc03: bool = False
    sc04: bool = False
    ttl: bool = False
    physical_approval: bool = False

@dataclass(frozen=True)
class Command:
    command_id: str
    operation_id: str
    operation_version: int
    resource: str
    intent: str
    parameters: tuple
    digest: str
    expires: float
    node: str = 'sim-main-1'
    boot: str = 'boot-1'
    session: str = 'session-1'
    binding: int = 3
    credential: int = 1
    mode: str = 'simulation'
    environment: str = 'lab-sim'
    protocol: str = 'f01-msg/3.0'
    complete_wrapper: bool = True
    parsed_f01_and_digest_verified: bool = False

class FakeHAL:
    """Records abstract requests in a list; intentionally has NO I/O methods."""
    def __init__(self): self.requests=[]
    def record(self,resource,action,command_id=None):
        self.requests.append((resource,action,command_id))

@dataclass
class Journal:
    entries: dict = field(default_factory=dict)
    corrupt: bool = False
    fail_writes: bool = False
    fail_on_write: set = field(default_factory=set)
    writes: int = 0
    # In-memory recovery snapshot metadata, NOT proof of durable physical storage.
    protection_latches: set = field(default_factory=set)
    def write(self,key,value):
        self.writes+=1
        if self.corrupt or self.fail_writes or self.writes in self.fail_on_write: raise IOError('synthetic journal unavailable')
        self.entries[key]=copy.deepcopy(value)

class Reference:
    def __init__(self,context=None,clock=None,journal=None):
        self.context=context or Context()
        self.clock=clock or Clock()
        self.journal=journal or Journal()
        if type(self.context)is not Context or type(self.clock)is not Clock or type(self.journal)is not Journal:
            raise TypeError("Only inert reference Context/Clock/Journal accepted")
        self.hal=FakeHAL()
        self.state={r:'INHIBITED' for r in (PUMP,A,B)}
        self.position={A:'unknown',B:'unknown'}
        self.current={}
        self.obligations={} # resource -> original unresolved run/movement envelope
        self.cutoff_required=set(self.journal.protection_latches)
        self.events=[]
        self.live_outputs_enabled=False
        self.advance_after_reserve=0.0
        self.protect_after_reserve=False # deterministic test-only boundary injection
        self.crash_at=None   # explicit deterministic test fault: before_reserve/after_reserve/after_handoff
    def boot(self):
        self.current={}
        self.position={A:'unknown',B:'unknown'}
        for resource in self.state:
            rows=[e for e in self.journal.entries.values() if e.get('command') is not None and e['command'].resource==resource]
            unresolved=self.journal.corrupt or bool(rows) or resource in self.obligations or resource in self.cutoff_required or resource in self.journal.protection_latches
            self.state[resource]='UNCERTAIN' if unresolved else 'INHIBITED'
            if unresolved:
                self.obligations.setdefault(resource,{'command':None,'deadline':None})
                self.protect(resource,'startup_unresolved')
        return 'RECOVERY_REQUIRED' if 'UNCERTAIN' in self.state.values() else 'STARTUP_INHIBITED'
    def clock_ok(self):
        return self.clock.valid and type(self.clock.now) in (int,float) and math.isfinite(self.clock.now) and self.clock.now>=0
    def identity(self,c):
        return (c.node,c.boot,c.session,c.binding,c.credential,c.mode,c.environment)
    def fingerprint(self,c):
        # Local equality key, NOT RFC8785 or the F01 content digest implementation.
        return (c.command_id,c.operation_id,c.operation_version,c.resource,c.intent,c.parameters,c.digest,c.expires,self.identity(c),c.protocol)
    def eligible(self,c):
        x=self.context
        if not x.synthetic_fixture or x.physical_approval: return 'LIVE_DISABLED'
        if not c.complete_wrapper or not c.parsed_f01_and_digest_verified or c.protocol!='f01-msg/3.0': return 'WIRE_PRECONDITION'
        if not c.command_id or not c.operation_id or not isinstance(c.digest,str) or len(c.digest)!=64 or any(k not in '0123456789abcdef' for k in c.digest): return 'IDENTITY'
        if self.identity(c)!=('sim-main-1','boot-1','session-1',3,1,'simulation','lab-sim'): return 'RECIPIENT_BINDING'
        if not x.authority or not x.recipient: return 'AUTHORITY'
        if not all((x.sc01,x.sc02,x.sc03,x.sc04,x.ttl)): return 'SHARED_DEPENDENCY'
        if type(c.operation_version)is not int or not 1<=c.operation_version<=2**53-1: return 'OPERATION_VERSION'
        if c.resource not in self.state: return 'RESOURCE'
        try:params=dict(c.parameters)
        except (TypeError,ValueError):return 'PARAMETERS'
        if len(params)!=len(c.parameters): return 'PARAMETERS'
        if c.resource==PUMP and c.intent=='run':
            runtime=params.get('authorized_runtime_s')
            if set(params)!={'authorized_runtime_s'} or type(runtime)not in (int,float) or not math.isfinite(runtime) or runtime<=0: return 'PARAMETERS'
        elif c.resource==PUMP and c.intent=='stop':
            if params: return 'PARAMETERS'
        elif c.resource in (A,B) and c.intent=='set_state':
            if set(params)!={'desired_state'} or params['desired_state']not in ('open','closed'):return 'PARAMETERS'
        else: return 'INTENT'
        if c.intent in ('run','set_state') and c.resource in self.cutoff_required:return 'LOCAL_PROTECTION_LATCHED'
        if not self.clock_ok(): return 'CLOCK'
        if type(c.expires)not in (int,float) or not math.isfinite(c.expires) or c.expires<=self.clock.now: return 'EXPIRED'
        if not x.configured or not x.safe or not x.network: return 'SAFETY_CONTEXT'
        if c.resource==PUMP and c.intent=='run' and not(x.flow_valid and x.tank_valid): return 'PUMP_INPUT'
        if c.resource in (A,B) and not(x.feedback_valid and x.mechanism_reviewed): return 'WINDOW_FEEDBACK'
        if self.journal.corrupt:return 'CORRUPT_JOURNAL'
        previous=[e['command']for e in self.journal.entries.values() if e['command'].operation_id==c.operation_id]
        if any(p.resource!=c.resource for p in previous):return 'OPERATION_RESOURCE'
        if previous and c.operation_version<max(p.operation_version for p in previous):return 'STALE_VERSION'
        return None
    def admit(self,c):
        reason=self.eligible(c)
        if reason:
            if c.intent=='stop' and PUMP in self.obligations:self.protect(PUMP,'invalid_stop:'+reason)
            return reason
        old=self.journal.entries.get(c.command_id)
        if old:
            if self.fingerprint(old['command'])!=self.fingerprint(c): return 'CONFLICT'
            return 'DUPLICATE_NO_OUTPUT'
        # A correlated fresh stop may protect a known mocked run; not an unresolved post-restart action.
        prior=self.current.get(c.resource)
        is_stop=(c.resource==PUMP and c.intent=='stop' and prior is not None and prior.operation_id==c.operation_id and c.operation_version>=prior.operation_version and self.state[PUMP] in ('MOCK_ACTIVE','REPORTED') and prior.intent=='run')
        if self.state[c.resource] in ('UNCERTAIN','FAULT','RESERVED','MOCK_ACTIVE','REPORTED') and not is_stop:
            if c.intent=='stop' and c.resource in self.obligations:self.protect(c.resource,'uncorrelated_stop')
            return 'UNRESOLVED'
        if c.intent=='stop' and not is_stop:return 'STOP_CORRELATION'
        if self.crash_at=='before_reserve':return 'CRASH_BEFORE_RESERVE'
        try:self.journal.write(c.command_id,{'command':c,'stage':'RESERVED','result':None,'started':self.clock.now})
        except IOError:
            if c.resource in self.obligations:self.protect(c.resource,'stop_storage_failure')
            return 'STORAGE_BEFORE_HANDOFF'
        self.state[c.resource]='RESERVED'
        if self.crash_at=='after_reserve':return 'CRASH_AFTER_RESERVE'
        if self.protect_after_reserve:self.protect(c.resource,'synthetic_boundary_inhibit')
        self.clock.advance(self.advance_after_reserve)
        # Recheck independently at the handoff boundary; no stale eligibility ticket.
        reason=self.eligible(c)
        if reason:
            self.state[c.resource]='UNCERTAIN';return reason
        if c.intent in ('run','set_state'):
            deadline=min(c.expires,self.clock.now+dict(c.parameters)['authorized_runtime_s']) if c.intent=='run' else c.expires
            self.obligations.setdefault(c.resource,{'command':c,'deadline':deadline})
        self.current[c.resource]=c
        self.hal.record(c.resource,c.intent,c.command_id)
        self.state[c.resource]='MOCK_ACTIVE'
        if self.crash_at=='after_handoff':
            self.state[c.resource]='UNCERTAIN';return 'CRASH_AFTER_HANDOFF'
        try:self.journal.write(c.command_id,{'command':c,'stage':'POSSIBLY_HANDED_OFF','result':None,'started':self.clock.now})
        except IOError:
            self.state[c.resource]='UNCERTAIN';self.protect(c.resource,'storage_after_handoff');return 'STORAGE_AFTER_HANDOFF'
        self.events.append(('DEVICE_ACK_CLAIM',c.command_id))
        return 'MOCK_HANDOFF_ONLY'
    def protect(self,resource,cause):
        # Latch before any persistence; never overwrite command/result evidence.
        if resource in self.cutoff_required:return
        self.cutoff_required.add(resource)
        self.journal.protection_latches.add(resource)
        self.hal.record(resource,'LOCAL_PROTECTION_REQUIRED')
        if self.state[resource]!='UNCERTAIN':
            self.state[resource]='FAULT' if resource in self.obligations or resource in self.current else 'INHIBITED'
        self.events.append(('LOCAL_PROTECTION_REQUIRED',resource,cause))
        # This is a requirement, NOT a physical output or confirmation.
    def monitor(self):
        for resource,envelope in list(self.obligations.items()):
            x=self.context
            c=envelope['command']
            expired=envelope['deadline'] is None or (self.clock_ok() and self.clock.now>=envelope['deadline'])
            missing=c is None or c.command_id not in self.journal.entries
            unsafe=missing or self.journal.corrupt or self.journal.fail_writes or not(self.clock_ok() and x.safe and x.network and x.configured and x.authority and x.recipient and all((x.sc01,x.sc02,x.sc03,x.sc04,x.ttl)))
            if resource==PUMP:unsafe=unsafe or not(x.flow_valid and x.tank_valid)
            else:unsafe=unsafe or not(x.feedback_valid and x.mechanism_reviewed)
            if expired or unsafe:self.protect(resource,'expired_or_unsafe')
    def result(self,command_id,digest,resource,outcome,reported_state=None):
        row=self.journal.entries.get(command_id)
        if row is None:return 'LATE_UNKNOWN_COMMAND'
        c=row['command']
        if (digest,resource)!=(c.digest,c.resource):return 'RESULT_CORRELATION'
        if row['result'] is not None:
            return 'DUPLICATE_RESULT' if row['result']==(outcome,reported_state) else 'CONFLICTING_RESULT'
        if self.current.get(resource)!=c or self.state[resource] in ('UNCERTAIN','FAULT','INHIBITED') or not self.clock_ok() or self.clock.now>=c.expires:return 'LATE_UNRESOLVED'
        if outcome not in ('completed','failed','unknown'):return 'RESULT_VALUE'
        if outcome=='completed' and resource==PUMP and reported_state!=('running' if c.intent=='run' else 'stopped'):return 'RESULT_VALUE'
        value=(outcome,reported_state)
        try:self.journal.write(command_id,{'command':c,'stage':'REPORTED','result':value,'started':row.get('started',self.clock.now)})
        except IOError:
            self.state[resource]='UNCERTAIN';self.protect(resource,'result_storage_failed');return 'RESULT_STORAGE_UNCERTAIN'
        self.state[resource]='UNCERTAIN' if outcome in ('failed','unknown') else 'REPORTED'
        if outcome in ('failed','unknown'):self.protect(resource,'negative_or_unknown_result')
        self.events.append(('DEVICE_RESULT_CLAIM',command_id,outcome))
        return 'STATE_CLAIM_ONLY'
    def classify_delivery(self,possibly_sent):
        return 'UNKNOWN_RECONCILIATION_REQUIRED' if possibly_sent else 'DEFINITELY_NOT_HANDED_OFF'
    def delivery_evidence(self,pulses=None,quality='good'):
        return {'kind':'operation_evidence','water_delivery':'UNQUALIFIED','physical_confirmation':False,'volume_litres':None}
    def observed_position(self,resource,pwm=None):
        return self.position[resource] # PWM never changes observed position
