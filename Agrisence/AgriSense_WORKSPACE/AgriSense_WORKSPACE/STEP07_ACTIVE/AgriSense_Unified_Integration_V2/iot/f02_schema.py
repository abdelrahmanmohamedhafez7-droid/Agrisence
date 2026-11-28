"""F02 v1 SQL schema for isolated, synthetic SQLite testing only.

This module never opens a path and is not a provisioning, migration or ingress
service. All connections used by callers must have foreign keys enabled.
Runtime authority, canonical resource resolution, lifecycle and replay checks
remain the responsibility of later reviewed transactional code.
"""
from __future__ import annotations

import sqlite3
import re
from datetime import datetime

MAX_SAFE = 9007199254740991


class SchemaError(ValueError):
    """The schema, transaction state or connection is not acceptable."""


# Explicit NOT NULL on every required key: SQLite's ordinary rowid-table
# composite primary keys otherwise admit NULL. TEXT defaults to BINARY collation.
def text(name: str) -> str:
    if name in {'farm_key', 'plot_key'}:
        # F01 permits up to 4096 characters in the serialized resource key.
        # SQLite length(TEXT) stops at NUL; use a generous UTF-8 byte bound.
        return f"{name} TEXT NOT NULL CHECK(typeof({name})='text' AND length(CAST({name} AS BLOB)) BETWEEN 1 AND 16384)"
    if name == 'resource_key':
        return f"{name} TEXT NOT NULL CHECK(typeof({name})='text' AND instr({name},char(0))=0 AND length({name}) BETWEEN 1 AND 4096)"
    if name in {'environment', 'node_id', 'boot_id', 'session_id', 'channel_id', 'event_id'}:
        return (f"{name} TEXT NOT NULL CHECK(typeof({name})='text' AND length({name}) BETWEEN 1 AND 128 "
                f"AND instr({name},char(0))=0 AND substr({name},1,1) GLOB '[A-Za-z0-9]' "
                f"AND {name} NOT GLOB '*[^A-Za-z0-9._~-]*')")
    return f"{name} TEXT NOT NULL CHECK(typeof({name})='text' AND length({name}) BETWEEN 1 AND 512 AND instr({name},char(0))=0)"


def number(name: str, minimum: int = 0) -> str:
    return f"{name} INTEGER NOT NULL CHECK(typeof({name})='integer' AND {name} BETWEEN {minimum} AND {MAX_SAFE})"


def opt_number(name: str) -> str:
    return f"{name} INTEGER CHECK({name} IS NULL OR (typeof({name})='integer' AND {name} BETWEEN 0 AND {MAX_SAFE}))"


def enum(name: str, values: str) -> str:
    return f"{name} TEXT NOT NULL CHECK({name} IN ({values}))"


D = [text('mode'), text('environment')]
N = D + [text('node_id')]
B = N + [text('boot_id')]
R = N + [number('binding_revision')]
EVENT_KEY = B + [enum('stream', "'telemetry','heartbeat'"), number('sequence')]
STATUS = "'active','suspended'"
MODE_ENV = 'mode, environment'
NODE = MODE_ENV + ', node_id'
BOOT = NODE + ', boot_id'
REV = NODE + ', binding_revision'
CURSOR = BOOT + ', stream'
EV = CURSOR + ', sequence'
PLOT = MODE_ENV + ', tenant_id, farm_key, plot_key'


def table(name: str, fields: list[str], constraints: list[str]) -> str:
    return f"CREATE TABLE {name} (\n  " + ',\n  '.join(fields + constraints) + '\n)'


def fk(fields: str, parent: str, parent_fields: str | None = None) -> str:
    return f"FOREIGN KEY ({fields}) REFERENCES {parent} ({parent_fields or fields}) ON UPDATE RESTRICT ON DELETE RESTRICT"


def pk(fields: str) -> str:
    return f'PRIMARY KEY ({fields})'


TABLES: dict[str, str] = {}
TABLES['iot_schema_meta'] = table('iot_schema_meta', [
    "component TEXT NOT NULL CHECK(component='f02_iot')",
    "version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version=1)", text('migrated_at_utc')], [pk('component')])
