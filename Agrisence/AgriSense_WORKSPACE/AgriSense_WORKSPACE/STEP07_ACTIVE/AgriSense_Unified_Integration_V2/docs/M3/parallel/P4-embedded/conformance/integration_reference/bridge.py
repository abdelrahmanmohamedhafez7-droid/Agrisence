"""CP06 finite structural-to-inert-model adapter. NO network/device/production I/O.
The only filesystem reads load package/source pins. No structural claim grants authority.
"""
import sys
sys.dont_write_bytecode=True
import copy
from types import SimpleNamespace
import hashlib
import importlib.util
import importlib.metadata
import json
import subprocess
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
P=Path(__file__).resolve().parents[2]
BASE='ad0ee98dfd76346f7e0e341b0558d8a023cf08d3'
NOW=1767348000.0 # explicit synthetic 2026-01-02T10:00:00Z,not real trusted time
class MappingUnavailable(Exception):pass

def module(path,name):
    if name in sys.modules:
        if Path(sys.modules[name].__file__).resolve()!=Path(path).resolve():raise RuntimeError('module identity conflict')
        return sys.modules[name]
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m

class PrerequisiteUnavailable(RuntimeError):pass
class IntegrityMismatch(RuntimeError):pass

class VerificationFinding(IntegrityMismatch):
    def __init__(self,message,details):super().__init__(message);self.details=details

def _git_call(root,args,prerequisite=False):
    try:return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.PIPE)
    except FileNotFoundError as e:raise PrerequisiteUnavailable('Git executable unavailable')from e
    except subprocess.CalledProcessError as e:
        details={'operation':list(args),'exit_code':e.returncode,'stdout':(e.output or b'').decode(errors='replace'),'stderr':(e.stderr or b'').decode(errors='replace')}
        if prerequisite:raise PrerequisiteUnavailable('Required Git context/object unavailable: '+json.dumps(details))from e
        raise VerificationFinding('Git verification failed: '+json.dumps(details),details)from e

def checked_git(root,*args):
    # Explicit probes distinguish unavailable immutable/context prerequisites from findings.
    if args==('rev-parse','--show-toplevel'):
        return _git_call(root,args,prerequisite=True)
    _git_call(root,('rev-parse','--show-toplevel'),prerequisite=True)
    if args[0]in ('show','ls-tree'):
        spec=next(a for a in args[1:]if not a.startswith('-'))
        _git_call(root,('cat-file','-e',spec),prerequisite=True)
    elif args[0]=='rev-parse':
        for spec in args[1:]:
            if not spec.startswith('-'):_git_call(root,('cat-file','-e',spec),prerequisite=True)
    elif args[0]=='diff':
        refs=[a for a in args[1:]if not a.startswith('-')]
        for ref in refs or ['HEAD']:_git_call(root,('cat-file','-e',ref+'^{commit}'),prerequisite=True)
    return _git_call(root,args)

def read_required(path):
    try:return path.read_bytes()
    except OSError as e:raise PrerequisiteUnavailable('Required worktree source unavailable: '+str(path))from e

