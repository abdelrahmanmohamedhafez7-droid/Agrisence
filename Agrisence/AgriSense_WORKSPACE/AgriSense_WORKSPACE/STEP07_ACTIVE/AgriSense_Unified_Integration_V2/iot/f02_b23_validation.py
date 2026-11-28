"""B2.3 semantic-validation boundary; never invent historical metadata."""
from __future__ import annotations
import json
import sqlite3

from iot.f01_contracts import _identifier
from iot.f02_database import ProvisioningError
from iot.f02_registry_extension import validate_extension
from iot.f02_schema import SchemaError, validate_schema

DDL=(
 "CREATE TABLE f02_b23_meta (component TEXT PRIMARY KEY NOT NULL CHECK(component='b23_boundary'), version INTEGER NOT NULL CHECK(version=1))",
 """CREATE TABLE f02_b23_legacy_channel (mode TEXT NOT NULL,environment TEXT NOT NULL,node_id TEXT NOT NULL,binding_revision INTEGER NOT NULL,channel_id TEXT NOT NULL,
 PRIMARY KEY(mode,environment,node_id,binding_revision,channel_id), FOREIGN KEY(mode,environment,node_id,binding_revision,channel_id) REFERENCES iot_channel_revision(mode,environment,node_id,binding_revision,channel_id))""",
 "CREATE TABLE f02_b23_legacy_audit (audit_id TEXT PRIMARY KEY NOT NULL REFERENCES iot_registry_audit(audit_id))",
 "CREATE TRIGGER f02_b23_meta_no_update BEFORE UPDATE ON f02_b23_meta BEGIN SELECT RAISE(ABORT,'immutable boundary'); END",
 "CREATE TRIGGER f02_b23_meta_no_delete BEFORE DELETE ON f02_b23_meta BEGIN SELECT RAISE(ABORT,'immutable boundary'); END",
 "CREATE TRIGGER f02_b23_meta_no_replace BEFORE INSERT ON f02_b23_meta WHEN EXISTS (SELECT 1 FROM f02_b23_meta) BEGIN SELECT RAISE(ABORT,'immutable boundary'); END",
 "CREATE TRIGGER f02_b23_legacy_channel_no_update BEFORE UPDATE ON f02_b23_legacy_channel BEGIN SELECT RAISE(ABORT,'immutable boundary'); END",
 "CREATE TRIGGER f02_b23_legacy_channel_no_delete BEFORE DELETE ON f02_b23_legacy_channel BEGIN SELECT RAISE(ABORT,'immutable boundary'); END",
 "CREATE TRIGGER f02_b23_legacy_channel_no_insert BEFORE INSERT ON f02_b23_legacy_channel WHEN EXISTS (SELECT 1 FROM f02_b23_meta) BEGIN SELECT RAISE(ABORT,'immutable boundary'); END",
 "CREATE TRIGGER f02_b23_legacy_audit_no_update BEFORE UPDATE ON f02_b23_legacy_audit BEGIN SELECT RAISE(ABORT,'immutable boundary'); END",
 "CREATE TRIGGER f02_b23_legacy_audit_no_delete BEFORE DELETE ON f02_b23_legacy_audit BEGIN SELECT RAISE(ABORT,'immutable boundary'); END",
 "CREATE TRIGGER f02_b23_legacy_audit_no_insert BEFORE INSERT ON f02_b23_legacy_audit WHEN EXISTS (SELECT 1 FROM f02_b23_meta) BEGIN SELECT RAISE(ABORT,'immutable boundary'); END",
)


def _objects(c, schema='main'):
    if schema not in ('main','temp'):raise ValueError('invalid schema')
    return tuple(sorted(tuple(row) for row in c.execute(f"SELECT type,name,tbl_name,sql FROM {schema}.sqlite_schema WHERE sql IS NOT NULL AND (lower(name) GLOB 'f02_b23_*' OR lower(tbl_name) GLOB 'f02_b23_*')")))


def _ref():
    c=sqlite3.connect(':memory:')
    try:
        for sql in DDL:c.execute(sql)
        return _objects(c)
    finally:c.close()

