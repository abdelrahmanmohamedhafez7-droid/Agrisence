"""PROPOSED inert host oracle. No camera, network, GPIO, filesystem or live provider.
Synthetic claims and injected decode/authority predicates are NOT BASE validation.
"""
from dataclasses import dataclass, field
import copy
import hashlib
import math

CAMERA='PROPOSED:camera:plot-1'
IDENTITY=('sim-camera-1','camera-boot-1','camera-session-1',3,'camera-credential-1','simulation','lab-sim')
CAMERA_STATES=('INHIBITED','READY','RESERVED','CAPTURING','UPLOAD_PENDING','UPLOADING','AWAITING_RECEIPT','DURABLE_CLAIM','REFUSED','FAILED','UNCERTAIN','EXPIRED')
INDICATOR_STATES=('RED_CRITICAL','RED_UNAVAILABLE','YELLOW_NOTICE','GREEN_HEALTHY')
def digest(data):return hashlib.sha256(data).hexdigest()
@dataclass
class Clock:
    now: float = 0
    valid: bool = True
    def ok(self):return self.valid and type(self.now)in(int,float) and math.isfinite(self.now) and self.now>=0
    def advance(self,delta):
        if type(delta)not in(int,float) or not math.isfinite(delta) or delta<0:self.valid=False
        elif self.ok():self.now+=delta
@dataclass(frozen=True)
class CaptureClaim:
    capture_id: str = 'synthetic-capture-1'
    content_digest: str = 'a'*64
    expires: float = 100
    identity: tuple = IDENTITY
    resource: str = CAMERA
    prevalidated: bool = False
@dataclass
class Context:
    synthetic: bool = False
    authority: bool = False
    recipient: bool = False
    configured: bool = False
    network: bool = False
    g03_fixture: bool = False
    live: bool = False
@dataclass
class Journal:
    entries: dict = field(default_factory=dict)
    corrupt: bool = False
    fail_writes: bool = False
    def write(self,key,row):
        if self.corrupt or self.fail_writes:raise IOError('synthetic storage unavailable')
        self.entries[key]=copy.deepcopy(row)
@dataclass(frozen=True)
class Sample:
    # These bytes are intentionally NOT a JPEG. decoded is an injected test proof.
    data: bytes = b'SYNTHETIC_IMAGE_BYTES_NOT_A_REAL_JPEG'
    media: str = 'image/jpeg'
    format: str = 'JPEG'
    width: int = 96
    height: int = 96
    decoded: bool = True
    declared_length: int = 35
    declared_digest: str = ''
@dataclass(frozen=True)
class Receipt:
    capture_id: str
    receipt_id: str
    bytes_sha256: str
    byte_length: int
    media: str = 'image/jpeg'
    identity: tuple = IDENTITY
    resource: str = CAMERA
    status: str = 'durable'
    trusted_g03_fixture: bool = False
class FakeCapture:
    def __init__(self):self.requests=[];self.fail=False;self.sample=Sample()
    def capture(self,key):
        self.requests.append(key)
        return None if self.fail else self.sample
class FakeUpload:
    def __init__(self):self.requests=[];self.outcome='handed'
    def send(self,key,descriptor):
        self.requests.append((key,copy.deepcopy(descriptor))) # metadata only
        return self.outcome
