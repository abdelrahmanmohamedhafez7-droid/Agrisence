"""Reproduce Central's C1 finding against PRISTINE CP01.

Scenario: node 'n' holds the command, its legitimate principal is 'principal'.
Node 'n2' has a DIFFERENT, genuinely enrolled principal 'impostor' with an active
credential. The impostor forges an ACK that names node 'n' (the legitimate node) and
carries the correct issued-wire digest -- everything F03 can check about the *message*
is valid. The only thing wrong is who sent it.

Pristine CP01 admits this. That is the finding.
"""
import os, sys, json, tempfile, pathlib
from datetime import datetime, timezone
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.join(os.getcwd(), 'tests'))

import rfc8785, hashlib
import iot.f03_schema as f03_schema
from iot import f01_contracts as F01
from iot import f03_connected as connected
import iot.f03_ledger as ledger
from iot.f03_contracts import (CommandSubmission, DeviceIdentity, FixtureAuthorization,
                               LedgerScope, OperationIdentity, ResourceIdentity,
                               command_resource_key)
from iot.f04_gateway import Gateway
from iot.f04_principal import simulated_context
from iot.f04_transport import SimulationTransport, TransportDelivery
from iot.f02_database import create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal
from tests import f04_test_support as S

ENV, NODE, NODE2, TENANT, FARM, PLOT = 'sim', 'n', 'n2', 't', 'farm', 'plot'
NOW = '2026-12-06T00:00:00Z'
LEGIT, IMPOSTOR = 'principal', 'impostor'
CLK = lambda: datetime(2026, 12, 6, tzinfo=timezone.utc)

root = pathlib.Path(tempfile.mkdtemp(prefix='c1repro-', dir='/tmp/a3-tmp'))
f02 = root / 'f02'; f02.mkdir(mode=0o700)
fd = os.open(f02 / '.f02-b1-startup.lock', os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600); os.close(fd)
create_new(f02, environment=ENV)
with ManagedSimulation(f02, environment=ENV) as lease:
    lease.install_registry_extension(); lease.install_b23_boundary()
    r = Registry(lease, administrator=SyntheticAdministrator())
    r.create_tenant(TENANT); r.register_plot(TENANT, FARM, PLOT)
    r.enroll_node(TENANT, NODE, 'main'); r.register_credential(NODE, LEGIT)
    r.transition_credential(NODE, 1, 'active'); r.activate_binding(NODE, S.default_binding())
    r.transition_node(NODE, 'active')
    r.enroll_node(TENANT, NODE2, 'main'); r.register_credential(NODE2, IMPOSTOR)
    r.transition_credential(NODE2, 1, 'active'); r.activate_binding(NODE2, S.default_binding())
    r.transition_node(NODE2, 'active')
with ManagedSimulation(f02, environment=ENV) as lease:
    Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
        SyntheticPrincipal(ENV, LEGIT, 1), 'b1', 's1', authorization=SyntheticAdministrator())
# proof the impostor genuinely cannot act as node n in F02
from iot.f02_database import ProvisioningError
impostor_n_authority = None
try:
    with ManagedSimulation(f02, environment=ENV) as lease:
        Registry(lease, administrator=SyntheticAdministrator())
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).authorize_session(
            SyntheticPrincipal(ENV, IMPOSTOR, 1), 's1', claimed_node=NODE)
    impostor_n_authority = 'ADMITTED'
except ProvisioningError as exc:
    impostor_n_authority = f'REFUSED: {exc}'

f03root = root / 'f03'; f03root.mkdir(mode=0o700)
f03_schema.provision(f03root, installed_at_utc=NOW, environment=ENV).close()
conn = f03_schema.admit_owned(f03_schema.assign(f03root, environment=ENV))
connected.record_current_authority(conn, connected.CurrentAuthority(
    node_id=NODE, device_id='dev-1', boot_id='b1', session_id='s1', credential_id='cred-1',
    binding_revision=1, authority_revision=1, effective_at_utc=NOW))
sc = LedgerScope(mode='simulation', environment=ENV, tenant_id=TENANT, farm=FARM, plot=PLOT)
sub = CommandSubmission(
    scope=sc, request_id='req-c1', device=DeviceIdentity(node_id=NODE, device_id='dev-1'),
    resource=ResourceIdentity(resource_type='pump', farm=FARM, plot=PLOT, window=None,
                              resource_key=command_resource_key(resource_type='pump',
                                                                farm=FARM, plot=PLOT)),
    operation=OperationIdentity('op-1', 1), intent='pump_run',
    parameters={'authorized_runtime_s': round(150.0/105.0*60.0, 1)},
    expires_at_utc='2026-12-06T01:00:00Z',
    authorization=FixtureAuthorization(kind='simulation_fixture', reference='fx-1'))