TABLES['iot_deployment'] = table('iot_deployment', D + [enum('status', STATUS), text('created_at_utc')], [
    pk(MODE_ENV), 'UNIQUE (mode)', "CHECK(mode='simulation')"])
TABLES['iot_tenant'] = table('iot_tenant', D + [text('tenant_id'), enum('status', STATUS)], [
    pk(MODE_ENV + ', tenant_id'), fk(MODE_ENV,'iot_deployment')])
TABLES['iot_plot'] = table('iot_plot', D + [text('tenant_id'), text('farm_key'), text('plot_key'), enum('status', STATUS)], [
    pk(PLOT), 'UNIQUE (mode, environment, farm_key, plot_key)', fk(MODE_ENV+', tenant_id','iot_tenant')])
TABLES['iot_node'] = table('iot_node', N + [text('tenant_id'), enum('node_role', "'main','camera'"),
    enum('lifecycle', "'pending','active','suspended','revoked','retired'"), 'inventory_ref TEXT', text('created_at_utc')], [
    pk(NODE), f'UNIQUE ({NODE}, tenant_id)', fk(MODE_ENV+', tenant_id','iot_tenant')])
TABLES['iot_credential_ref'] = table('iot_credential_ref', N + [number('credential_version',1), text('principal_ref'),
    enum('status', "'pending','active','suspended','revoked'"), text('created_at_utc'), 'revoked_at_utc TEXT'], [
    pk(NODE+', credential_version'), 'UNIQUE (mode, environment, principal_ref, credential_version)', fk(NODE,'iot_node')])
TABLES['iot_binding_revision'] = table('iot_binding_revision', R + [text('tenant_id'),
    enum('status', "'active','superseded','revoked'"), text('created_at_utc'), 'superseded_at_utc TEXT'], [
    pk(REV), f'UNIQUE ({REV}, tenant_id)', fk(NODE+', tenant_id','iot_node')])
TABLES['iot_channel'] = table('iot_channel', N + [text('channel_id'), text('created_at_utc')], [
    pk(NODE+', channel_id'), fk(NODE,'iot_node')])
TABLES['iot_channel_revision'] = table('iot_channel_revision', R + [text('channel_id'), text('tenant_id'), text('farm_key'), text('plot_key'),
    'measurement_type TEXT', 'declared_unit TEXT', 'method TEXT', 'calibration_ref TEXT',
    enum('verification_status', "'synthetic','unverified','verified_reference'"), enum('status', "'enabled','suspended'")], [
    pk(REV+', channel_id'), f'UNIQUE ({REV}, channel_id, tenant_id, farm_key, plot_key)',
    fk(REV+', tenant_id','iot_binding_revision'), fk(NODE+', channel_id','iot_channel'), fk(PLOT,'iot_plot')])
TABLES['iot_resource_binding'] = table('iot_resource_binding', R + [text('tenant_id'),text('farm_key'),text('plot_key'),
    enum('resource_type', "'pump','window'"),text('resource_key'),text('window_id'),enum('status',"'enabled','suspended'")], [
    pk(REV+', resource_type, resource_key'), f'UNIQUE ({REV}, tenant_id, farm_key, plot_key, resource_type, window_id)',
    "CHECK((resource_type='pump' AND window_id='-') OR (resource_type='window' AND window_id IN ('a','b')))",
    """CHECK((resource_type='pump' AND resource_key='v1:' || json_array(farm_key,plot_key)) OR
        (resource_type='window' AND resource_key='vent_v1:' || json_array(farm_key,plot_key,window_id)))""",
    fk(REV+', tenant_id','iot_binding_revision'), fk(PLOT,'iot_plot')])
TABLES['iot_channel_grant'] = table('iot_channel_grant', R + [text('channel_id'),
    enum('grant_kind',"'telemetry_channel'"),enum('status',"'active','revoked'")], [
    pk(REV+', channel_id, grant_kind'), fk(REV+', channel_id','iot_channel_revision')])
TABLES['iot_node_grant'] = table('iot_node_grant', R + [enum('grant_kind',"'heartbeat_node','camera_capture'"),
    enum('status',"'active','revoked'")], [pk(REV+', grant_kind'), fk(REV,'iot_binding_revision')])