class Camera:
    def __init__(self,context=None,clock=None,journal=None):
        self.context=context or Context();self.clock=clock or Clock();self.journal=journal or Journal()
        if type(self.context)is not Context or type(self.clock)is not Clock or type(self.journal)is not Journal:raise TypeError('inert objects only')
        self.capture_adapter=FakeCapture();self.upload_adapter=FakeUpload()
        self.buffers={};self.states={};self.inhibited=False;self.events=[]
        self.max_queue=2;self.max_buffers=2;self.max_history=4;self.max_image_bytes=256 # synthetic nondeployable budgets
        self.fault_before_capture=False;self.fault_before_upload=False
        self.live_outputs_enabled=False
    def boot(self,missing_snapshot=False):
        self.buffers={}
        self.inhibited=self.inhibited or self.journal.corrupt or missing_snapshot
        self.states={key:('DURABLE_CLAIM' if row['state']=='DURABLE_CLAIM' else 'UNCERTAIN')for key,row in self.journal.entries.items()}
        return 'RECOVERY_REQUIRED' if self.states or self.inhibited else 'READY'
    def eligible(self,c):
        x=self.context
        if not x.synthetic or x.live:return 'LIVE_DISABLED'
        if not c.prevalidated:return 'WIRE_PRECONDITION'
        if c.identity!=IDENTITY or c.resource!=CAMERA:return 'IDENTITY_BINDING'
        if not x.authority or not x.recipient:return 'AUTHORITY'
        if not x.g03_fixture:return 'G03_PENDING'
        if self.inhibited:return 'LOCAL_INHIBIT'
        if not self.clock.ok():return 'CLOCK'
        if type(c.expires)not in(int,float) or not math.isfinite(c.expires) or self.clock.now>=c.expires:return 'EXPIRED'
        if not x.configured or not x.network:return 'CONTEXT'
        if self.journal.corrupt:return 'CORRUPT'
        return None
    def save(self,key,row):
        try:self.journal.write(key,row);return True
        except IOError:self.states[key]='UNCERTAIN';return False
    def admit(self,c):
        reason=self.eligible(c)
        if reason:return reason
        if not c.capture_id:return 'IDENTITY_BINDING'
        old=self.journal.entries.get(c.capture_id)
        if old:return 'DUPLICATE_NO_OUTPUT' if old['claim']==c else 'CONFLICT'
        if len(self.journal.entries)>=self.max_history:return 'HISTORY_FULL'
        active=sum(s not in ('DURABLE_CLAIM','FAILED','EXPIRED')for s in self.states.values())
        if active>=self.max_queue:return 'QUEUE_FULL'
        if len(self.buffers)>=self.max_buffers:return 'BUFFER_FULL'
        row={'claim':c,'state':'RESERVED','descriptor':None,'attempts':0,'receipt':None,'upload_outcome':None}
        if not self.save(c.capture_id,row):return 'STORAGE_REFUSED'
        self.states[c.capture_id]='RESERVED'
        return 'RESERVED'
    def capture(self,key):
        row=copy.deepcopy(self.journal.entries.get(key))
        if row is None or self.states.get(key)!='RESERVED':return 'UNRESOLVED'
        if self.fault_before_capture:self.inhibited=True
        reason=self.eligible(row['claim'])
        if reason:return reason
        if len(self.buffers)>=self.max_buffers:return 'BUFFER_FULL'
        self.states[key]='CAPTURING';sample=self.capture_adapter.capture(key)
        valid=sample is not None and type(sample)is Sample and type(sample.data)is bytes and 0<len(sample.data)<=self.max_image_bytes and sample.media=='image/jpeg' and sample.format=='JPEG' and sample.decoded and type(sample.width)is int and type(sample.height)is int and min(sample.width,sample.height)>=96 and sample.width*sample.height<=20000000
        if valid:valid=sample.declared_length==len(sample.data) and sample.declared_digest==digest(sample.data)
        if not valid:
            row['state']='FAILED';self.states[key]='FAILED';self.save(key,row);return 'CAPTURE_FAILED'
        desc={'capture_id':key,'bytes_sha256':digest(sample.data),'byte_length':len(sample.data),'media':'image/jpeg','identity':row['claim'].identity,'resource':row['claim'].resource}
        self.buffers[key]=sample.data;row.update(state='UPLOAD_PENDING',descriptor=desc)
        if not self.save(key,row):self.buffers.pop(key,None);return 'STORAGE_UNCERTAIN'
        self.states[key]='UPLOAD_PENDING';self.events.append(('CAPTURED_CLAIM',key));return 'CAPTURED_CLAIM'
    def upload(self,key,retry_grant=False):
        row=copy.deepcopy(self.journal.entries.get(key));state=self.states.get(key)
        if row is None:return 'UNRESOLVED'
        if state=='REFUSED':
            if not retry_grant or row['attempts']>=2:return 'RETRY_NOT_AUTHORIZED'
        elif state!='UPLOAD_PENDING':return 'UNRESOLVED'
        if self.fault_before_upload:self.inhibited=True
        reason=self.eligible(row['claim'])
        if reason:return reason
        data=self.buffers.get(key);desc=row['descriptor']
        if data is None or desc is None or digest(data)!=desc['bytes_sha256'] or len(data)!=desc['byte_length']:return 'IMAGE_IDENTITY'
        row['attempts']+=1;row['state']='UPLOADING'
        if not self.save(key,row):return 'STORAGE_REFUSED'
        self.states[key]='UPLOADING';outcome=self.upload_adapter.send(key,desc)
        row['upload_outcome']=outcome
        row['state']={'handed':'AWAITING_RECEIPT','refused':'REFUSED'}.get(outcome,'UNCERTAIN')
        self.states[key]=row['state']
        if not self.save(key,row):return 'STORAGE_UNCERTAIN'
        return row['state']
    def receipt(self,r):
        row=copy.deepcopy(self.journal.entries.get(r.capture_id))
        if row is None:return 'UNKNOWN_CAPTURE'
        if row['receipt'] is not None:return 'DUPLICATE_RECEIPT' if row['receipt']==r else 'CONFLICTING_RECEIPT'
        if self.states.get(r.capture_id)not in ('AWAITING_RECEIPT','UNCERTAIN') or row['attempts']==0:return 'NO_ATTEMPT'
        if self.eligible(row['claim'])is not None:return 'LATE_OR_UNAUTHORIZED'
        d=row['descriptor']
        if not r.trusted_g03_fixture or r.status!='durable' or not r.receipt_id or d is None or (r.capture_id,r.bytes_sha256,r.byte_length,r.media,r.identity,r.resource)!=(d['capture_id'],d['bytes_sha256'],d['byte_length'],d['media'],d['identity'],d['resource']):return 'RECEIPT_CORRELATION'
        row.update(state='DURABLE_CLAIM',receipt=r)
        if not self.save(r.capture_id,row):return 'STORAGE_UNCERTAIN'
        self.states[r.capture_id]='DURABLE_CLAIM';self.buffers.pop(r.capture_id,None)
        self.events.append(('DURABLE_IMAGE_CLAIM',r.capture_id));return 'DURABLE_CLAIM'
    def notice(self,key):
        row=self.journal.entries.get(key)
        if row is None or self.states.get(key)!='DURABLE_CLAIM' or row['receipt']is None:return None
        return row['receipt']
    def monitor(self):
        for key,row in self.journal.entries.items():
            if self.states.get(key)in ('DURABLE_CLAIM','FAILED','EXPIRED'):continue
            if not self.clock.ok() or not self.context.network or self.inhibited:self.states[key]='UNCERTAIN'
            elif self.clock.now>=row['claim'].expires:self.states[key]='EXPIRED';self.buffers.pop(key,None)