def bootstrap():
    try:import rfc8785
    except ImportError as e:raise PrerequisiteUnavailable('rfc8785 missing; require 0.1.4')from e
    try:version=importlib.metadata.version('rfc8785')
    except importlib.metadata.PackageNotFoundError as e:raise PrerequisiteUnavailable('rfc8785 distribution metadata missing')from e
    if version!='0.1.4':raise PrerequisiteUnavailable('rfc8785 version unsupported: '+version+'; require 0.1.4')
    try:
        manifest=json.loads(read_required(P/'CONTRACT_MANIFEST.json'))
        source=next(s for s in manifest['source_pins']if s['path'].endswith('/iot/f01_contracts.py'))
        if not {'path','sha256','blob'}<=source.keys():raise ValueError('incomplete validator pin')
    except (ValueError,KeyError,TypeError,StopIteration)as e:raise IntegrityMismatch('contract manifest integrity invalid')from e
    root=Path(checked_git(P,'rev-parse','--show-toplevel').decode().strip())
    raw=checked_git(root,'show',BASE+':'+source['path']);path=root/source['path']
    if read_required(path)!=raw or hashlib.sha256(raw).hexdigest()!=source['sha256']:raise IntegrityMismatch('pinned validator mismatch')
    blob=checked_git(root,'rev-parse',BASE+':'+source['path']).decode().strip()
    if blob!=source['blob']:raise IntegrityMismatch('pinned validator blob mismatch')
    models={}
    for model in ('conformance/actuation_reference/model.py','conformance/camera_indicator_reference/model.py'):
        modelpath=P/model;rel=str(modelpath.relative_to(root))
        accepted=checked_git(root,'show','ace3699447c407981b04b54a3f88ece5f962dd09:'+rel)
        if read_required(modelpath)!=accepted:raise IntegrityMismatch('accepted model byte mismatch: '+model)
        models[model]=checked_git(root,'rev-parse','ace3699447c407981b04b54a3f88ece5f962dd09:'+rel).decode().strip()
    f=module(path,'cp06_pinned_f01')
    a=module(P/'conformance/actuation_reference/model.py','cp06_accepted_actuation')
    c=module(P/'conformance/camera_indicator_reference/model.py','cp06_accepted_camera')
    return f,a,c,{'validator_file':str(path),'validator_subject':BASE,'validator_blob':blob,'validator_sha256':source['sha256'],'rfc8785_version':version,'rfc8785_file':rfc8785.__file__,'accepted_model_blobs':models}

class StaleOperation(MappingUnavailable):pass

class MappedOperation:
    """Typed claim plus synchronous session/node/generation provenance; no execution methods."""
    def __init__(self,owner,node,generation,claim):
        self._owner=owner;self._node=node;self._generation=generation;self._claim=claim
    def __getattr__(self,name):
        if name.startswith('_'):raise AttributeError(name)
        return copy.deepcopy(getattr(self._claim,name))

class FixtureView:
    """Guarded, narrow fixture knobs; diagnostic values are detached copies, no model methods."""
    def __init__(self,handle,name):object.__setattr__(self,'_handle',handle);object.__setattr__(self,'_name',name)
    def __getattr__(self,name):
        self._handle._check();target=getattr(self._handle._reference,self._name)
        if name.startswith('_')or callable(getattr(target,name)):raise AttributeError(name)
        return copy.deepcopy(getattr(target,name))
    def __setattr__(self,name,value):
        self._handle._check()
        allowed={'context':set(self._handle._reference.context.__dataclass_fields__),'clock':{'now','valid','qualified','high_water'},'journal':{'fail_writes'},'capture_adapter':{'sample','fail'},'upload_adapter':{'outcome'}}
        if name not in allowed.get(self._name,set()):raise MappingUnavailable('unsupported fixture mutation')
        setattr(getattr(self._handle._reference,self._name),name,copy.deepcopy(value))

class OperationalHandle:
    """Single-generation synchronous facade; no public raw mutable operational reference."""
    _operations={'admit','protect','result','delivery_evidence','observed_position','capture','upload','receipt','monitor'}
    def __init__(self,owner,node,generation,reference):
        object.__setattr__(self,'_owner',owner);object.__setattr__(self,'_node',node);object.__setattr__(self,'_generation',generation);object.__setattr__(self,'_reference',reference);object.__setattr__(self,'_views',{})
    def _check(self):self._owner._require(self._node,self._generation)
    def snapshot(self):
        # Detached diagnostics remain readable after retirement; never operational access.
        r=self._reference
        return {'node':self._node,'generation':self._generation,'current_generation':self._owner._generation[self._node],'active':self._owner._active[self._node]and self._generation==self._owner._generation[self._node],
                'journal_identity':id(r.journal),'clock_identity':id(r.clock),'journal_entries':copy.deepcopy(r.journal.entries),'clock':copy.deepcopy(vars(r.clock)),
                'hal_requests':copy.deepcopy(r.hal.requests)if self._node=='main'else[],
                'capture_requests':copy.deepcopy(r.capture_adapter.requests)if self._node=='camera'else[],
                'upload_requests':copy.deepcopy(r.upload_adapter.requests)if self._node=='camera'else[],
                'protection':set(r.cutoff_required)if self._node=='main'else set(),'states':copy.deepcopy(r.state if self._node=='main'else r.states)}
    def notify(self,indicator,key):
        self._check()
        if self._node!='camera'or type(indicator)is not self._owner.c.Indicators:raise MappingUnavailable('bounded accepted indicator fixture required')
        return indicator.notify(self._reference,key)
    def _invoke(self,name,*args,**kwargs):
        self._check() # operational invocation guard
        if name=='admit':
            op=args[0]
            self._owner._require_operation(op,self._node)
            args=(op._claim,)+args[1:]
        return copy.deepcopy(getattr(self._reference,name)(*args,**kwargs))
    def __getattr__(self,name):
        self._check()
        if name in self._operations and hasattr(self._reference,name):
            def invoke(*args,**kwargs):return self._invoke(name,*args,**kwargs)
            return invoke
        if name in ('context','clock','journal','capture_adapter','upload_adapter')and hasattr(self._reference,name):
            if name not in self._views:self._views[name]=FixtureView(self,name)
            return self._views[name]
        if name.startswith('_')or not hasattr(self._reference,name):raise AttributeError(name)
        value=getattr(self._reference,name)
        if callable(value):raise AttributeError(name)
        # HAL request list is detached, never exposes FakeHAL.request().
        if name=='hal':return SimpleNamespace(requests=copy.deepcopy(value.requests))
        return copy.deepcopy(value)
    def __setattr__(self,name,value):raise MappingUnavailable('operational handle is not a mutable reference; use bounded fixture views')

