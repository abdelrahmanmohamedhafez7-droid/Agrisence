"""Bounded typed submission to one dedicated simulation database owner thread.

No callback, arbitrary SQL or generic method dispatch is exposed to callers.
Concurrency means concurrent submissions; SQLite writes are deliberately
serialized on one connection under the exclusive managed process lease.
"""
from __future__ import annotations
import hashlib
from concurrent.futures import CancelledError, TimeoutError
from dataclasses import fields
import queue
import threading

from iot.f02_b23_validation import validate_boundary
from iot.f02_database import ProvisioningError
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator, Binding, ChannelBinding, ResourceBinding
from iot.f02_g01_authorization import G01DeviceAuthorization
from iot.f02_sessions import Sessions, SyntheticPrincipal


class _SealedIngressFrame:
    """An executor-owned, genuinely immutable snapshot of one ingress frame.

    Central established that the previous carrier was not immutable in fact: a
    normal `__slots__` attribute is reassignable, so a caller could replace the
    payload between validation and execution, and the queue retained the caller's
    object rather than a copy.

    This type closes both holes structurally rather than by convention:

    * The digest is computed once in `__init__` from the exact bytes.
    * Every subsequent access re-verifies the digest, so any mutation of the
      underlying buffer (including a mutable buffer aliased elsewhere) raises
      instead of silently executing different bytes.
    * The bytes are copied with `bytes(payload)`, so a caller cannot alias and
      later mutate the storage this object executes.
    * There is no setter and no public attribute to rebind.
    """

    __slots__ = ('_frame', '_digest', '_length')

    def __init__(self, payload):
        if type(payload) is not bytes:
            raise ProvisioningError('ingress requires the exact byte carrier')
        if len(payload) < 1 or len(payload) > 65536:
            raise ProvisioningError('ingress frame must be 1..65536 bytes')
        # `bytes(b)` of a bytes object returns the same object in CPython, so take
        # an explicit copy to guarantee ownership of the storage.
        owned = bytes(bytearray(payload))
        object.__setattr__(self, '_frame', owned)
        object.__setattr__(self, '_digest', hashlib.sha256(owned).hexdigest())
        object.__setattr__(self, '_length', len(owned))

    def __setattr__(self, name, value):
        raise ProvisioningError('ingress frame snapshot is immutable')

    def __delattr__(self, name):
        raise ProvisioningError('ingress frame snapshot is immutable')

    def payload(self):
        """Return the exact bytes, re-verified against the snapshot digest."""
        frame = self._frame
        if (type(frame) is not bytes or len(frame) != self._length
                or hashlib.sha256(frame).hexdigest() != self._digest):
            raise ProvisioningError('ingress frame snapshot integrity violated')
        return bytes(frame)

    @property
    def digest(self):
        return self._digest

    def __len__(self):
        return self._length

    def __eq__(self, other):
        return type(other) is _SealedIngressFrame and other._digest == self._digest

    def __hash__(self):
        return hash(self._digest)

    def __repr__(self):
        return f'_SealedIngressFrame(<{self._length} bytes>)'


class IngressBytes:
    """The caller-facing exact byte carrier for the dedicated submit-ingest path.

    Bounded at construction, and it cannot be used to smuggle bytes into any
    other request type because it is a distinct type and the validator admits it
    only on this path.
    """

    __slots__ = ('_payload',)

    def __init__(self, payload):
        if type(payload) is not bytes:
            raise ProvisioningError('ingress requires the exact byte carrier')
        if len(payload) < 1 or len(payload) > 65536:
            raise ProvisioningError('ingress frame must be 1..65536 bytes')
        self._payload = payload

    def payload(self):
        return self._payload

    def seal(self):
        """Take the executor-owned immutable snapshot that is actually queued."""
        return _SealedIngressFrame(self._payload)

    def __len__(self):
        return len(self._payload)

    def __eq__(self, other):
        return type(other) is IngressBytes and other._payload == self._payload

    def __hash__(self):
        return hash(self._payload)

    def __repr__(self):
        return f'IngressBytes(<{len(self._payload)} bytes>)'