@dataclass
class IndicatorSnapshot:
    critical: bool = False
    fault: bool = False
    seen_receipts: set = field(default_factory=set)
class FakeIndicator:
    def __init__(self):self.requests=[]
    def record(self,state,buzzer):
        value=(state,buzzer)
        if not self.requests or self.requests[-1]!=value:self.requests.append(value)
class Indicators:
    def __init__(self,clock=None,snapshot=None):
        self.clock=clock or Clock();self.snapshot=snapshot or IndicatorSnapshot()
        if type(self.clock)is not Clock or type(self.snapshot)is not IndicatorSnapshot:raise TypeError('inert objects only')
        self.adapter=FakeIndicator();self.healthy=False;self.observed=None;self.network=False
        self.muted=False;self.notice_until=None;self.fault_before_output=False
        self.fresh_ticks=5;self.notice_ticks=2 # SYNTHETIC ONLY,not hardwareapproved
        self.live_outputs_enabled=False
    def boot(self,missing_snapshot=False):
        self.healthy=False;self.observed=None;self.network=False;self.notice_until=None
        if missing_snapshot:self.snapshot.fault=True
        return self.update()
    def health(self,healthy,observed,network=True):
        self.healthy=healthy is True;self.observed=observed;self.network=network
    def fault(self,critical=False):
        self.snapshot.fault=True;self.snapshot.critical=self.snapshot.critical or critical;self.notice_until=None
    def notify(self,camera,key):
        if type(camera)is not Camera:return 'NO_DURABLE_RECEIPT'
        receipt=camera.notice(key)
        if receipt is None:return 'NO_DURABLE_RECEIPT'
        token=(receipt.capture_id,receipt.receipt_id,receipt.bytes_sha256)
        if token in self.snapshot.seen_receipts:return 'DUPLICATE_NOTICE'
        if len(self.snapshot.seen_receipts)>=4:return 'NOTICE_HISTORY_FULL'
        self.snapshot.seen_receipts.add(token)
        if not self.clock.ok() or self.snapshot.fault or self.snapshot.critical:return 'SUPPRESSED'
        self.notice_until=self.clock.now+self.notice_ticks
        return 'NOTICE_PENDING'
    def choose(self):
        fresh=self.clock.ok() and type(self.observed)in(int,float) and math.isfinite(self.observed) and 0<=self.clock.now-self.observed<=self.fresh_ticks
        if self.snapshot.critical:return ('RED_CRITICAL',not self.muted)
        if self.snapshot.fault or not(self.healthy and fresh and self.network):return ('RED_UNAVAILABLE',False)
        if self.notice_until is not None and self.clock.now<self.notice_until:return ('YELLOW_NOTICE',False)
        return ('GREEN_HEALTHY',False)
    def update(self):
        proposed=self.choose()
        if self.fault_before_output:self.fault(critical=True)
        proposed=self.choose() # re-evaluate immediately before fake output
        self.adapter.record(*proposed);return proposed