class Bridge:
    def __init__(self):
        self.f,self.a,self.c,self.runtime=bootstrap();self.validations=[]
        self._main=None;self._camera=None
        self._generation={'main':0,'camera':0};self._active={'main':False,'camera':False};self._handles={};self._fail_restart=set()
    def initialize_main(self,context,clock):
        if self._main is not None:raise MappingUnavailable('main already initialized; use explicit restart')
        if context is None or clock is None:raise MappingUnavailable('explicit main context and clock required')
        self._main=self.a.Reference(context=context,clock=clock);self._main.boot()
        return self._publish('main')
    def initialize_camera(self,context,clock):
        if self._camera is not None:raise MappingUnavailable('camera already initialized; use explicit restart')
        if context is None or clock is None:raise MappingUnavailable('explicit camera context and clock required')
        self._camera=self.c.Camera(context=context,clock=clock);self._camera.boot()
        return self._publish('camera')
    def _publish(self,node):
        self._active[node]=True
        handle=OperationalHandle(self,node,self._generation[node],getattr(self,'_'+node))
        self._handles[node]=handle;return handle
    def _require(self,node,generation):
        if not self._active[node]or generation!=self._generation[node]:raise StaleOperation('retired or unavailable operational generation')
    def _require_operation(self,op,node):
        if not isinstance(op,MappedOperation)or op._owner is not self or op._node!=node or op._generation!=self._generation[node]:raise StaleOperation('retired or foreign mapped operation')
    def _retire(self,node):
        self._generation[node]+=1;self._active[node]=False
    def fail_next_restart(self,node):
        if node not in ('main','camera'):raise MappingUnavailable('unsupported node')
        self._fail_restart.add(node)
    def _restart_fixture(self,node):
        if node in self._fail_restart:self._fail_restart.remove(node);raise RuntimeError('finite restart failure fixture')
    def _restart_failed(self,node,previous):
        self._active[node]=False
    def restart_main(self):
        if self._main is None:raise MappingUnavailable('main unavailable; restart is not initialization')
        old=self._main;previous=self._generation['main']
        self._retire('main')
        try:
            self._restart_fixture('main')
            recovered=self.a.Reference(context=old.context,clock=old.clock,journal=old.journal)
            recovered.boot();self._main=recovered
        except Exception as e:
            self._restart_failed('main',previous);raise MappingUnavailable('restart failed; previous generation retired')from e
        return self._publish('main')
    def restart_camera(self):
        if self._camera is None:raise MappingUnavailable('camera unavailable; restart is not initialization')
        old=self._camera;previous=self._generation['camera']
        self._retire('camera')
        try:
            self._restart_fixture('camera')
            recovered=self.c.Camera(context=old.context,clock=old.clock,journal=old.journal)
            recovered.boot();self._camera=recovered
        except Exception as e:
            self._restart_failed('camera',previous);raise MappingUnavailable('restart failed; previous generation retired')from e
        return self._publish('camera')
    def _context(self,context):
        if isinstance(context,FixtureView):
            context._handle._check()
            if context._name!='context':raise MappingUnavailable('context view required')
            return context._handle._reference.context
        return context
    def main_state(self,context):
        if self._main is None:raise MappingUnavailable('main not explicitly initialized')
        if self._context(context)is not self._main.context:raise MappingUnavailable('main context replacement prohibited')
        self._require('main',self._generation['main']);return self._handles['main']
    def camera_state(self,context):
        if self._camera is None:raise MappingUnavailable('camera not explicitly initialized')
        if self._context(context)is not self._camera.context:raise MappingUnavailable('camera context replacement prohibited')
        self._require('camera',self._generation['camera']);return self._handles['camera']
    def validate(self,raw,protocol):
        # Crucial: raw bytes reach strict BASE boundary BEFORE any model mapping.
        msg=self.f.validate_message(raw,expected_deployment=self.f.Deployment('simulation','lab-sim'),expected_protocol_version=protocol)
        self.validations.append(msg.kind)
        return msg
    def main(self,raw,protocol,context=None,credential=None):
        msg=self.validate(raw,protocol)
        if msg.kind!='command' or msg.protocol_version!='f01-msg/3.0':raise MappingUnavailable('Only V3 commands map to CP04; no invented fields/defaults')
        if credential is None:raise MappingUnavailable('credential is not in F01: explicit synthetic provisioned identity required')
        if context is None:raise MappingUnavailable('explicit local context required; wire is not authority or safety')
        b=msg.body
        cmd=self.a.Command(command_id=b.command_id,operation_id=b.operation_id,operation_version=b.operation_version,resource=b.resource.resource_key,intent=b.intent,parameters=tuple(asdict(b.parameters).items()),digest=msg.content_sha256,expires=datetime.fromisoformat(b.expires_at.replace('Z','+00:00')).timestamp(),node=msg.node_id,boot=msg.boot_id,session=msg.session_id,binding=msg.binding_revision,credential=credential,mode=msg.deployment.mode,environment=msg.deployment.environment,protocol=msg.protocol_version,complete_wrapper=True,parsed_f01_and_digest_verified=True)
        ref=self.main_state(context)
        return ref,MappedOperation(self,'main',self._generation['main'],cmd)
    def camera(self,raw,protocol,context=None,credential=None,resource=None):
        msg=self.validate(raw,protocol)
        if msg.kind!='capture_request' or msg.protocol_version!='f01-msg/3.0':raise MappingUnavailable('Only V3 capture request mapping supported')
        if credential is None or resource is None:raise MappingUnavailable('Capture body lacks credential/resource; explicit synthetic sidecar required')
        if context is None:raise MappingUnavailable('explicit camera context required; wire is not authority')
        ident=(msg.node_id,msg.boot_id,msg.session_id,msg.binding_revision,credential,msg.deployment.mode,msg.deployment.environment)
        cmd=self.c.CaptureClaim(capture_id=msg.body.capture_id,content_digest=msg.content_sha256,expires=datetime.fromisoformat(msg.body.expires_at.replace('Z','+00:00')).timestamp(),identity=ident,resource=resource,prevalidated=True)
        ref=self.camera_state(context)
        return ref,MappedOperation(self,'camera',self._generation['camera'],cmd)