TABLES['iot_resource_grant'] = table('iot_resource_grant', R + [enum('resource_type',"'pump','window'"), text('resource_key'),
    enum('grant_kind',"'pump_resource','window_resource','operation_evidence_pump'"), enum('status',"'active','revoked'")], [
    pk(REV+', resource_type, resource_key, grant_kind'),
    "CHECK((resource_type='pump' AND grant_kind IN ('pump_resource','operation_evidence_pump')) OR (resource_type='window' AND grant_kind='window_resource'))",
    fk(REV+', resource_type, resource_key','iot_resource_binding')])
TABLES['iot_boot'] = table('iot_boot', B + [enum('state',"'active','superseded','blocked'"),text('created_at_utc'),
    'superseded_at_utc TEXT',number('cursor_manifest_version',1)], [pk(BOOT), fk(NODE,'iot_node')])
TABLES['iot_session'] = table('iot_session', N + [text('session_id'),text('boot_id'),number('credential_version',1),number('binding_revision'),
    enum('state',"'active','superseded','revoked'"),text('created_at_utc'),'superseded_at_utc TEXT'], [
    pk(NODE+', session_id'),f'UNIQUE ({NODE}, session_id, boot_id, credential_version, binding_revision)',
    fk(BOOT,'iot_boot'),fk(NODE+', credential_version','iot_credential_ref'),fk(REV,'iot_binding_revision')])
TABLES['iot_stream_cursor'] = table('iot_stream_cursor', B + [enum('stream',"'telemetry','heartbeat'"),opt_number('last_sequence'),text('initialized_at_utc')], [
    pk(CURSOR),fk(BOOT,'iot_boot')])
TABLES['iot_event'] = table('iot_event', EVENT_KEY + [text('event_id'),
    "protocol_version TEXT NOT NULL CHECK(protocol_version='f01-msg/3.0')",
    "content_sha256 TEXT NOT NULL CHECK(typeof(content_sha256)='text' AND instr(content_sha256,char(0))=0 AND length(content_sha256)=64 AND content_sha256 NOT GLOB '*[^0-9a-f]*')",
    text('session_id'), number('credential_version',1),number('binding_revision'),text('tenant_id'),
    'farm_key TEXT','plot_key TEXT',enum('kind',"'telemetry','heartbeat'"),
    "raw_utf8 BLOB NOT NULL CHECK(typeof(raw_utf8)='blob' AND length(raw_utf8) BETWEEN 1 AND 65536)",
    text('received_at_utc'), "disposition TEXT NOT NULL CHECK(disposition='accepted')"], [
    pk(EV),f'UNIQUE ({NODE}, event_id)',f'UNIQUE ({EV}, binding_revision)',
    f'UNIQUE ({EV}, binding_revision, tenant_id, farm_key, plot_key)',
    "CHECK(kind=stream)",
    "CHECK((kind='heartbeat' AND farm_key IS NULL AND plot_key IS NULL) OR (farm_key IS NOT NULL AND length(CAST(farm_key AS BLOB))>0 AND plot_key IS NOT NULL AND length(CAST(plot_key AS BLOB))>0))",
    fk(CURSOR,'iot_stream_cursor'),
    fk(NODE+', session_id, boot_id, credential_version, binding_revision','iot_session'),
    fk(REV+', tenant_id','iot_binding_revision'),fk(PLOT,'iot_plot')])
