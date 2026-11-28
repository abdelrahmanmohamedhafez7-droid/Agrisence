"""Partial internal synthetic registry; NOT an ingestion or authentication API.

Only the operations implemented here are supported. In particular this module
cannot activate nodes or establish sessions and does not make B2 complete.
Same-process code is trusted; these objects do not authenticate real principals.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
import uuid

from iot.f01_contracts import _identifier, _resource
from iot.f02_database import ProvisioningError, _now
from iot.f02_managed_database import ManagedSimulation
from iot.f02_schema import MAX_SAFE
from services.pump_simulation import resource_key


@dataclass(frozen=True)
class SyntheticAdministrator:
    """A trusted in-process harness context, not a credential."""
    actor_ref: str = 'simulation-harness-admin'

    def __post_init__(self):
        if self.actor_ref != 'simulation-harness-admin':
            raise ProvisioningError('unknown simulation administrator')


class Registry:
    """Narrow transactional registry subset under a managed simulation lease."""
    def __init__(self, lease: ManagedSimulation, *, administrator: SyntheticAdministrator):
        if type(lease) is not ManagedSimulation or type(administrator) is not SyntheticAdministrator:
            raise ProvisioningError('trusted simulation administrator and lease required')
        if administrator.actor_ref != 'simulation-harness-admin':
            raise ProvisioningError('unknown simulation administrator')
        self._lease = lease
        self._actor = administrator.actor_ref
        self._connection()

    def _connection(self):
        if self._lease._conn is None or self._lease._lock is None or self._lease._pid != os.getpid():
            raise ProvisioningError('managed simulation lease required')
        return self._lease._conn

    def _audit(self, c, action, node_id, details):
        c.execute("INSERT INTO iot_registry_audit(audit_id,mode,environment,node_id,action,actor_ref,occurred_at_utc,details_json) VALUES (?, 'simulation', ?, ?, ?, ?, ?, ?)",
                  (uuid.uuid4().hex, self._lease._environment, node_id, action, self._actor, _now(),
                   json.dumps(details, ensure_ascii=True, sort_keys=True, separators=(',',':'))))

    def _transaction(self, action, node_id, details, mutation):
        c = self._connection()
        if c.in_transaction:
            raise ProvisioningError('registry requires an unowned transaction')
        try:
            c.execute('BEGIN IMMEDIATE')
            if c.execute("SELECT status FROM iot_deployment WHERE mode='simulation' AND environment=?", (self._lease._environment,)).fetchone() != ('active',):
                raise ProvisioningError('deployment not active')
            result = mutation(c)
            audit_details = dict(details)
            if action == 'credential_registered':
                audit_details['credential_version'] = result
            self._audit(c, action, node_id, audit_details)
            c.commit()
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
            node=c.execute("SELECT lifecycle FROM iot_node WHERE mode='simulation' AND environment=? AND node_id=?",(self._lease._environment,node_id)).fetchone()
            if node is None or node[0] not in ('pending','active'):
                raise ProvisioningError('node unavailable')
            old=c.execute("SELECT MAX(credential_version) FROM iot_credential_ref WHERE mode='simulation' AND environment=? AND node_id=?",(self._lease._environment,node_id)).fetchone()[0]
            version=1 if old is None else old+1
            if version>MAX_SAFE:raise ProvisioningError('credential version exhausted')
            c.execute("INSERT INTO iot_credential_ref(mode,environment,node_id,credential_version,principal_ref,status,created_at_utc) VALUES ('simulation',?,?,?,?,'pending',?)",(self._lease._environment,node_id,version,principal_ref,_now()))
            return version
        return self._transaction('credential_registered',node_id,{'principal_ref':principal_ref,'new':'pending'},mutation)