def raw(id):return (P/'vectors'/('invalid' if id=='invalid-utf8'else'valid')/(id+'.wire')).read_bytes()
def vector(id):
    vm=json.loads((P/'vectors/VECTOR_MANIFEST.json').read_text());v=next(x for x in vm['vectors']if x['vector_id']==id);return (P/v['raw_file']).read_bytes(),v['protocol_version']
def derived(id,content_changes=None,body_changes=None,session=None):
    """NEW explicit synthetic wire,not a replacement accepted vector; real JCS digest."""
    import rfc8785
    wire=json.loads(vector(id)[0])
    wire['content'].update(content_changes or {});wire['content']['body'].update(body_changes or {})
    if session is not None:wire['session_id']=session
    wire['sha256']=hashlib.sha256(rfc8785.dumps(wire['content'])).hexdigest()
    return json.dumps(wire,ensure_ascii=False).encode()
def main_context(a,**changes):
    fields=dict(synthetic_fixture=True,authority=True,recipient=True,configured=True,safe=True,flow_valid=True,tank_valid=True,feedback_valid=True,mechanism_reviewed=True,network=True,sc01=True,sc02=True,sc03=True,sc04=True,ttl=True)
    fields.update(changes);return a.Context(**fields)
def camera_context(c,**changes):
    fields=dict(synthetic=True,authority=True,recipient=True,configured=True,network=True,g03_fixture=True);fields.update(changes);return c.Context(**fields)