REFERENCE=_ref()


def _parse(value):
    def unique(pairs):
        obj={}
        for k,v in pairs:
            if k in obj:raise ValueError('duplicate key')
            obj[k]=v
        return obj
    try:
        if not isinstance(value,str):raise ValueError('not text')
        obj=json.loads(value,object_pairs_hook=unique)
        if not isinstance(obj,dict):raise ValueError('not object')
        return obj
    except (TypeError, ValueError) as exc:raise ProvisioningError('malformed registry audit JSON') from exc


def _audit_and_metadata(c):
    """Return old unextended audit IDs and unextended channel keys."""
    legacy_audit=[];new_revisions=set()
    for audit_id,env,node,action,details,payload in c.execute("""SELECT a.audit_id,a.environment,a.node_id,a.action,a.details_json,p.payload FROM iot_registry_audit a
      LEFT JOIN f02_registry_audit_payload p ON p.audit_id=a.audit_id"""):
        summary=_parse(details)
        if 'payload_id' in summary:
            if set(summary)!={'payload_id'} or summary['payload_id']!=audit_id or payload is None:
                raise ProvisioningError('audit payload reference inconsistent')
            body=_parse(payload)
            if action=='binding_activated':
                rev=body.get('new_revision')
                if type(rev) is not int or node is None:raise ProvisioningError('invalid binding audit')
                new_revisions.add((env,node,rev))
        elif payload is not None:
            raise ProvisioningError('orphaned audit payload')
        else:
            if action=='binding_activated':raise ProvisioningError('binding audit missing extension payload')
            legacy_audit.append((audit_id,))
    legacy_channel=[]
    rows=c.execute("""SELECT r.mode,r.environment,r.node_id,r.binding_revision,r.channel_id,r.calibration_ref,r.measurement_type,r.declared_unit,r.method,
        m.channel_id,m.hardware_inventory_ref,m.canonical_unit,m.profile_id,m.profile_version
      FROM iot_channel_revision r LEFT JOIN f02_registry_channel_metadata m
       ON (r.mode,r.environment,r.node_id,r.binding_revision,r.channel_id)=(m.mode,m.environment,m.node_id,m.binding_revision,m.channel_id)""")
    for mode,env,node,revision,channel,base,measurement,native_unit,method,found,inventory,unit,profile,version in rows:
        if found is None:
            if (env,node,revision) in new_revisions:raise ProvisioningError('new binding missing metadata')
            legacy_channel.append((mode,env,node,revision,channel));continue
        if base!=profile or ((profile is None)!=(version is None)):
            raise ProvisioningError('calibration metadata inconsistent')
        try:
            for name,value in (('inventory',inventory),('profile_id',profile),('profile_version',version),('measurement_type',measurement),('method',method)):
                if value is not None:_identifier(value,name)
            for candidate in (unit,native_unit):
                if candidate is not None and (not isinstance(candidate,str) or not candidate.strip() or len(candidate)>128 or any(ch.isspace() or ord(ch)<32 or ch in '\"\'' for ch in candidate)):
                    raise ValueError('invalid unit')
        except ValueError as exc:raise ProvisioningError('invalid extension metadata') from exc
    return legacy_audit,legacy_channel


def validate_boundary(c,*,required=False):
    if _objects(c,'temp'):raise ProvisioningError('conflicting temporary B2.3 boundary objects')
    objects=_objects(c)
    if not objects:
        if required:raise ProvisioningError('B2.3 boundary required')
        return False
    from iot.f02_schema import _iot_objects
    if _iot_objects(c,'temp'):raise ProvisioningError('conflicting temporary IoT objects')
    if objects!=REFERENCE or c.execute('SELECT component,version FROM f02_b23_meta').fetchall()!=[('b23_boundary',1)]:
        raise ProvisioningError('invalid B2.3 boundary schema or version')
    validate_extension(c,required=True)
    audits,channels=_audit_and_metadata(c)
    historic_audits=set(c.execute('SELECT audit_id FROM f02_b23_legacy_audit').fetchall())
    historic_channels=set(c.execute('SELECT mode,environment,node_id,binding_revision,channel_id FROM f02_b23_legacy_channel').fetchall())
    if not set(audits)<=historic_audits or not set(channels)<=historic_channels:
        raise ProvisioningError('missing required post-boundary extension data')
    return True