TABLES['iot_ingest_attempt'] = table('iot_ingest_attempt', [text('attempt_id')] + D + [
    'node_id TEXT','session_id TEXT','boot_id TEXT','stream TEXT',opt_number('sequence'),'event_id TEXT','content_sha256 TEXT',
    text('received_at_utc'),enum('disposition',"'accepted','duplicate','conflict','gap_quarantined','out_of_order','rejected'"),
    text('reason_code'),'accepted_event_key TEXT','accepted_node_id TEXT','accepted_boot_id TEXT','accepted_stream TEXT',opt_number('accepted_sequence')], [
    pk('attempt_id'),fk(MODE_ENV,'iot_deployment'),
    fk('mode, environment, accepted_node_id, accepted_boot_id, accepted_stream, accepted_sequence', 'iot_event', EV),
    "CHECK((accepted_event_key IS NULL AND accepted_node_id IS NULL AND accepted_boot_id IS NULL AND accepted_stream IS NULL AND accepted_sequence IS NULL) OR (accepted_event_key IS NOT NULL AND accepted_node_id IS NOT NULL AND accepted_boot_id IS NOT NULL AND accepted_stream IS NOT NULL AND accepted_sequence IS NOT NULL))",

    "CHECK(node_id IS NULL OR (typeof(node_id)='text' AND instr(node_id,char(0))=0 AND length(node_id) BETWEEN 1 AND 512))",
    "CHECK(session_id IS NULL OR (typeof(session_id)='text' AND instr(session_id,char(0))=0 AND length(session_id) BETWEEN 1 AND 512))",
    "CHECK(boot_id IS NULL OR (typeof(boot_id)='text' AND instr(boot_id,char(0))=0 AND length(boot_id) BETWEEN 1 AND 512))",
    "CHECK(event_id IS NULL OR (typeof(event_id)='text' AND instr(event_id,char(0))=0 AND length(event_id) BETWEEN 1 AND 512))",
    "CHECK(content_sha256 IS NULL OR (typeof(content_sha256)='text' AND instr(content_sha256,char(0))=0 AND length(content_sha256)=64 AND content_sha256 NOT GLOB '*[^0-9a-f]*'))",
    "CHECK(stream IS NULL OR stream IN ('telemetry','heartbeat'))",
    "CHECK(accepted_event_key IS NULL OR (typeof(accepted_event_key)='text' AND instr(accepted_event_key,char(0))=0 AND length(accepted_event_key) BETWEEN 1 AND 2048))"])
TABLES['iot_sequence_gap'] = table('iot_sequence_gap', B + [enum('stream',"'telemetry','heartbeat'"),number('first_missing'),
    number('last_missing'),number('detected_by_sequence'),text('detected_at_utc')], [
    pk(CURSOR+', first_missing, last_missing'),"CHECK(first_missing<=last_missing AND last_missing<detected_by_sequence)",fk(CURSOR,'iot_stream_cursor')])
TABLES['iot_observation'] = table('iot_observation', EVENT_KEY + [text('channel_id'),number('binding_revision'),text('tenant_id'),text('farm_key'),text('plot_key'),
    'measurement_type TEXT',"wire_value REAL NOT NULL CHECK(typeof(wire_value) IN ('real','integer') AND abs(wire_value)<=1.7976931348623157e308)",
    text('wire_unit'),'method TEXT',enum('quality',"'ok','good','fault','stale','unknown'"),text('provenance'),'calibration_ref TEXT',
    enum('verification_status',"'synthetic','unverified','verified_reference'"),text('observed_at_wire'),text('observed_at_utc'),text('received_at_utc'),
    enum('normalization_status',"'raw_only','supported','unsupported','unknown'"),'normalized_value REAL','normalized_unit TEXT',
    'calibration_profile_id TEXT','calibration_profile_version TEXT'], [
    pk(EV+', channel_id'),"CHECK(stream='telemetry')",
    "CHECK((calibration_profile_id IS NULL AND calibration_profile_version IS NULL) OR (calibration_profile_id IS NOT NULL AND typeof(calibration_profile_id)='text' AND instr(calibration_profile_id,char(0))=0 AND length(calibration_profile_id) BETWEEN 1 AND 512 AND calibration_profile_version IS NOT NULL AND typeof(calibration_profile_version)='text' AND instr(calibration_profile_version,char(0))=0 AND length(calibration_profile_version) BETWEEN 1 AND 512))",
    "CHECK((normalization_status='supported' AND normalized_value IS NOT NULL AND typeof(normalized_value) IN ('real','integer') AND abs(normalized_value)<=1.7976931348623157e308 AND normalized_unit IS NOT NULL AND typeof(normalized_unit)='text' AND instr(normalized_unit,char(0))=0 AND length(normalized_unit) BETWEEN 1 AND 512 AND calibration_profile_id IS NOT NULL AND calibration_profile_version IS NOT NULL) OR (normalization_status!='supported' AND normalized_value IS NULL AND normalized_unit IS NULL))",
    fk(EV+', binding_revision, tenant_id, farm_key, plot_key','iot_event'),
    fk(REV+', channel_id, tenant_id, farm_key, plot_key','iot_channel_revision'),fk(PLOT,'iot_plot')])
