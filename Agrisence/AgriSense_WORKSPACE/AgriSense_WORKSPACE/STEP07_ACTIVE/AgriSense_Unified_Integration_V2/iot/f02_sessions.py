"""Internal B2.3 synthetic boot/session primitives; no ingestion or real auth.

These transaction-owned operations are a partial implementation: managed
admission, extension semantic validation and concurrent submission integration
must be completed before this is an authorized runtime.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import uuid

from iot.f01_contracts import Deployment, _identifier
from iot.f02_database import ProvisioningError, _now
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.f02_registry_extension import validate_extension
from iot.f02_schema import MAX_SAFE


@dataclass(frozen=True)
class SyntheticPrincipal:
    """Trusted harness reference only; not a password, token or device claim."""
    environment: str
    principal_ref: str
    credential_version: int

    def __post_init__(self):
        Deployment('simulation', self.environment)
        _identifier(self.principal_ref, 'principal_ref')
        if type(self.credential_version) is not int or not 1 <= self.credential_version <= MAX_SAFE:
            raise ProvisioningError('invalid credential version')


@dataclass(frozen=True)
class ReplayState:
    node_id: str
    boot_id: str
    telemetry: int | None
    heartbeat: int | None

    @property
    def exhausted_streams(self) -> tuple[str, ...]:
        return tuple(s for s in ('telemetry','heartbeat') if getattr(self,s)==MAX_SAFE)


def validate_replay(c, *, environment: str) -> None:
    """Validate every boot and cursor and every active session, without repair."""
    boots=c.execute("SELECT node_id,boot_id,state,cursor_manifest_version FROM iot_boot WHERE mode='simulation' AND environment=?",(environment,)).fetchall()
    for node,boot,state,manifest in boots:
        if manifest!=1:raise ProvisioningError('unsupported cursor manifest')
        rows=c.execute("SELECT stream,last_sequence FROM iot_stream_cursor WHERE mode='simulation' AND environment=? AND node_id=? AND boot_id=?",(environment,node,boot)).fetchall()
        if len(rows)!=2 or {r[0] for r in rows}!={'telemetry','heartbeat'}:
            raise ProvisioningError('missing or inconsistent boot cursor manifest')
        for stream,last in rows:
            if last is not None and (type(last) is not int or not 0<=last<=MAX_SAFE):
                raise ProvisioningError('invalid sequence cursor')
            maximum=c.execute("SELECT max(sequence) FROM iot_event WHERE mode='simulation' AND environment=? AND node_id=? AND boot_id=? AND stream=?",(environment,node,boot,stream)).fetchone()[0]
            if maximum != last:raise ProvisioningError('cursor and accepted history disagree')
    sessions=c.execute("""SELECT s.node_id,s.boot_id,s.credential_version,s.binding_revision,
          b.state, cr.status, br.status,n.lifecycle,t.status,d.status
        FROM iot_session s
        LEFT JOIN iot_boot b ON (s.mode,s.environment,s.node_id,s.boot_id)=(b.mode,b.environment,b.node_id,b.boot_id)
        LEFT JOIN iot_credential_ref cr ON (s.mode,s.environment,s.node_id,s.credential_version)=(cr.mode,cr.environment,cr.node_id,cr.credential_version)
        LEFT JOIN iot_binding_revision br ON (s.mode,s.environment,s.node_id,s.binding_revision)=(br.mode,br.environment,br.node_id,br.binding_revision)
        LEFT JOIN iot_node n ON (s.mode,s.environment,s.node_id)=(n.mode,n.environment,n.node_id)
        LEFT JOIN iot_tenant t ON (n.mode,n.environment,n.tenant_id)=(t.mode,t.environment,t.tenant_id)
        LEFT JOIN iot_deployment d ON (s.mode,s.environment)=(d.mode,d.environment)
        WHERE s.mode='simulation' AND s.environment=? AND s.state='active'""",(environment,)).fetchall()
    for row in sessions:
        if tuple(row[4:]) != ('active','active','active','active','active','active'):
            raise ProvisioningError('active session authority is inconsistent')


@dataclass(frozen=True)
class SessionAuthority:
    node_id: str
    boot_id: str
    session_id: str
    credential_version: int
    binding_revision: int
    replay: ReplayState


class Sessions:
    """Synchronous owner-thread lifecycle operations using a managed registry."""
    def __init__(self, registry: Registry):
        if type(registry) is not Registry:raise ProvisioningError('managed registry required')
        self._registry=registry
        c=registry._connection();validate_extension(c,required=True)
        from iot.f02_b23_validation import validate_boundary
        validate_boundary(c,required=True)
        validate_replay(c,environment=registry._lease._environment)

    def _authority(self,c,principal,claimed_node):
        if type(principal) is not SyntheticPrincipal or principal.environment!=self._registry._lease._environment:
            raise ProvisioningError('synthetic authority unavailable')
        rows=c.execute("""SELECT cr.node_id, br.binding_revision FROM iot_credential_ref cr
          JOIN iot_node n ON (n.mode,n.environment,n.node_id)=(cr.mode,cr.environment,cr.node_id)
          JOIN iot_tenant t ON (t.mode,t.environment,t.tenant_id)=(n.mode,n.environment,n.tenant_id)
          JOIN iot_deployment d ON (d.mode,d.environment)=(n.mode,n.environment)
          JOIN iot_binding_revision br ON (br.mode,br.environment,br.node_id)=(n.mode,n.environment,n.node_id)
          WHERE cr.mode='simulation' AND cr.environment=? AND cr.principal_ref=? AND cr.credential_version=?
          AND cr.status='active' AND n.lifecycle='active' AND t.status='active' AND d.status='active' AND br.status='active'""",(principal.environment,principal.principal_ref,principal.credential_version)).fetchall()
        if len(rows)!=1 or (claimed_node is not None and claimed_node!=rows[0][0]):
            raise ProvisioningError('synthetic authority unavailable')
        return rows[0]

    def _audit(self,c,principal,node,action,details):
        audit_id=uuid.uuid4().hex
        summary=json.dumps({'payload_id':audit_id},separators=(',',':'))
        payload=json.dumps(details,ensure_ascii=True,sort_keys=True,separators=(',',':'))
        c.execute("INSERT INTO iot_registry_audit(audit_id,mode,environment,node_id,action,actor_ref,occurred_at_utc,details_json) VALUES (?,'simulation',?,?,?,?,?,?)",(audit_id,principal.environment,node,action,'synthetic-principal:'+principal.principal_ref,_now(),summary))
        c.execute('INSERT INTO f02_registry_audit_payload VALUES (?,?)',(audit_id,payload))

    def _operate(self,principal,claimed_node,action,work):
        c=self._registry._connection()
        if c.in_transaction:raise ProvisioningError('transaction ownership required')
        try:
            c.execute('BEGIN IMMEDIATE');validate_extension(c,required=True)
            from iot.f02_b23_validation import validate_boundary
            validate_boundary(c,required=True)
            validate_replay(c,environment=self._registry._lease._environment)
            node,revision=self._authority(c,principal,claimed_node)
            result=work(c,node,revision)
            self._audit(c,principal,node,action,result)
            validate_boundary(c,required=True)
            validate_replay(c,environment=principal.environment)
            self._registry._lease._commit()
            return result
        except BaseException:
            if c.in_transaction:self._registry._lease._rollback()
            raise

    @staticmethod
    def _fault(stage, selected):
        if stage==selected:raise RuntimeError('synthetic session fault: '+stage)

    def start_boot(self,principal: SyntheticPrincipal,boot_id: str,session_id: str,*,authorization: SyntheticAdministrator,new_boot: bool=False,claimed_node: str | None=None,_fail_at: str | None=None):
        _identifier(boot_id,'boot_id');_identifier(session_id,'session_id')
        if type(authorization) is not SyntheticAdministrator or authorization.actor_ref!='simulation-harness-admin' or type(new_boot) is not bool:
            raise ProvisioningError('trusted administrator boot authorization required')
        def work(c,node,revision):
            env=principal.environment; now=_now()
            old=c.execute("SELECT boot_id FROM iot_boot WHERE mode='simulation' AND environment=? AND node_id=? AND state='active'",(env,node)).fetchone()
            prior=c.execute("SELECT 1 FROM iot_boot WHERE mode='simulation' AND environment=? AND node_id=? AND boot_id=?",(env,node,boot_id)).fetchone()
            if prior:raise ProvisioningError('boot identity already used')
            if bool(old) != new_boot:raise ProvisioningError('initial/new boot authorization mismatch')
            if old:
                c.execute("UPDATE iot_session SET state='superseded',superseded_at_utc=? WHERE mode='simulation' AND environment=? AND node_id=? AND state='active'",(now,env,node))
                self._fault('after_session_supersession',_fail_at)
                c.execute("UPDATE iot_boot SET state='superseded',superseded_at_utc=? WHERE mode='simulation' AND environment=? AND node_id=? AND boot_id=? AND state='active'",(now,env,node,old[0]))
            elif c.execute("SELECT 1 FROM iot_boot WHERE mode='simulation' AND environment=? AND node_id=?",(env,node)).fetchone():
                raise ProvisioningError('no active boot; supervised recovery required')
            c.execute("INSERT INTO iot_boot VALUES ('simulation',?,?,?,'active',?,NULL,1)",(env,node,boot_id,now))
            self._fault('after_boot',_fail_at)
            for stream in ('telemetry','heartbeat'):
                c.execute("INSERT INTO iot_stream_cursor VALUES ('simulation',?,?,?,?,NULL,?)",(env,node,boot_id,stream,now))
                self._fault('cursor:'+stream,_fail_at)
            self._fault('before_session',_fail_at)
            c.execute("INSERT INTO iot_session VALUES ('simulation',?,?,?,?,?,?,'active',?,NULL)",(env,node,session_id,boot_id,principal.credential_version,revision,now))
            return {'node_id':node,'old_boot':old[0] if old else None,'new_boot':boot_id,'new_session':session_id,'credential_version':principal.credential_version,'binding_revision':revision,'authorized_by':authorization.actor_ref}
        return self._operate(principal,claimed_node,'boot_started',work)

    def reconnect(self,principal: SyntheticPrincipal,boot_id: str,session_id: str,*,claimed_node: str | None=None,_fail_at: str | None=None):
        _identifier(boot_id,'boot_id');_identifier(session_id,'session_id')
        def work(c,node,revision):
            env=principal.environment;now=_now()
            if not c.execute("SELECT 1 FROM iot_boot WHERE mode='simulation' AND environment=? AND node_id=? AND boot_id=? AND state='active'",(env,node,boot_id)).fetchone():raise ProvisioningError('boot not active')
            old=c.execute("SELECT session_id FROM iot_session WHERE mode='simulation' AND environment=? AND node_id=? AND state='active'",(env,node)).fetchone()
            if old:c.execute("UPDATE iot_session SET state='superseded',superseded_at_utc=? WHERE mode='simulation' AND environment=? AND node_id=? AND state='active'",(now,env,node))
            self._fault('after_session_supersession',_fail_at);self._fault('before_session',_fail_at)
            c.execute("INSERT INTO iot_session VALUES ('simulation',?,?,?,?,?,?,'active',?,NULL)",(env,node,session_id,boot_id,principal.credential_version,revision,now))
            return {'node_id':node,'boot_id':boot_id,'old_session':old[0] if old else None,'new_session':session_id,'credential_version':principal.credential_version,'binding_revision':revision}
        return self._operate(principal,claimed_node,'session_reconnected',work)

    def revoke_session(self,principal: SyntheticPrincipal,session_id: str,*,claimed_node: str | None=None):
        _identifier(session_id,'session_id')
        def work(c,node,revision):
            cur=c.execute("UPDATE iot_session SET state='revoked',superseded_at_utc=? WHERE mode='simulation' AND environment=? AND node_id=? AND session_id=? AND credential_version=? AND binding_revision=? AND state='active'",(_now(),principal.environment,node,session_id,principal.credential_version,revision))
            if cur.rowcount!=1:raise ProvisioningError('session authority unavailable')
            return {'node_id':node,'session_id':session_id,'old':'active','new':'revoked','credential_version':principal.credential_version,'binding_revision':revision}
        self._operate(principal,claimed_node,'session_revoked',work)

    def authorize_session(self,principal: SyntheticPrincipal,session_id: str,*,claimed_node: str | None=None) -> SessionAuthority:
        """Read a current authority snapshot; B4 must recheck it in its write transaction."""
        _identifier(session_id,'session_id');c=self._registry._connection()
        if c.in_transaction:raise ProvisioningError('transaction ownership required')
        try:
            c.execute('BEGIN')
            from iot.f02_b23_validation import validate_boundary
            validate_boundary(c,required=True);validate_replay(c,environment=self._registry._lease._environment)
            node,revision=self._authority(c,principal,claimed_node)
            row=c.execute("SELECT boot_id,credential_version,binding_revision FROM iot_session WHERE mode='simulation' AND environment=? AND node_id=? AND session_id=? AND state='active'",(principal.environment,node,session_id)).fetchone()
            if row is None or row[1]!=principal.credential_version or row[2]!=revision:
                raise ProvisioningError('session authority unavailable')
            values=dict(c.execute("SELECT stream,last_sequence FROM iot_stream_cursor WHERE mode='simulation' AND environment=? AND node_id=? AND boot_id=?",(principal.environment,node,row[0])).fetchall())
            self._registry._lease._commit()
            return SessionAuthority(node,row[0],session_id,row[1],row[2],ReplayState(node,row[0],values['telemetry'],values['heartbeat']))
        except BaseException:
            if c.in_transaction:self._registry._lease._rollback()
            raise

    def replay_state(self,principal: SyntheticPrincipal,boot_id: str,*,claimed_node: str | None=None) -> ReplayState:
        _identifier(boot_id,'boot_id');c=self._registry._connection()
        if c.in_transaction:raise ProvisioningError('transaction ownership required')
        try:
            c.execute('BEGIN');validate_extension(c,required=True)
            from iot.f02_b23_validation import validate_boundary
            validate_boundary(c,required=True)
            validate_replay(c,environment=self._registry._lease._environment)
            node,_=self._authority(c,principal,claimed_node)
            rows=c.execute("SELECT stream,last_sequence FROM iot_stream_cursor WHERE mode='simulation' AND environment=? AND node_id=? AND boot_id=?",(principal.environment,node,boot_id)).fetchall()
            if len(rows)!=2:raise ProvisioningError('boot unavailable')
            values=dict(rows);self._registry._lease._commit()
            return ReplayState(node,boot_id,values['telemetry'],values['heartbeat'])
        except BaseException:
            if c.in_transaction:self._registry._lease._rollback()
            raise