def _install_boundary(c,*,environment,commit,rollback,fail_at=None):
    if c.in_transaction:raise ProvisioningError('transaction ownership required')
    try:
        c.execute('BEGIN IMMEDIATE')
        validate_schema(c,expected_environment=environment);validate_extension(c,required=True)
        if _objects(c,'temp'):raise ProvisioningError('conflicting temporary B2.3 boundary objects')
        if _objects(c):raise ProvisioningError('boundary already exists or is partial')
        audits,channels=_audit_and_metadata(c)
        if audits or channels:
            raise ProvisioningError('unproven pre-extension history; verified v1 migration required')
        for index,sql in enumerate(DDL):
            c.execute(sql)
            if fail_at==f'ddl:{index}':raise RuntimeError('synthetic boundary fault')
        c.executemany('INSERT INTO f02_b23_legacy_audit VALUES (?)',audits)
        c.executemany('INSERT INTO f02_b23_legacy_channel VALUES (?,?,?,?,?)',channels)
        if fail_at=='before_marker':raise RuntimeError('synthetic boundary fault')
        c.execute("INSERT INTO f02_b23_meta VALUES ('b23_boundary',1)")
        if fail_at=='after_marker':raise RuntimeError('synthetic boundary fault')
        validate_boundary(c,required=True)
        from iot.f02_sessions import validate_replay
        validate_replay(c,environment=environment)
        commit()
    except BaseException:
        if c.in_transaction:rollback()
        raise


def _install_from_verified_v1(c, *, environment, commit, rollback, fail_at=None):
    """Add both extensions atomically while trusted v1 is known unextended.

    Caller has already verified B1 external fingerprint under exclusive lock.
    This is the only automatic legacy boundary; it never classifies rows in an
    already extended database as old merely because evidence is missing.
    """
    from iot.f02_registry_extension import DDL as EXT_DDL, _objects as extension_objects
    if c.in_transaction:raise ProvisioningError('transaction ownership required')
    try:
        c.execute('BEGIN IMMEDIATE')
        validate_schema(c,expected_environment=environment)
        if c.execute('PRAGMA user_version').fetchone()!=(2,):raise ProvisioningError('unsupported vent version')
        if _objects(c,'temp') or extension_objects(c,'temp'):raise ProvisioningError('conflicting temporary extension objects')
        if _objects(c) or extension_objects(c):raise ProvisioningError('verified unextended v1 required')
        audits=[]
        for audit_id,details in c.execute('SELECT audit_id,details_json FROM iot_registry_audit'):
            if 'payload_id' in _parse(details):raise ProvisioningError('v1 audit contains unresolved extension reference')
            audits.append((audit_id,))
        channels=c.execute('SELECT mode,environment,node_id,binding_revision,channel_id FROM iot_channel_revision').fetchall()
        for index,sql in enumerate(EXT_DDL):
            c.execute(sql)
            if fail_at==f'extension:{index}':raise RuntimeError('synthetic v1 boundary fault')
        c.execute("INSERT INTO f02_registry_ext_meta VALUES ('registry_extension',1)")
        for index,sql in enumerate(DDL):
            c.execute(sql)
            if fail_at==f'boundary:{index}':raise RuntimeError('synthetic v1 boundary fault')
        c.executemany('INSERT INTO f02_b23_legacy_audit VALUES (?)',audits)
        c.executemany('INSERT INTO f02_b23_legacy_channel VALUES (?,?,?,?,?)',channels)
        if fail_at=='before_marker':raise RuntimeError('synthetic v1 boundary fault')
        c.execute("INSERT INTO f02_b23_meta VALUES ('b23_boundary',1)")
        validate_boundary(c,required=True)
        from iot.f02_sessions import validate_replay
        validate_replay(c,environment=environment)
        commit()
    except BaseException:
        if c.in_transaction:rollback()
        raise