class _SealedProjectionRequest:
    """An executor-owned, immutable description of ONE projection cycle.

    Central's CP04 finding: the scheduler could not run monitoring while the supervised
    gateway held the F02 owner, and the only alternatives were a second owner (refused)
    or a generic callable submission (refused). This is the bounded typed alternative:
    exactly three fields, all validated, no callable, no SQL, no environment selection by
    the caller and no receipt-time argument. The owner thread decides when it runs.
    """

    __slots__ = ('_environment', '_cycle_id', '_policy_id', '_claim', '_lease_token')

    #: The immutable claim identity a queued projection must present. ``lease_token`` is
    #: carried because the durable claim is sealed over it, and it is never rendered in
    #: ``repr`` or any report: a lease credential does not travel into evidence.
    _CLAIM_FIELDS = ('job_id', 'attempt_no', 'fence', 'lease_owner', 'seal',
                     'occurrence_key', 'payload_digest', 'scope')

    def __init__(self, *, environment, cycle_id, policy_id=None, claim=None):
        if type(environment) is not str or not 1 <= len(environment) <= 64:
            raise ProvisioningError('projection requires an environment string')
        if type(cycle_id) is not str or not 1 <= len(cycle_id) <= 128:
            raise ProvisioningError('projection requires a cycle identity')
        # Policy selection is not delegated to the caller: the executor is not a
        # configuration channel, so a selector is refused at construction — before the
        # request can ever reach the owner thread.
        if policy_id is not None:
            raise ProvisioningError(
                'projection does not accept a caller-supplied policy selector; approved '
                'configuration selects it')
        claim_copy = None
        token = None
        if claim is not None:
            if not isinstance(claim, dict):
                raise ProvisioningError('projection claim must be a mapping')
            missing = [name for name in self._CLAIM_FIELDS if name not in claim]
            if missing:
                raise ProvisioningError(
                    'projection claim is missing ' + ', '.join(sorted(missing)))
            if not isinstance(claim.get('seal'), str) or not claim['seal']:
                raise ProvisioningError('projection claim carries no originating seal')
            scope = claim.get('scope')
            if not isinstance(scope, dict):
                raise ProvisioningError('projection claim carries no scope mapping')
            token = claim.get('lease_token')
            claim_copy = {name: claim[name] for name in self._CLAIM_FIELDS}
            claim_copy['scope'] = {key: scope.get(key) for key in ('farm', 'plot', 'resource')}
        object.__setattr__(self, '_environment', environment)
        object.__setattr__(self, '_cycle_id', cycle_id)
        object.__setattr__(self, '_claim', claim_copy)
        object.__setattr__(self, '_lease_token', token)
        object.__setattr__(self, '_policy_id', policy_id)

    def __setattr__(self, name, value):
        raise ProvisioningError('projection request is immutable')

    @property
    def environment(self):
        return self._environment

    @property
    def cycle_id(self):
        return self._cycle_id

    @property
    def policy_id(self):
        return self._policy_id

    @property
    def claim(self):
        """The originating claim identity, without the lease credential."""
        return dict(self._claim) if self._claim is not None else None

    def claim_digest(self):
        """The claim's own seal, for logs and reports (never the token)."""
        return None if self._claim is None else self._claim.get('seal')

    def __repr__(self):
        return (f'_SealedProjectionRequest(environment={self._environment!r}, '
                f'cycle_id={self._cycle_id!r}, policy_id={self._policy_id!r})')