TABLES['iot_heartbeat'] = table('iot_heartbeat', EVENT_KEY + [number('binding_revision'),
    enum('status',"'online','degraded','offline','unknown'"),'firmware_version TEXT',text('sent_at_wire'),text('sent_at_utc'),text('received_at_utc')], [
    pk(EV),"CHECK(stream='heartbeat')",fk(EV+', binding_revision','iot_event')])
TABLES['iot_registry_audit'] = table('iot_registry_audit', [text('audit_id')] + D + [
    'node_id TEXT', text('action'),text('actor_ref'),text('occurred_at_utc'),text('details_json')], [
    pk('audit_id'),fk(MODE_ENV,'iot_deployment'),fk(NODE,'iot_node'),
    "CHECK(node_id IS NULL OR (typeof(node_id)='text' AND instr(node_id,char(0))=0 AND length(node_id) BETWEEN 1 AND 512))","CHECK(length(details_json)<=65536)"])

INDEXES = [
    f"CREATE UNIQUE INDEX iot_one_active_binding ON iot_binding_revision ({NODE}) WHERE status='active'",
    f"CREATE UNIQUE INDEX iot_one_active_boot ON iot_boot ({NODE}) WHERE state='active'",
    f"CREATE UNIQUE INDEX iot_one_active_session ON iot_session ({NODE}) WHERE state='active'",
    'CREATE INDEX iot_node_tenant_lifecycle ON iot_node (mode,environment,tenant_id,lifecycle)',
    'CREATE INDEX iot_channel_scope_status ON iot_channel_revision (mode,environment,tenant_id,farm_key,plot_key,status)',
    'CREATE INDEX iot_event_scope_receipt ON iot_event (mode,environment,tenant_id,farm_key,plot_key,received_at_utc)',
    'CREATE INDEX iot_observation_scope_receipt ON iot_observation (mode,environment,tenant_id,farm_key,plot_key,channel_id,received_at_utc)',
    'CREATE INDEX iot_heartbeat_receipt ON iot_heartbeat (mode,environment,node_id,received_at_utc)',
    'CREATE INDEX iot_attempt_receipt ON iot_ingest_attempt (mode,environment,node_id,received_at_utc)',
]

# UPDATE OF fires even when set to the same value: callers must not rewrite
# immutable identity/history columns. Lifecycle state fields remain mutable.
IMMUTABLE_COLUMNS = {
    'iot_schema_meta': 'component,version,migrated_at_utc',
    'iot_deployment': 'mode,environment,created_at_utc',
    'iot_tenant': 'mode,environment,tenant_id',
    'iot_plot': 'mode,environment,tenant_id,farm_key,plot_key',
    'iot_node': 'mode,environment,node_id,tenant_id,node_role,inventory_ref,created_at_utc',
    'iot_credential_ref': 'mode,environment,node_id,credential_version,principal_ref,created_at_utc',
    'iot_binding_revision': 'mode,environment,node_id,binding_revision,tenant_id,created_at_utc',
    'iot_channel': 'mode,environment,node_id,channel_id,created_at_utc',
    'iot_channel_revision': 'mode,environment,node_id,binding_revision,channel_id,tenant_id,farm_key,plot_key,measurement_type,declared_unit,method,calibration_ref,verification_status',
    'iot_resource_binding': 'mode,environment,node_id,binding_revision,tenant_id,farm_key,plot_key,resource_type,resource_key,window_id',
    'iot_channel_grant': 'mode,environment,node_id,binding_revision,channel_id,grant_kind',
    'iot_node_grant': 'mode,environment,node_id,binding_revision,grant_kind',
    'iot_resource_grant': 'mode,environment,node_id,binding_revision,resource_type,resource_key,grant_kind',
    'iot_boot': 'mode,environment,node_id,boot_id,created_at_utc,cursor_manifest_version',
    'iot_session': 'mode,environment,node_id,session_id,boot_id,credential_version,binding_revision,created_at_utc',
    'iot_stream_cursor': 'mode,environment,node_id,boot_id,stream,initialized_at_utc',
}
HISTORY = ('iot_event','iot_ingest_attempt','iot_sequence_gap','iot_observation','iot_heartbeat','iot_registry_audit')
TRIGGERS: list[str] = []
for name in TABLES:
    TRIGGERS.append(f"CREATE TRIGGER {name}_no_delete BEFORE DELETE ON {name} BEGIN SELECT RAISE(ABORT,'historical deletion forbidden'); END")
