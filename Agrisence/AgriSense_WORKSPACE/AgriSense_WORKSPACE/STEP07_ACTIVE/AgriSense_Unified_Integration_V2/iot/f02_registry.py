"""Internal synthetic registry; not a network or authentication API.

Same-process harness code is trusted. Ingestion is absent.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import json
import os
import threading
import uuid

from iot.f01_contracts import _identifier, _resource
from iot.f02_database import ProvisioningError, _now
from iot.f02_managed_database import ManagedSimulation
from iot.f02_schema import MAX_SAFE
from services.pump_simulation import resource_key
from services.vent_contracts import vent_resource_key
from iot.f02_registry_extension import validate_extension


@dataclass(frozen=True)
class SyntheticAdministrator:
    """A trusted in-process harness context, not a credential."""
    actor_ref: str = 'simulation-harness-admin'

    def __post_init__(self):
        if self.actor_ref != 'simulation-harness-admin':
            raise ProvisioningError('unknown simulation administrator')


class Registry:
    """Transactional synthetic registry under a managed simulation lease."""
    def __init__(self, lease: ManagedSimulation, *, administrator: SyntheticAdministrator):
        if type(lease) is not ManagedSimulation or type(administrator) is not SyntheticAdministrator:
            raise ProvisioningError('trusted simulation administrator and lease required')
        if administrator.actor_ref != 'simulation-harness-admin':
            raise ProvisioningError('unknown simulation administrator')
        self._lease = lease
        self._actor = administrator.actor_ref
        self._connection()

    def _connection(self):
        if self._lease._conn is None or self._lease._lock is None or self._lease._pid != os.getpid() or self._lease._thread != threading.get_ident():
            raise ProvisioningError('managed simulation lease required')
        return self._lease._conn

    def _audit(self, c, action, node_id, details):
        from iot.f02_registry_extension import validate_extension
        audit_id = uuid.uuid4().hex
        payload = json.dumps(details, ensure_ascii=True, sort_keys=True, separators=(',',':'))
        if validate_extension(c):
            summary = json.dumps({'payload_id':audit_id},separators=(',',':'))
            c.execute("INSERT INTO iot_registry_audit(audit_id,mode,environment,node_id,action,actor_ref,occurred_at_utc,details_json) VALUES (?, 'simulation', ?, ?, ?, ?, ?, ?)",
                      (audit_id,self._lease._environment,node_id,action,self._actor,_now(),summary))
            c.execute('INSERT INTO f02_registry_audit_payload(audit_id,payload) VALUES (?,?)',(audit_id,payload))
        else:
            c.execute("INSERT INTO iot_registry_audit(audit_id,mode,environment,node_id,action,actor_ref,occurred_at_utc,details_json) VALUES (?, 'simulation', ?, ?, ?, ?, ?, ?)",
                      (audit_id,self._lease._environment,node_id,action,self._actor,_now(),payload))

    def _transaction(self, action, node_id, details, mutation):
        c = self._connection()
        if c.in_transaction:
            raise ProvisioningError('registry requires an unowned transaction')
        try:
            c.execute('BEGIN IMMEDIATE')
            from iot.f02_b23_validation import validate_boundary
            from iot.f02_sessions import validate_replay
            boundary=validate_boundary(c)
            if boundary:validate_replay(c,environment=self._lease._environment)
            if c.execute("SELECT status FROM iot_deployment WHERE mode='simulation' AND environment=?", (self._lease._environment,)).fetchone() != ('active',):
                raise ProvisioningError('deployment not active')
            result = mutation(c)
            audit_details = dict(details)
            if action == 'credential_registered':
                audit_details['credential_version'] = result
            if isinstance(result,dict):
                audit_details.update(result)
            self._audit(c, action, node_id, audit_details)
            if boundary:
                validate_boundary(c,required=True)
                validate_replay(c,environment=self._lease._environment)
            self._lease._commit()
            return result
        except BaseException:
            if c.in_transaction:
                c.rollback()
            raise

    def create_tenant(self, tenant_id: str) -> None:
        _identifier(tenant_id,'tenant_id')
        self._transaction('tenant_created',None,{'tenant_id':tenant_id},
            lambda c: c.execute("INSERT INTO iot_tenant(mode,environment,tenant_id,status) VALUES ('simulation',?,?,'active')",(self._lease._environment,tenant_id)))

    def register_plot(self, tenant_id: str, farm: str, plot: str) -> None:
        _identifier(tenant_id,'tenant_id')
        if not isinstance(farm,str) or not isinstance(plot,str) or not farm or not plot:
            raise ProvisioningError('explicit farm and plot required')
        # Reject aliases rather than silently normalizing ownership.
        key = resource_key(farm,plot)
        _resource('pump',key,require_scope=True)
        parts=json.loads(key[3:])
        if parts != [farm,plot]:
            raise ProvisioningError('scope must already be domain-canonical')
        def mutation(c):
            if c.execute("SELECT status FROM iot_tenant WHERE mode='simulation' AND environment=? AND tenant_id=?",(self._lease._environment,tenant_id)).fetchone()!=('active',):
                raise ProvisioningError('tenant unavailable')
            c.execute("INSERT INTO iot_plot(mode,environment,tenant_id,farm_key,plot_key,status) VALUES ('simulation',?,?,?,?,'active')",(self._lease._environment,tenant_id,farm,plot))
        self._transaction('plot_registered',None,{'tenant_id':tenant_id,'farm':farm,'plot':plot},mutation)

    def enroll_node(self, tenant_id: str, node_id: str, role: str, *, inventory_ref: str | None = None) -> None:
        _identifier(tenant_id,'tenant_id');_identifier(node_id,'node_id')
        if role not in ('main','camera'):
            raise ProvisioningError('invalid node role')
        if inventory_ref is not None:
            _identifier(inventory_ref,'inventory_ref')
        def mutation(c):
            if c.execute("SELECT status FROM iot_tenant WHERE mode='simulation' AND environment=? AND tenant_id=?",(self._lease._environment,tenant_id)).fetchone()!=('active',):
                raise ProvisioningError('tenant unavailable')
            c.execute("INSERT INTO iot_node(mode,environment,node_id,tenant_id,node_role,lifecycle,inventory_ref,created_at_utc) VALUES ('simulation',?,?,?,?,'pending',?,?)",(self._lease._environment,node_id,tenant_id,role,inventory_ref,_now()))
        self._transaction('node_enrolled',node_id,{'tenant_id':tenant_id,'role':role,'new':'pending'},mutation)

    def register_credential(self, node_id: str, principal_ref: str) -> int:
        _identifier(node_id,'node_id');_identifier(principal_ref,'principal_ref')
        def mutation(c):
            node=_node(c,self._lease._environment,node_id)
            if node[2] not in ('pending','active'):
                raise ProvisioningError('node unavailable')
            old=c.execute("SELECT MAX(credential_version) FROM iot_credential_ref WHERE mode='simulation' AND environment=? AND node_id=?",(self._lease._environment,node_id)).fetchone()[0]
            version=1 if old is None else old+1
            if version>MAX_SAFE:raise ProvisioningError('credential version exhausted')
            c.execute("INSERT INTO iot_credential_ref(mode,environment,node_id,credential_version,principal_ref,status,created_at_utc) VALUES ('simulation',?,?,?,?,'pending',?)",(self._lease._environment,node_id,version,principal_ref,_now()))
            return version
        return self._transaction('credential_registered',node_id,{'principal_ref':principal_ref,'new':'pending'},mutation)


    def activate_binding(self, node_id: str, binding: Binding) -> int:
        return _register_binding(self, node_id, binding)

    def revoke_binding(self, node_id: str) -> None:
        _identifier(node_id,'node_id')
        def mutation(c):
            from iot.f02_b23_validation import validate_boundary
            validate_boundary(c,required=True)
            env=self._lease._environment
            _node(c,env,node_id)
            row=c.execute("SELECT binding_revision FROM iot_binding_revision WHERE mode='simulation' AND environment=? AND node_id=? AND status='active'",(env,node_id)).fetchone()
            if row is None:raise ProvisioningError('active binding unavailable')
            _invalidate_sessions(self,c,env,node_id,'binding_revoked')
            c.execute("UPDATE iot_binding_revision SET status='revoked',superseded_at_utc=? WHERE mode='simulation' AND environment=? AND node_id=? AND binding_revision=?",(_now(),env,node_id,row[0]))
            return {'old_revision':row[0],'old':'active','new':'revoked'}
        self._transaction('binding_revoked',node_id,{},mutation)

    def transition_node(self, node_id: str, target: str) -> None:
        _node_transition(self, node_id, target)

    def transition_credential(self, node_id: str, version: int, target: str) -> None:
        _credential_transition(self, node_id, version, target)

    def resolve_principal(self, principal_ref: str, version: int) -> str:
        return _resolve_principal(self, principal_ref, version)

    def transition_capability(self, node_id: str, revision: int, *, kind: str, target: str,
                              channel_id: str | None = None, resource_type: str | None = None,
                              resource_key: str | None = None) -> None:
        _change_capability(self,node_id,revision,kind=kind,target=target,channel_id=channel_id,
                           resource_type=resource_type,resource_key=resource_key)


@dataclass(frozen=True)
class ChannelBinding:
    channel_id: str
    farm: str
    plot: str
    hardware_inventory_ref: str | None = None
    measurement_type: str | None = None
    native_unit: str | None = None
    canonical_unit: str | None = None
    method: str | None = None
    profile_id: str | None = None
    profile_version: str | None = None
    verification_status: str = 'unverified'
    telemetry: bool = False


@dataclass(frozen=True)
class ResourceBinding:
    kind: str
    farm: str
    plot: str
    window: str | None = None
    operation_evidence: bool = False


@dataclass(frozen=True)
class Binding:
    channels: tuple[ChannelBinding, ...] = ()
    resources: tuple[ResourceBinding, ...] = ()
    heartbeat: bool = False
    camera_capture: bool = False


def _optional_text(value, name):
    if value is not None and (not isinstance(value,str) or not value.strip() or len(value)>128 or '\x00' in value or any(ord(ch)<32 for ch in value)):
        raise ProvisioningError('invalid '+name)


def _inventory_ref(value):
    if value is None:return
    _identifier(value,'hardware_inventory_ref')
    if value.startswith('synthetic-'):
        return
    path = Path(__file__).resolve().parents[1] / 'docs/M3/OWNER_HARDWARE_INVENTORY_V2.json'
    try:
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!='8c6f3c2cca60fcd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf':
            raise ProvisioningError('planned hardware inventory fingerprint mismatch')
        inventory=json.loads(raw)
        if value not in {item['id'] for item in inventory['components']}:
            raise ProvisioningError('unknown planned hardware inventory reference')
    except (OSError,ValueError,KeyError,TypeError) as exc:
        raise ProvisioningError('planned hardware inventory unavailable') from exc


def _scope_key(farm, plot, kind='pump', window=None):
    if not isinstance(farm,str) or not isinstance(plot,str) or not farm or not plot:
        raise ProvisioningError('explicit scope required')
    if kind=='pump':
        if window is not None:raise ProvisioningError('pump cannot name window')
        key=resource_key(farm,plot)
    elif kind=='window':
        if window not in ('a','b'):raise ProvisioningError('explicit window a or b required')
        key=vent_resource_key(farm,plot,window)
    else:raise ProvisioningError('unknown resource type')
    _resource(kind,key,require_scope=True)
    parts=json.loads(key.split(':',1)[1])
    if parts[:2]!=[farm,plot]:raise ProvisioningError('scope must already be canonical')
    return key


def _invalidate_sessions(registry, c, env, node, reason):
    from iot.f02_b23_validation import validate_boundary
    row=c.execute("SELECT session_id,boot_id,credential_version,binding_revision FROM iot_session WHERE mode='simulation' AND environment=? AND node_id=? AND state='active'",(env,node)).fetchone()
    if row is None:return
    if not validate_boundary(c):
        raise ProvisioningError('active session requires B2.3 invalidation support')
    c.execute("UPDATE iot_session SET state='revoked',superseded_at_utc=? WHERE mode='simulation' AND environment=? AND node_id=? AND session_id=? AND state='active'",(_now(),env,node,row[0]))
    registry._audit(c,'authority_session_invalidated',node,{'session_id':row[0],'boot_id':row[1],'credential_version':row[2],'binding_revision':row[3],'old':'active','new':'revoked','reason':reason})


def _node(c, env, node):
    row=c.execute("SELECT n.tenant_id,n.node_role,n.lifecycle,t.status FROM iot_node n JOIN iot_tenant t ON (n.mode,n.environment,n.tenant_id)=(t.mode,t.environment,t.tenant_id) WHERE n.mode='simulation' AND n.environment=? AND n.node_id=?",(env,node)).fetchone()
    if row is None or row[3]!='active':raise ProvisioningError('node or tenant unavailable')
    return row


def _extension(c):
    validate_extension(c,required=True)


def _register_binding(self: Registry, node_id: str, binding: Binding) -> int:
    _identifier(node_id,'node_id')
    if not isinstance(binding,Binding) or type(binding.channels) is not tuple or type(binding.resources) is not tuple or len(binding.channels)>256 or len(binding.resources)>256 or type(binding.heartbeat) is not bool or type(binding.camera_capture) is not bool:
        raise ProvisioningError('invalid bounded binding')
    def mutate(c):
        _extension(c);env=self._lease._environment
        tenant,role,state,_=_node(c,env,node_id)
        if state not in ('pending','active'):raise ProvisioningError('node unavailable')
        _invalidate_sessions(self,c,env,node_id,'authority_change')
        if (role=='camera' and (binding.channels or binding.resources)) or (role=='main' and binding.camera_capture):
            raise ProvisioningError('capability incompatible with role')
        old=c.execute("SELECT binding_revision FROM iot_binding_revision WHERE mode='simulation' AND environment=? AND node_id=? AND status='active'",(env,node_id)).fetchone()
        maximum=c.execute("SELECT MAX(binding_revision) FROM iot_binding_revision WHERE mode='simulation' AND environment=? AND node_id=?",(env,node_id)).fetchone()[0]
        revision=1 if maximum is None else maximum+1
        if revision>MAX_SAFE:raise ProvisioningError('binding revision exhausted')
        if old:c.execute("UPDATE iot_binding_revision SET status='superseded',superseded_at_utc=? WHERE mode='simulation' AND environment=? AND node_id=? AND binding_revision=?",(_now(),env,node_id,old[0]))
        c.execute("INSERT INTO iot_binding_revision VALUES ('simulation',?,?,?,?,'active',?,NULL)",(env,node_id,revision,tenant,_now()))
        for ch in binding.channels:
            if type(ch) is not ChannelBinding or type(ch.telemetry) is not bool:raise ProvisioningError('invalid channel')
            _identifier(ch.channel_id,'channel_id')
            for name in ('hardware_inventory_ref','measurement_type','native_unit','canonical_unit','method','profile_id','profile_version'):
                _optional_text(getattr(ch,name),name)
            _inventory_ref(ch.hardware_inventory_ref)
            for name in ('measurement_type','method','profile_id','profile_version'):
                if getattr(ch,name) is not None:_identifier(getattr(ch,name),name)
            for name in ('native_unit','canonical_unit'):
                value=getattr(ch,name)
                if value is not None and (any(x.isspace() for x in value) or any(x in value for x in '\"\'')):
                    raise ProvisioningError('invalid unit reference')
            if (ch.profile_id is None)!=(ch.profile_version is None):raise ProvisioningError('profile identity and version must be paired')
            if ch.verification_status not in ('synthetic','unverified','verified_reference'):raise ProvisioningError('invalid verification status')
            _scope_key(ch.farm,ch.plot)
            if not c.execute("SELECT 1 FROM iot_plot WHERE mode='simulation' AND environment=? AND tenant_id=? AND farm_key=? AND plot_key=? AND status='active'",(env,tenant,ch.farm,ch.plot)).fetchone():
                raise ProvisioningError('plot unavailable')
            if c.execute("SELECT 1 FROM iot_channel WHERE mode='simulation' AND environment=? AND node_id=? AND channel_id=?",(env,node_id,ch.channel_id)).fetchone() is None:
                c.execute("INSERT INTO iot_channel VALUES ('simulation',?,?,?,?)",(env,node_id,ch.channel_id,_now()))
            c.execute("INSERT INTO iot_channel_revision VALUES ('simulation',?,?,?,?,?,?,?,?,?,?,?,?,'enabled')",(env,node_id,revision,ch.channel_id,tenant,ch.farm,ch.plot,ch.measurement_type,ch.native_unit,ch.method,ch.profile_id,ch.verification_status))
            c.execute("INSERT INTO f02_registry_channel_metadata VALUES ('simulation',?,?,?,?,?,?,?,?)",(env,node_id,revision,ch.channel_id,ch.hardware_inventory_ref,ch.canonical_unit,ch.profile_id,ch.profile_version))
            if ch.telemetry:c.execute("INSERT INTO iot_channel_grant VALUES ('simulation',?,?,?,?,'telemetry_channel','active')",(env,node_id,revision,ch.channel_id))
        for res in binding.resources:
            if type(res) is not ResourceBinding or type(res.operation_evidence) is not bool:raise ProvisioningError('invalid resource')
            key=_scope_key(res.farm,res.plot,res.kind,res.window)
            if res.kind!='pump' and res.operation_evidence:raise ProvisioningError('operation evidence requires pump')
            if not c.execute("SELECT 1 FROM iot_plot WHERE mode='simulation' AND environment=? AND tenant_id=? AND farm_key=? AND plot_key=? AND status='active'",(env,tenant,res.farm,res.plot)).fetchone():raise ProvisioningError('plot unavailable')
            c.execute("INSERT INTO iot_resource_binding VALUES ('simulation',?,?,?,?,?,?,?,?,?,'enabled')",(env,node_id,revision,tenant,res.farm,res.plot,res.kind,key,res.window if res.kind=='window' else '-'))
            c.execute("INSERT INTO iot_resource_grant VALUES ('simulation',?,?,?,?,?,?,'active')",(env,node_id,revision,res.kind,key,res.kind+'_resource'))
            if res.operation_evidence:c.execute("INSERT INTO iot_resource_grant VALUES ('simulation',?,?,?,?,?,'operation_evidence_pump','active')",(env,node_id,revision,res.kind,key))
        for kind, enabled in (('heartbeat_node',binding.heartbeat),('camera_capture',binding.camera_capture)):
            if enabled:c.execute("INSERT INTO iot_node_grant VALUES ('simulation',?,?,?,?,'active')",(env,node_id,revision,kind))
        return {'old_revision':old[0] if old else None,'new_revision':revision}
    result=self._transaction('binding_activated',node_id,{},mutate)
    return result['new_revision']



def _node_transition(self: Registry, node_id: str, target: str) -> None:
    _identifier(node_id,'node_id')
    transitions={'pending':{'active','revoked','retired'},'active':{'suspended','revoked','retired'},
                 'suspended':{'active','revoked','retired'},'revoked':{'retired'},'retired':set()}
    if target not in ('active','suspended','revoked','retired'):raise ProvisioningError('invalid node transition')
    def mutate(c):
        env=self._lease._environment;_,_,old,_=_node(c,env,node_id)
        if target not in transitions[old]:raise ProvisioningError('illegal node transition')
        _invalidate_sessions(self,c,env,node_id,'authority_change')
        if target=='active':
            if not c.execute("SELECT 1 FROM iot_credential_ref WHERE mode='simulation' AND environment=? AND node_id=? AND status='active'",(env,node_id)).fetchone():raise ProvisioningError('active credential required')
            if not c.execute("SELECT 1 FROM iot_binding_revision WHERE mode='simulation' AND environment=? AND node_id=? AND status='active'",(env,node_id)).fetchone():raise ProvisioningError('active binding required')
        c.execute("UPDATE iot_node SET lifecycle=? WHERE mode='simulation' AND environment=? AND node_id=?",(target,env,node_id))
        return {'old':old,'new':target}
    self._transaction('node_transition',node_id,{},mutate)


def _credential_transition(self: Registry, node_id: str, version: int, target: str) -> None:
    _identifier(node_id,'node_id')
    if type(version) is not int or not 1<=version<=MAX_SAFE:raise ProvisioningError('invalid credential version')
    transitions={'pending':{'active','revoked'},'active':{'suspended','revoked'},'suspended':{'active','revoked'},'revoked':set()}
    if target not in ('active','suspended','revoked'):raise ProvisioningError('invalid credential transition')
    def mutate(c):
        env=self._lease._environment;_,_,node_state,_=_node(c,env,node_id)
        if node_state not in ('pending','active','suspended'):raise ProvisioningError('node unavailable')
        row=c.execute("SELECT status FROM iot_credential_ref WHERE mode='simulation' AND environment=? AND node_id=? AND credential_version=?",(env,node_id,version)).fetchone()
        if row is None or target not in transitions[row[0]]:raise ProvisioningError('illegal credential transition')
        _invalidate_sessions(self,c,env,node_id,'authority_change')
        c.execute("UPDATE iot_credential_ref SET status=?,revoked_at_utc=? WHERE mode='simulation' AND environment=? AND node_id=? AND credential_version=?",(target,_now() if target=='revoked' else None,env,node_id,version))
        return {'credential_version':version,'old':row[0],'new':target}
    self._transaction('credential_transition',node_id,{},mutate)


def _resolve_principal(self: Registry, principal_ref: str, version: int) -> str:
    _identifier(principal_ref,'principal_ref')
    if type(version) is not int or not 1<=version<=MAX_SAFE:raise ProvisioningError('invalid credential version')
    c=self._connection();env=self._lease._environment
    rows=c.execute("""SELECT cr.node_id FROM iot_credential_ref cr
        JOIN iot_node n ON (n.mode,n.environment,n.node_id)=(cr.mode,cr.environment,cr.node_id)
        JOIN iot_tenant t ON (t.mode,t.environment,t.tenant_id)=(n.mode,n.environment,n.tenant_id)
        JOIN iot_deployment d ON (d.mode,d.environment)=(n.mode,n.environment)
        WHERE cr.mode='simulation' AND cr.environment=? AND cr.principal_ref=? AND cr.credential_version=?
        AND cr.status='active' AND n.lifecycle='active' AND t.status='active' AND d.status='active'""",(env,principal_ref,version)).fetchall()
    if len(rows)!=1:raise ProvisioningError('principal unavailable')
    return rows[0][0]


def _change_capability(self: Registry, node_id: str, revision: int, *, kind: str, target: str, channel_id: str | None=None, resource_type: str | None=None, resource_key: str | None=None) -> None:
    _identifier(node_id,'node_id')
    if type(revision) is not int or not 0<=revision<=MAX_SAFE:raise ProvisioningError('invalid revision')
    # Only explicit terminal grant revocation or explicit binding suspension.
    specs={
      ('channel_grant','revoked'):('iot_channel_grant','status','channel_id=? AND grant_kind=\'telemetry_channel\''),
      ('node_grant','revoked'):('iot_node_grant','status','grant_kind=?'),
      ('resource_grant','revoked'):('iot_resource_grant','status','resource_type=? AND resource_key=? AND grant_kind=?'),
      ('channel','suspended'):('iot_channel_revision','status','channel_id=?'),
      ('resource','suspended'):('iot_resource_binding','status','resource_type=? AND resource_key=?'),
    }
    # node/resource grant kind is supplied in channel_id for a compact internal API.
    if (kind,target) not in specs:raise ProvisioningError('invalid capability transition')
    if kind in ('channel','channel_grant'):_identifier(channel_id,'channel_id'); extra=(channel_id,)
    elif kind=='node_grant':
        if channel_id not in ('heartbeat_node','camera_capture'):raise ProvisioningError('invalid node grant')
        extra=(channel_id,)
    else:
        if resource_type not in ('pump','window') or not isinstance(resource_key,str):raise ProvisioningError('invalid resource')
        _resource(resource_type,resource_key,require_scope=True)
        if kind=='resource_grant':
            allowed=('pump_resource','operation_evidence_pump') if resource_type=='pump' else ('window_resource',)
            if channel_id not in allowed:raise ProvisioningError('invalid resource grant')
            extra=(resource_type,resource_key,channel_id)
        else:extra=(resource_type,resource_key)
    table,column,predicate=specs[(kind,target)]
    def mutate(c):
        env=self._lease._environment;_,_,state,_=_node(c,env,node_id)
        if state not in ('active','pending'):raise ProvisioningError('node unavailable')
        _invalidate_sessions(self,c,env,node_id,'authority_change')
        if not c.execute("SELECT 1 FROM iot_binding_revision WHERE mode='simulation' AND environment=? AND node_id=? AND binding_revision=? AND status='active'",(env,node_id,revision)).fetchone():raise ProvisioningError('binding unavailable')
        sql=f"SELECT {column} FROM {table} WHERE mode='simulation' AND environment=? AND node_id=? AND binding_revision=? AND {predicate}"
        old=c.execute(sql,(env,node_id,revision,*extra)).fetchone()
        expected='active' if target=='revoked' else 'enabled'
        if old is None or old[0]!=expected:raise ProvisioningError('capability unavailable')
        c.execute(f"UPDATE {table} SET {column}=? WHERE mode='simulation' AND environment=? AND node_id=? AND binding_revision=? AND {predicate}",(target,env,node_id,revision,*extra))
        return {'revision':revision,'kind':kind,'identity':list(extra),'old':old[0],'new':target}
    self._transaction('capability_transition',node_id,{},mutate)