def _check_request_bounds(args, kwargs):
    remaining=2_500_000
    def visit(obj, depth=0):
        nonlocal remaining
        if depth>8:raise ProvisioningError('request nesting exceeds limit')
        if obj is None or type(obj) in (bool,int):return
        if isinstance(obj,str):
            if len(obj)>65536:raise ProvisioningError('request field too large')
            remaining-=len(obj)
            if remaining<0:raise ProvisioningError('request too large')
            return
        if type(obj) is tuple:
            if len(obj)>256:raise ProvisioningError('request list too large')
            for item in obj:visit(item,depth+1)
            return
        if type(obj) in (IngressBytes,_SealedIngressFrame):
            remaining-=len(obj)
            if remaining<0:raise ProvisioningError('request too large')
            return
        if type(obj) is G01DeviceAuthorization:
            # GC-S17 CP01: the sealed G01 authorization is bounded field by field. Its
            # private construction sentinel is not a request field and is not visited.
            for name in ('environment','node_id','principal_ref','credential_id',
                         'boot_id','session_id','farm','plot','resource_kind',
                         'frame_sha256','attestation_id'):
                visit(getattr(obj,name),depth+1)
            for name in ('credential_version','binding_revision','authority_revision'):
                visit(getattr(obj,name),depth+1)
            return
        if type(obj) in (Binding,ChannelBinding,ResourceBinding,SyntheticPrincipal,SyntheticAdministrator):
            for field in fields(obj):visit(getattr(obj,field.name),depth+1)
            return
        # GC-G02 S02 / CP04: the sealed projection request is a bounded request field of
        # exactly three short strings, visited explicitly — never treated generically.
        if type(obj) is _SealedProjectionRequest:
            visit(obj.environment,depth+1)
            visit(obj.cycle_id,depth+1)
            visit(obj.policy_id,depth+1)
            return
        raise ProvisioningError('unsupported request field')
    visit(args)
    for key,value in kwargs.items():
        visit(key);visit(value)


class ResultHandle:
    """Bounded result wait/cancellation, deliberately without callbacks.

    Cancellation succeeds only before the owner starts the operation. Once
    started it cannot cancel a potentially committed SQLite transaction.
    """
    def __init__(self, owner_thread):
        self._owner_thread=owner_thread
        self._condition=threading.Condition()
        self._state='pending'
        self._value=None
        self._error=None

    def cancel(self):
        with self._condition:
            if self._state!='pending':return False
            self._state='cancelled';self._condition.notify_all();return True

    def cancelled(self):
        with self._condition:return self._state=='cancelled'

    def done(self):
        with self._condition:return self._state in ('cancelled','finished')

    def result(self, timeout=None):
        if threading.current_thread() is self._owner_thread:
            raise ProvisioningError('owner thread cannot wait for submitted work')
        with self._condition:
            if not self._condition.wait_for(lambda:self._state in ('cancelled','finished'),timeout):
                raise TimeoutError()
            if self._state=='cancelled':raise CancelledError()
            if self._error is not None:raise self._error
            return self._value

    def _begin(self):
        with self._condition:
            if self._state=='cancelled':return False
            if self._state!='pending':raise RuntimeError('invalid result state')
            self._state='running';return True

    def _finish(self, *, value=None, error=None):
        with self._condition:
            if self._state!='running':raise RuntimeError('invalid result state')
            self._value=value;self._error=error;self._state='finished'
            self._condition.notify_all()