for name, columns in IMMUTABLE_COLUMNS.items():
    TRIGGERS.append(f"CREATE TRIGGER {name}_immutable BEFORE UPDATE OF {columns} ON {name} BEGIN SELECT RAISE(ABORT,'immutable identity'); END")
for name in HISTORY:
    TRIGGERS.append(f"CREATE TRIGGER {name}_immutable BEFORE UPDATE ON {name} BEGIN SELECT RAISE(ABORT,'immutable history'); END")
TRIGGERS += [
    """CREATE TRIGGER iot_resource_binding_role BEFORE INSERT ON iot_resource_binding
       WHEN NOT EXISTS (SELECT 1 FROM iot_node n WHERE n.mode=NEW.mode AND n.environment=NEW.environment AND n.node_id=NEW.node_id AND n.node_role='main')
       BEGIN SELECT RAISE(ABORT,'resource binding requires main role'); END""",
    """CREATE TRIGGER iot_camera_capture_role BEFORE INSERT ON iot_node_grant
       WHEN NEW.grant_kind='camera_capture' AND NOT EXISTS
       (SELECT 1 FROM iot_node n WHERE n.mode=NEW.mode AND n.environment=NEW.environment AND n.node_id=NEW.node_id AND n.node_role='camera')
       BEGIN SELECT RAISE(ABORT,'camera grant requires camera role'); END""",
    """CREATE TRIGGER iot_resource_grant_role BEFORE INSERT ON iot_resource_grant
       WHEN NOT EXISTS (SELECT 1 FROM iot_node n WHERE n.mode=NEW.mode AND n.environment=NEW.environment AND n.node_id=NEW.node_id AND n.node_role='main')
       BEGIN SELECT RAISE(ABORT,'resource grant requires main role'); END""",
]

# REPLACE may suppress DELETE triggers when recursive_triggers is off. Guard
# every unique identity and active-state conflict before SQLite can replace a
# tombstone or immutable history row. SQL NULL rules are respected using IS.
UNIQUE_KEYS = {
    'iot_schema_meta': [('component',)],
    'iot_deployment': [('mode','environment'),('mode',)],
    'iot_tenant': [('mode','environment','tenant_id')],
    'iot_plot': [('mode','environment','tenant_id','farm_key','plot_key'),('mode','environment','farm_key','plot_key')],
    'iot_node': [('mode','environment','node_id')],
    'iot_credential_ref': [('mode','environment','node_id','credential_version'),('mode','environment','principal_ref','credential_version')],
    'iot_binding_revision': [('mode','environment','node_id','binding_revision')],
    'iot_channel': [('mode','environment','node_id','channel_id')],
    'iot_channel_revision': [('mode','environment','node_id','binding_revision','channel_id')],
    'iot_resource_binding': [('mode','environment','node_id','binding_revision','resource_type','resource_key'),('mode','environment','node_id','binding_revision','tenant_id','farm_key','plot_key','resource_type','window_id')],
    'iot_channel_grant': [('mode','environment','node_id','binding_revision','channel_id','grant_kind')],
    'iot_node_grant': [('mode','environment','node_id','binding_revision','grant_kind')],
    'iot_resource_grant': [('mode','environment','node_id','binding_revision','resource_type','resource_key','grant_kind')],
    'iot_boot': [('mode','environment','node_id','boot_id')],
    'iot_session': [('mode','environment','node_id','session_id')],
    'iot_stream_cursor': [('mode','environment','node_id','boot_id','stream')],
    'iot_event': [('mode','environment','node_id','boot_id','stream','sequence'),('mode','environment','node_id','event_id')],
    'iot_ingest_attempt': [('attempt_id',)],
    'iot_sequence_gap': [('mode','environment','node_id','boot_id','stream','first_missing','last_missing')],
    'iot_observation': [('mode','environment','node_id','boot_id','stream','sequence','channel_id')],
    'iot_heartbeat': [('mode','environment','node_id','boot_id','stream','sequence')],
    'iot_registry_audit': [('audit_id',)],
}
for name, keysets in UNIQUE_KEYS.items():
    checks = ['EXISTS (SELECT 1 FROM '+name+' WHERE '+' AND '.join(f'{k} IS NEW.{k}' for k in ks)+')' for ks in keysets]
    TRIGGERS.append(f"CREATE TRIGGER {name}_no_replace BEFORE INSERT ON {name} WHEN {' OR '.join(checks)} BEGIN SELECT RAISE(ABORT,'identity reuse forbidden'); END")
