"""Bounded typed submission to one dedicated simulation database owner thread.

No callback, arbitrary SQL or generic method dispatch is exposed to callers.
Concurrency means concurrent submissions; SQLite writes are deliberately
serialized on one connection under the exclusive managed process lease.
"""
from __future__ import annotations
from concurrent.futures import CancelledError, TimeoutError
from dataclasses import fields
import queue
import threading

from iot.f02_b23_validation import validate_boundary
from iot.f02_database import ProvisioningError
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator, Binding, ChannelBinding, ResourceBinding
from iot.f02_sessions import Sessions, SyntheticPrincipal


class IngressBytes:
    """The exact immutable byte carrier for the dedicated submit-ingest operation.

    Deliberately a distinct type rather than admitting `bytes` generally: the
    request validator stays closed to bytes everywhere else, so no unrelated
    registry or session request silently gains a byte channel. The carrier is
    immutable, bounded at construction and re-checked by the validator.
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

    def __len__(self):
        return len(self._payload)

    def __eq__(self, other):
        return type(other) is IngressBytes and other._payload == self._payload

    def __hash__(self):
        return hash(self._payload)

    def __repr__(self):
        # Never render the payload into logs or evidence.
        return f'IngressBytes(<{len(self._payload)} bytes>)'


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
        if type(obj) is IngressBytes:
            remaining-=len(obj)
            if remaining<0:raise ProvisioningError('request too large')
            return
        if type(obj) in (Binding,ChannelBinding,ResourceBinding,SyntheticPrincipal,SyntheticAdministrator):
            for field in fields(obj):visit(getattr(obj,field.name),depth+1)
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
    def __init__(self, directory, *, environment: str, capacity: int=64):
        if type(capacity) is not int or not 1<=capacity<=256:raise ValueError('capacity must be 1..256')
        self._directory=directory;self._environment=environment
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
                            if len(args)!=1 or type(args[0]) is not IngressBytes:
                                raise ProvisioningError('ingress requires an IngressBytes frame')
                            # The exact bytes reach the ingress unwrapped from the
                            # carrier; the carrier itself is never a request field.
                            future._finish(value=IngressSession(
                                lease=lease,environment=self._environment).accept(
                                    args[0].payload(),**kwargs))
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
    def submit_ingest(self,frame,*,principal):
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
        return self._submit('ingress','accept',(frame,),{'principal':principal})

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