class SimulationExecutor:
    def __init__(self, directory, *, environment: str, capacity: int=64,
                 require_g01_authorization: bool=False, g01_binding_reader=None,
                 g01_live_authority_reader=None, g01_ordering_guard=None,
                 projection_guard=None, projection_policy=None):
        if type(capacity) is not int or not 1<=capacity<=256:raise ValueError('capacity must be 1..256')
        # GC-S17 CP01/CP02. An executor opened for the OPERATIONAL ingress requires a sealed
        # G01 authorization on every ingest and a server-owned G01 binding reader, and it
        # refuses to start without them: the operational path cannot be opened in a state
        # where the constraint could be omitted. The bounded non-operational simulation
        # consumers keep the default and are unchanged.
        if type(require_g01_authorization) is not bool:
            raise ProvisioningError('require_g01_authorization must be a bool')
        if require_g01_authorization and not callable(g01_binding_reader):
            raise ProvisioningError('operational ingress requires a G01 binding reader')
        if g01_binding_reader is not None and not callable(g01_binding_reader):
            raise ProvisioningError('g01_binding_reader must be callable')
        # GC-S17-R1: the boundary must revalidate the LIVE F03 authority and must hold the
        # cross-store ordering guard across the commit. Both are required for the
        # operational ingress, so an executor opened in a state where either is missing is
        # refused here rather than degrading the boundary at delivery time.
        if require_g01_authorization and not callable(g01_live_authority_reader):
            raise ProvisioningError(
                'operational ingress requires a live F03 authority reader')
        if require_g01_authorization and not callable(g01_ordering_guard):
            raise ProvisioningError(
                'operational ingress requires an authority ordering guard')
        if g01_live_authority_reader is not None and not callable(g01_live_authority_reader):
            raise ProvisioningError('g01_live_authority_reader must be callable')
        if g01_ordering_guard is not None and not callable(g01_ordering_guard):
            raise ProvisioningError('g01_ordering_guard must be callable')
        # GC-G02 S03 / CP02: the effect-ordering guard is installed by the operational
        # composition, never by a submitter. It is opened AFTER the request is dequeued --
        # so authority, claim and deadline are revalidated at the boundary rather than at
        # enqueue time -- and closed only after the projection has committed.
        if projection_guard is not None and not hasattr(projection_guard, 'open'):
            raise ProvisioningError('projection_guard must expose open(request)')
        # GC-G02-S03-R1: the freshness policy is TRUSTED CONFIGURATION, resolved by the
        # deployment before the executor is opened. It is deliberately not a request field
        # (a caller-supplied selector is still refused), and an unapproved policy is
        # refused here rather than projected as "no policy" -- which would silently make
        # every channel UNKNOWN.
        if projection_policy is not None:
            if not getattr(projection_policy, 'approved', False):
                raise ProvisioningError('projection policy is not approved')
            if not getattr(projection_policy, 'policy_id', None) or not isinstance(
                    getattr(projection_policy, 'version', None), int):
                raise ProvisioningError('projection policy is not identifiable')
        self._directory=directory;self._environment=environment
        self._require_g01_authorization=require_g01_authorization
        self._g01_binding_reader=g01_binding_reader
        self._g01_live_reader=g01_live_authority_reader
        self._g01_ordering_guard=g01_ordering_guard
        self._projection_guard=projection_guard
        self._projection_policy=projection_policy
        self._queue=queue.Queue(maxsize=capacity)
        self._mutex=threading.Lock();self._started=threading.Event()
        self._thread=None;self._accepting=False;self._error=None

    def __enter__(self):
        with self._mutex:
            if self._thread is not None:raise ProvisioningError('executor cannot be reused')
            self._thread=threading.Thread(target=self._run,name='f02-simulation-owner',daemon=False)
            self._thread.start()
        self._started.wait()
        if self._error is not None:
            self._thread.join();raise ProvisioningError('simulation executor admission failed') from self._error
        return self

    def _run(self):
        current=None
        try:
            with ManagedSimulation(self._directory,environment=self._environment,require_b23=True) as lease:
                validate_boundary(lease._conn,required=True)
                registry=Registry(lease,administrator=SyntheticAdministrator());sessions=Sessions(registry)
                with self._mutex:self._accepting=True
                self._started.set()
                while True:
                    job=self._queue.get()
                    if job is None:break
                    target,name,args,kwargs,future=job
                    if not future._begin():continue
                    current=future
                    try:
                        if target=='ingress':
                            # Dedicated dispatch, not a generic lookup: the method
                            # name is fixed by the submitter-facing wrapper below
                            # and never chosen by the caller.
                            if name!='accept':
                                raise ProvisioningError('unknown ingress operation')
                            from iot.f02_ingest import IngressSession
                            if len(args)!=1 or type(args[0]) is not _SealedIngressFrame:
                                raise ProvisioningError('ingress requires a sealed frame')
                            # The exact bytes reach the ingress unwrapped from the
                            # carrier; the carrier itself is never a request field.
                            future._finish(value=IngressSession(
                                lease=lease,environment=self._environment,
                                g01_binding_reader=self._g01_binding_reader,
                                g01_live_authority_reader=self._g01_live_reader,
                                g01_ordering_guard=self._g01_ordering_guard).accept(
                                    args[0].payload(),**kwargs))
                        elif target=='projection':
                            # GC-G02 S02 / CP04: the ONE projection operation, executed
                            # on this owner thread inside the lease it already holds. No
                            # second F02 owner is created and no caller-chosen callable is
                            # ever dispatched.
                            if name!='evaluate':
                                raise ProvisioningError('unknown projection operation')
                            if len(args)!=1 or type(args[0]) is not _SealedProjectionRequest:
                                raise ProvisioningError(
                                    'projection requires a sealed projection request')
                            from iot import f02c_worker
                            request=args[0]
                            if request.environment!=self._environment:
                                raise ProvisioningError(
                                    'projection environment does not match the executor')
                            conn=lease.extension_connection(require_extension=True)
                            # Policy selection is not delegated to the caller: the
                            # executor is not a configuration channel. A selector is
                            # refused rather than silently ignored.
                            if request.policy_id is not None:
                                raise ProvisioningError(
                                    'projection does not accept a caller-supplied policy '
                                    'selector; approved configuration selects it')
                            policy=self._projection_policy
                            summary={'cycle_id': request.cycle_id,
                                     'environment': request.environment,
                                     'outcome': 'completed', 'nodes': 0, 'channels': 0,
                                     'clock_regressed': False,
                                     'policy_id': policy.policy_id if policy else None,
                                     'policy_version': policy.version if policy else None,
                                     'executor_thread_owned': True}
                            started=f02c_worker._iso(f02c_worker._CLOCK())
                            now=f02c_worker.canonical_instant(started)
                            # The queued request is revalidated HERE, after dequeue, and
                            # the scheduler's writer exclusion is held across the domain
                            # commit: a reclaim is ordered either before this window (and
                            # refused on durable state) or after the effect is durable.
                            boundary=(self._projection_guard.open(request)
                                      if self._projection_guard is not None else None)
                            try:
                                f02c_worker.project_once_on_lease(
                                    lease, conn, environment=request.environment,
                                    policy=policy, cycle_id=request.cycle_id, now=now,
                                    started=started, summary=summary)
                            finally:
                                if boundary is not None:
                                    boundary.close()
                            if boundary is not None:
                                summary=dict(summary)
                                summary['effect_boundary']=boundary.describe()
                            future._finish(value=summary)
                        else:
                            obj=registry if target=='registry' else sessions
                            future._finish(value=getattr(obj,name)(*args,**kwargs))
                    except Exception as exc:
                        future._finish(error=exc)
                        if lease._uncertain:raise
                    finally:
                        if future.done():current=None
        except BaseException as exc:
            self._error=exc
            if current is not None and not current.done():
                current._finish(error=ProvisioningError('executor interrupted during operation'))
        finally:
            with self._mutex:self._accepting=False
            self._started.set()
            while True:
                try:job=self._queue.get_nowait()
                except queue.Empty:break
                if job is not None:
                    f=job[-1]
                    if f._begin():f._finish(error=ProvisioningError('executor stopped before execution'))

    def _submit(self,target,name,args,kwargs):
        if threading.current_thread() is self._thread:
            raise ProvisioningError('owner thread cannot submit work')
        _check_request_bounds(args,kwargs)
        with self._mutex:
            if not self._accepting:raise ProvisioningError('executor not accepting work')
            future=ResultHandle(self._thread)
            try:self._queue.put_nowait((target,name,args,kwargs,future))
            except queue.Full as exc:raise ProvisioningError('executor queue full') from exc
            return future

    def create_tenant(self,tenant_id):return self._submit('registry','create_tenant',(tenant_id,),{})
    def register_plot(self,tenant_id,farm,plot):return self._submit('registry','register_plot',(tenant_id,farm,plot),{})
    def enroll_node(self,tenant_id,node_id,role,*,inventory_ref=None):return self._submit('registry','enroll_node',(tenant_id,node_id,role),{'inventory_ref':inventory_ref})
    def register_credential(self,node_id,principal_ref):return self._submit('registry','register_credential',(node_id,principal_ref),{})
    def transition_node(self,node_id,target):return self._submit('registry','transition_node',(node_id,target),{})
    def transition_credential(self,node_id,version,target):return self._submit('registry','transition_credential',(node_id,version,target),{})
    def activate_binding(self,node_id,binding):return self._submit('registry','activate_binding',(node_id,binding),{})
    def revoke_binding(self,node_id):return self._submit('registry','revoke_binding',(node_id,),{})
    def transition_capability(self,node_id,revision,*,kind,target,channel_id=None,resource_type=None,resource_key=None):
        return self._submit('registry','transition_capability',(node_id,revision),{'kind':kind,'target':target,'channel_id':channel_id,'resource_type':resource_type,'resource_key':resource_key})
    def start_boot(self,principal,boot_id,session_id,*,authorization,new_boot=False,claimed_node=None):
        return self._submit('sessions','start_boot',(principal,boot_id,session_id),{'authorization':authorization,'new_boot':new_boot,'claimed_node':claimed_node})
    def reconnect(self,principal,boot_id,session_id,*,claimed_node=None):
        return self._submit('sessions','reconnect',(principal,boot_id,session_id),{'claimed_node':claimed_node})
    def revoke_session(self,principal,session_id,*,claimed_node=None):
        return self._submit('sessions','revoke_session',(principal,session_id),{'claimed_node':claimed_node})
    def authorize_session(self,principal,session_id,*,claimed_node=None):
        return self._submit('sessions','authorize_session',(principal,session_id),{'claimed_node':claimed_node})
    @property
    def requires_g01_authorization(self):
        """True for the operational ingress, which cannot be opened without it."""
        return self._require_g01_authorization

    def submit_projection(self,request):
        """Submit ONE F02-C projection cycle to the owner thread.

        Typed on purpose: the argument must be a ``_SealedProjectionRequest``. There is no
        callable parameter, no dispatch name, no environment override and no way to reach
        the executor's connection from the caller's thread.
        """
        if type(request) is not _SealedProjectionRequest:
            raise ProvisioningError('submit_projection requires a sealed projection request')
        # Rejected here rather than on the owner thread: a rejected submission must not
        # disturb the running owner or its lease.
        if request.environment != self._environment:
            raise ProvisioningError(
                'projection environment does not match the executor environment')
        return self._submit('projection','evaluate',(request,),{})

    def submit_ingest(self,frame,*,principal,authorization=None):
        """Submit one exact byte frame to the dedicated ingress operation.

        Typed on purpose: the carrier must be IngressBytes and the caller identity
        must be the exact SyntheticPrincipal type. There is no receipt-time
        argument — receipt time is server-owned — and no way to name a dispatch
        target, pass SQL, register a callback or select an environment.
        """
        if type(frame) is not IngressBytes:
            raise ProvisioningError('submit_ingest requires an IngressBytes frame')
        if type(principal) is not SyntheticPrincipal:
            raise ProvisioningError('submit_ingest requires a SyntheticPrincipal')
        # Seal at submission time: what enters the queue is an executor-owned
        # immutable snapshot, so nothing the caller does afterwards can change the
        # bytes that are eventually executed.
        if authorization is not None and type(authorization) is not G01DeviceAuthorization:
            raise ProvisioningError('submit_ingest authorization must be a sealed G01 authorization')
        if self._require_g01_authorization and authorization is None:
            # Not a policy that can be relaxed by the caller: this executor was opened for
            # the operational ingress, and an unaccompanied delivery is refused here,
            # before it occupies the owner thread.
            raise ProvisioningError('operational ingress requires a sealed G01 authorization')
        sealed = frame.seal()
        request = {'principal': principal}
        if authorization is not None:
            request['authorization'] = authorization
        _check_request_bounds((sealed,), request)
        return self._submit('ingress','accept',(sealed,),request)

    def replay_state(self,principal,boot_id,*,claimed_node=None):
        return self._submit('sessions','replay_state',(principal,boot_id),{'claimed_node':claimed_node})

    def __exit__(self,typ,value,tb):
        if threading.current_thread() is self._thread:
            raise ProvisioningError('owner thread cannot synchronously stop itself')
        with self._mutex:
            accepting=self._accepting;self._accepting=False
        if accepting:
            while self._thread.is_alive():
                try:
                    self._queue.put(None,timeout=0.1)
                    break
                except queue.Full:
                    continue
        self._thread.join()
        if self._error is not None:
            raise ProvisioningError('simulation executor failed or clean publication failed') from self._error
        return False