res = ledger.submit(conn, sub, now_utc=NOW)
cmd = ledger.get_command(conn, res.command.command_id)
wire_out = connected.build_connected_command(
    command=cmd, command_boot_id='b1', session_id='s1', sequence=1,
    event_id=f'ev-out-{cmd.command_id}', binding_revision=1,
    mode='simulation', environment=ENV, sent_at_utc=NOW)
wire_sha = connected.bind_issued_wire(conn, command_id=cmd.command_id,
                                      frame=wire_out, now_utc=NOW)

def make_ack(node_id, event):
    content = {'protocol_version': F01.PROTOCOL_VERSION_V3, 'mode': 'simulation',
               'environment': ENV, 'node_id': node_id, 'boot_id': 'b1', 'direction': 'up',
               'stream': 'ack', 'sequence': 7, 'event_id': event, 'kind': 'ack',
               'binding_revision': 1, 'sent_at': NOW,
               'body': {'command_id': cmd.command_id, 'command_sha256': wire_sha,
                        'status': 'received'}}
    w = {'session_id': 's1', 'content': content,
         'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest()}
    return json.dumps(w, separators=(',', ':')).encode()

def admit(ack_bytes, principal_ref, cred_version, kind='ack', topic='agrisense/up/n',
          executor=None):
    t = SimulationTransport(environment=ENV)
    # ``executor`` is the REAL F02 executor when supplied; None exercises only the
    # no-authority-available refusal.
    gw = Gateway(executor=executor, environment=ENV, transport=t, clock=CLK,
                 ledger_conn=conn, enforce_preflight=False,
                 node_topics={'up': 'agrisense/up/{node_id}'})
    d = TransportDelivery(raw_payload=ack_bytes,
                          principal_context=simulated_context(principal_ref=principal_ref,
                                                              credential_version=cred_version),
                          observed_topic=topic, delivered_at_utc=NOW, delivery_kind=kind)
    return gw.admit_receipt(d, source_id=f'src-{principal_ref}')

# Drive the REAL F02 boundary. A FRESH store is built for this phase: the earlier
# authorize_session probes legitimately left ownership records that a subsequent
# ManagedSimulation refuses to adopt, and repairing that would be the wrong move.
import iot.f02_b23_executor as execmod
fresh = root / 'f02-exec'; fresh.mkdir(mode=0o700)
fd2 = os.open(fresh / '.f02-b1-startup.lock', os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
os.close(fd2)
create_new(fresh, environment=ENV)
with ManagedSimulation(fresh, environment=ENV) as lease:
    lease.install_registry_extension(); lease.install_b23_boundary()
    r2 = Registry(lease, administrator=SyntheticAdministrator())
    r2.create_tenant(TENANT); r2.register_plot(TENANT, FARM, PLOT)
    r2.enroll_node(TENANT, NODE, 'main'); r2.register_credential(NODE, LEGIT)
    r2.transition_credential(NODE, 1, 'active'); r2.activate_binding(NODE, S.default_binding())
    r2.transition_node(NODE, 'active')
    r2.enroll_node(TENANT, NODE2, 'main'); r2.register_credential(NODE2, IMPOSTOR)
    r2.transition_credential(NODE2, 1, 'active'); r2.activate_binding(NODE2, S.default_binding())
    r2.transition_node(NODE2, 'active')
with ManagedSimulation(fresh, environment=ENV) as lease:
    Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
        SyntheticPrincipal(ENV, LEGIT, 1), 'b1', 's1', authorization=SyntheticAdministrator())

before = conn.execute('SELECT count(*) FROM f03_operation_inbox').fetchone()[0]
ex = execmod.SimulationExecutor(fresh, environment=ENV, capacity=4)
with ex:
    bad = admit(make_ack(NODE, 'ev-ack-forge'), IMPOSTOR, 1, executor=ex)
    mid = conn.execute('SELECT count(*) FROM f03_operation_inbox').fetchone()[0]
    ok = admit(make_ack(NODE, 'ev-ack-legit'), LEGIT, 1, executor=ex)
after = conn.execute('SELECT count(*) FROM f03_operation_inbox').fetchone()[0]
inbox_row = conn.execute('SELECT command_id, kind, applied, payload_json '
                         'FROM f03_operation_inbox').fetchall()
report_extra = {'inbox_after_impostor': mid}

print(json.dumps({
    **report_extra,
    'impostor_f02_authority_for_node_n': impostor_n_authority,
    'C1_P_correct_principal': {k: ok.get(k) for k in ('outcome', 'stage', 'reason')},
    'C1_N1_foreign_principal': {k: bad.get(k) for k in ('outcome', 'stage', 'reason', 'detail')},
    'receipts_before': before, 'receipts_after': after,
    'durable_inbox_rows': [list(r) for r in inbox_row],
    'IMPOSTOR_FIRST_created_durable_row': mid > before,
    'FINDING_CONFIRMED': bad.get('outcome') == 'acknowledged',
}, indent=2))
conn.close()