for name, statecol, value in [('iot_binding_revision','status','active'),('iot_boot','state','active'),('iot_session','state','active')]:
    TRIGGERS.append(f"CREATE TRIGGER {name}_no_replace_active BEFORE INSERT ON {name} WHEN NEW.{statecol}='{value}' AND EXISTS (SELECT 1 FROM {name} WHERE mode=NEW.mode AND environment=NEW.environment AND node_id=NEW.node_id AND {statecol}='{value}') BEGIN SELECT RAISE(ABORT,'active identity exists'); END")

# UPDATE OR REPLACE must not delete the previous active row when recursive
# triggers are disabled. Each row's identity remains fixed by its UPDATE guard.
for name, statecol, keycol in [('iot_binding_revision','status','binding_revision'),('iot_boot','state','boot_id'),('iot_session','state','session_id')]:
    TRIGGERS.append(f"CREATE TRIGGER {name}_no_replace_active_update BEFORE UPDATE OF {statecol} ON {name} WHEN NEW.{statecol}='active' AND EXISTS (SELECT 1 FROM {name} WHERE mode=NEW.mode AND environment=NEW.environment AND node_id=NEW.node_id AND {statecol}='active' AND {keycol} IS NOT NEW.{keycol}) BEGIN SELECT RAISE(ABORT,'active identity exists'); END")

DDL = tuple(TABLES.values()) + tuple(INDEXES) + tuple(TRIGGERS)


_UTC_TIMESTAMP = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z\Z')


def _valid_utc_timestamp(value: object) -> bool:
    if not isinstance(value, str) or not _UTC_TIMESTAMP.fullmatch(value):
        return False
    try:
        datetime.fromisoformat(value[:-1] + '+00:00')
    except ValueError:
        return False
    return True


def _require_connection(conn: sqlite3.Connection) -> None:
    if not isinstance(conn, sqlite3.Connection):
        raise SchemaError('SQLite connection required')
    if conn.execute('PRAGMA foreign_keys').fetchone()[0] != 1:
        raise SchemaError('foreign keys must be enabled')
    if conn.execute('PRAGMA ignore_check_constraints').fetchone()[0] != 0:
        raise SchemaError('CHECK constraints must be enabled')


def _iot_objects(conn: sqlite3.Connection, schema: str) -> tuple[tuple[str, str, str, str], ...]:
    rows = conn.execute(f"SELECT type,name,tbl_name,sql FROM {schema}.sqlite_schema WHERE sql IS NOT NULL").fetchall()
    return tuple(sorted((tuple(row) for row in rows
        if row[1].lower().startswith('iot_') or row[2].lower().startswith('iot_'))))


def _reference_objects() -> tuple[tuple[str, str, str, str], ...]:
    ref = sqlite3.connect(':memory:')
    try:
        ref.execute('PRAGMA foreign_keys=ON')
        for statement in DDL:
            ref.execute(statement)
        return _iot_objects(ref, 'main')
    finally:
        ref.close()


REFERENCE_OBJECTS = _reference_objects()