def camera_wire():
    # Accepted vector's boot/session do not match CP05 fixed identity. No alias:
    # explicitly construct a new synthetic frame and validate its new JCS digest.
    return derived('v3-capture_request',{'boot_id':'camera-boot-1'},session='camera-session-1')
def capture_fixture(bridge):
    c=bridge.c;ctx=camera_context(c);bridge.initialize_camera(ctx,c.Clock(now=NOW))
    r,claim=bridge.camera(camera_wire(),'f01-msg/3.0',ctx,'camera-credential-1',c.CAMERA)
    sample=c.Sample();r.capture_adapter.sample=c.Sample(data=sample.data,declared_length=len(sample.data),declared_digest=c.digest(sample.data))
    return r,claim

def journey_rows():
    """Read immutable accepted census, not a new agricultural decision engine."""
    design=json.loads(read_required(P/'safety/JOURNEY_ACTUATION_ELIGIBILITY_MATRIX.json'))['rows']
    census=json.loads(read_required(P/'evidence/CP01_R3_JOURNEY_ROUTING_MATRIX.json'))['rows']
    rows={r['journey']:r for r in census}
    if len(rows)!=6 or {r['journey']for r in design}!=set(rows):raise IntegrityMismatch('journey identity mismatch')
    for r in design:
        original=rows[r['journey']]
        if (r['environment'],r['scenario'],r['accepted_plan'])!=(original['environment'],original['scenario'],original['plan']):raise IntegrityMismatch('accepted journey records disagree')
        if r['backend_rule3']!=original['rule3']or r['backend_rule4']!=original['rule4']:raise IntegrityMismatch('accepted rule applicability disagrees')
    return rows

def journey_route(journey,*,irrigation_branch=False,climate_branch=False,image=False,model_evidence=None):
    row=journey_rows().get(journey)
    if row is None:raise MappingUnavailable('unsupported journey')
    monitor=row['scenario']=='monitor_existing_crop'
    pump=monitor and 'rule4'in row['plan'] and irrigation_branch is True
    windows=monitor and row['environment']=='greenhouse' and 'rule3'in row['plan'] and climate_branch is True
    # Registered evidence is independently supplied, never inferred from a crop label.
    # This bounded census identifies two candidate crops, not a universal live registry.
    declared=row.get('models','')
    candidate_crops=declared.split(' only where registered;',1)[0].split('/')if ' only where registered;'in declared else []
    disease='UNSUPPORTED_OR_PENDING'
    if monitor and 'rule5'in row['plan']:
        disease='AWAITING_IMAGE'
        if image:
            evidence=model_evidence or {}
            disease='CONDITIONAL_SYNTHETIC_ONLY' if (evidence.get('crop')in candidate_crops and evidence.get('registered')is True and evidence.get('model_version') and evidence.get('provenance')=='explicit_synthetic_fixture')else'UNSUPPORTED_OR_PENDING'
    return {'journey':journey,'environment':row['environment'],'scenario':row['scenario'],'plan':row['plan'],'pump':pump,'windows':windows,'disease':disease,'physical_authorized':False}

def journey_permits_mock(journey,resource,independent_branch=False):
    route=journey_route(journey,irrigation_branch=independent_branch if resource=='pump'else False,climate_branch=independent_branch if resource in ('window_a','window_b')else False)
    return route['pump']if resource=='pump'else route['windows']if resource in ('window_a','window_b')else False

def disease_applicable(journey,crop,model_evidence=None):
    if model_evidence is None or model_evidence.get('crop')!=crop:return False
    return journey_route(journey,image=True,model_evidence=model_evidence)['disease']=='CONDITIONAL_SYNTHETIC_ONLY'

def indicator_output(indicator):return indicator.update()

def notify_indicator(indicator,camera,key):return camera.notify(indicator,key)