def validate_schema(conn: sqlite3.Connection, *, expected_environment: str | None = None) -> None:
    """Fail closed on any schema-object/metadata/data integrity mismatch.

    Exact SQLite-stored DDL comparison checks all columns, keys, CHECKs,
    foreign keys, indexes and triggers, not merely object names or version.
    It deliberately rejects even benign alternative SQL spellings. It does not
    validate runtime authority, replay completeness, canonical keys or physical
    provenance. The supplied connection and database must be trusted test data.
    """
    _require_connection(conn)
    if expected_environment is not None and (not isinstance(expected_environment,str) or not expected_environment):
        raise SchemaError('expected environment must be nonempty')
    try:
        if _iot_objects(conn, 'temp') or _iot_objects(conn, 'main') != REFERENCE_OBJECTS:
            raise SchemaError('IoT schema differs from exact v1 reference')
        meta = conn.execute('SELECT component,version,migrated_at_utc FROM main.iot_schema_meta').fetchall()
        if len(meta) != 1 or tuple(meta[0][:2]) != ('f02_iot',1) or not _valid_utc_timestamp(meta[0][2]):
            raise SchemaError('invalid IoT metadata')
        deployments = conn.execute('SELECT mode,environment,status FROM main.iot_deployment').fetchall()
        if len(deployments)>1 or any(row[0]!='simulation' or not row[1] or row[2] not in ('active','suspended') for row in deployments):
            raise SchemaError('invalid deployment profile')
        if expected_environment is not None and (len(deployments)!=1 or deployments[0][1]!=expected_environment):
            raise SchemaError('deployment environment mismatch')
        if conn.execute('PRAGMA main.foreign_key_check').fetchone() is not None:
            raise SchemaError('foreign key violations')
        rows = conn.execute('PRAGMA main.integrity_check').fetchall()
        if len(rows)!=1 or rows[0][0]!='ok':
            raise SchemaError('SQLite integrity check failed')
    except sqlite3.DatabaseError as exc:
        raise SchemaError('unreadable or invalid schema') from exc


def install_schema(conn: sqlite3.Connection, *, migrated_at_utc: str,
                   expected_user_version: int | None = None,
                   _fail_at: str | None = None) -> None:
    """Install v1 atomically on a caller-supplied synthetic test connection.

    Requires exclusive ownership of a connection not already in a transaction.
    Uses BEGIN IMMEDIATE, rechecks namespace under that lock, and commits only
    after the marker and full validation. Any exception rolls back all DDL and
    the marker. No path is opened and PRAGMA user_version is not changed.
    The private failure selector is for synthetic tests, not runtime extension.
    """
    _require_connection(conn)
    if conn.in_transaction:
        raise SchemaError('installer requires ownership of a fresh transaction')
    if not _valid_utc_timestamp(migrated_at_utc):
        raise SchemaError('explicit valid UTC migration timestamp required')
    if expected_user_version is not None and (type(expected_user_version) is not int or expected_user_version < 0):
        raise SchemaError('expected user_version must be a nonnegative integer')
    if _fail_at is not None and not isinstance(_fail_at,str):
        raise SchemaError('failure selector must be a string')
    if _iot_objects(conn,'temp'):
        raise SchemaError('conflicting temp IoT schema')
    def inject(stage: str) -> None:
        if _fail_at == stage:
            raise RuntimeError('synthetic schema-install failure: '+stage)
    try:
        conn.execute('BEGIN IMMEDIATE')
        if expected_user_version is not None and conn.execute('PRAGMA user_version').fetchone()[0] != expected_user_version:
            raise SchemaError('vent user_version changed before IoT installation')
        if _iot_objects(conn,'main'):
            raise SchemaError('partial or conflicting IoT schema')
        for index, statement in enumerate(DDL):
            conn.execute(statement)
            inject(f'ddl:{index}')
        inject('before_marker')
        conn.execute("INSERT INTO main.iot_schema_meta(component,version,migrated_at_utc) VALUES ('f02_iot',1,?)", (migrated_at_utc,))
        inject('after_marker')
        validate_schema(conn)
        conn.commit()
    except BaseException:
        if conn.in_transaction:
            conn.rollback()
        raise
