"""Versioned, optional additive registry extension over the exact F02 v1 schema.

Installed only by an explicit managed-lease operation. No historical channel
metadata is inferred. F02 IoT v1 DDL and marker are not altered.
"""
from __future__ import annotations
import sqlite3
from iot.f02_schema import SchemaError, validate_schema

DDL = (
    "CREATE TABLE f02_registry_ext_meta (component TEXT PRIMARY KEY NOT NULL CHECK(component='registry_extension'), version INTEGER NOT NULL CHECK(version=1))",
    """CREATE TABLE f02_registry_channel_metadata (
      mode TEXT NOT NULL, environment TEXT NOT NULL, node_id TEXT NOT NULL,
      binding_revision INTEGER NOT NULL, channel_id TEXT NOT NULL,
      hardware_inventory_ref TEXT, canonical_unit TEXT, profile_id TEXT, profile_version TEXT,
      PRIMARY KEY(mode,environment,node_id,binding_revision,channel_id),
      FOREIGN KEY(mode,environment,node_id,binding_revision,channel_id)
        REFERENCES iot_channel_revision(mode,environment,node_id,binding_revision,channel_id) ON UPDATE RESTRICT ON DELETE RESTRICT,
      CHECK((profile_id IS NULL AND profile_version IS NULL) OR (profile_id IS NOT NULL AND profile_version IS NOT NULL))
    )""",
    """CREATE TABLE f02_registry_audit_payload (
      audit_id TEXT PRIMARY KEY NOT NULL REFERENCES iot_registry_audit(audit_id) ON UPDATE RESTRICT ON DELETE RESTRICT,
      payload TEXT NOT NULL CHECK(typeof(payload)='text' AND instr(payload,char(0))=0 AND length(CAST(payload AS BLOB)) BETWEEN 1 AND 65536 AND json_valid(payload))
    )""",
    "CREATE TRIGGER f02_registry_ext_meta_no_replace BEFORE INSERT ON f02_registry_ext_meta WHEN EXISTS (SELECT 1 FROM f02_registry_ext_meta WHERE component=NEW.component) BEGIN SELECT RAISE(ABORT,'identity reuse forbidden'); END",
    "CREATE TRIGGER f02_registry_channel_metadata_no_replace BEFORE INSERT ON f02_registry_channel_metadata WHEN EXISTS (SELECT 1 FROM f02_registry_channel_metadata WHERE mode=NEW.mode AND environment=NEW.environment AND node_id=NEW.node_id AND binding_revision=NEW.binding_revision AND channel_id=NEW.channel_id) BEGIN SELECT RAISE(ABORT,'identity reuse forbidden'); END",
    "CREATE TRIGGER f02_registry_audit_payload_no_replace BEFORE INSERT ON f02_registry_audit_payload WHEN EXISTS (SELECT 1 FROM f02_registry_audit_payload WHERE audit_id=NEW.audit_id) BEGIN SELECT RAISE(ABORT,'identity reuse forbidden'); END",
    "CREATE TRIGGER f02_registry_ext_meta_no_update BEFORE UPDATE ON f02_registry_ext_meta BEGIN SELECT RAISE(ABORT,'immutable extension'); END",
    "CREATE TRIGGER f02_registry_ext_meta_no_delete BEFORE DELETE ON f02_registry_ext_meta BEGIN SELECT RAISE(ABORT,'immutable extension'); END",
    "CREATE TRIGGER f02_registry_channel_metadata_no_update BEFORE UPDATE ON f02_registry_channel_metadata BEGIN SELECT RAISE(ABORT,'immutable metadata'); END",
    "CREATE TRIGGER f02_registry_channel_metadata_no_delete BEFORE DELETE ON f02_registry_channel_metadata BEGIN SELECT RAISE(ABORT,'immutable metadata'); END",
    "CREATE TRIGGER f02_registry_audit_payload_no_update BEFORE UPDATE ON f02_registry_audit_payload BEGIN SELECT RAISE(ABORT,'immutable audit'); END",
    "CREATE TRIGGER f02_registry_audit_payload_no_delete BEFORE DELETE ON f02_registry_audit_payload BEGIN SELECT RAISE(ABORT,'immutable audit'); END",
)


def _objects(c, schema='main'):
    if schema not in ('main','temp'):raise ValueError('invalid schema')
    return tuple(sorted(tuple(r) for r in c.execute(f"SELECT type,name,tbl_name,sql FROM {schema}.sqlite_schema WHERE sql IS NOT NULL AND (lower(name) GLOB 'f02_registry_*' OR lower(tbl_name) GLOB 'f02_registry_*')")))


def _reference():
    c=sqlite3.connect(':memory:')
    try:
        for sql in DDL:c.execute(sql)
        return _objects(c)
    finally:c.close()

REFERENCE=_reference()


def validate_extension(c, *, required=False):
    if _objects(c,'temp'):raise SchemaError('conflicting temporary registry extension objects')
    objects=_objects(c)
    if not objects:
        if required:raise SchemaError('registry extension is required')
        return False
    if objects!=REFERENCE:raise SchemaError('invalid registry extension shape')
    if c.execute('SELECT component,version FROM f02_registry_ext_meta').fetchall()!=[('registry_extension',1)]:
        raise SchemaError('unsupported registry extension version')
    return True


def _install_extension(c, *, expected_environment, commit, rollback, fail_at=None):
    """Caller owns managed lease; DDL and marker commit or rollback together."""
    if c.in_transaction:raise SchemaError('extension requires transaction ownership')
    if c.execute('PRAGMA foreign_keys').fetchone()!=(1,) or c.execute('PRAGMA ignore_check_constraints').fetchone()!=(0,):
        raise SchemaError('strict SQLite connection required')
    try:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('PRAGMA user_version').fetchone()!=(2,):raise SchemaError('unsupported vent version')
        validate_schema(c,expected_environment=expected_environment)
        if _objects(c,'temp'):raise SchemaError('conflicting temporary registry extension objects')
        if _objects(c):raise SchemaError('extension already exists or is partial')
        for i,sql in enumerate(DDL):
            c.execute(sql)
            if fail_at == f'ddl:{i}':raise RuntimeError('synthetic extension fault')
        c.execute("INSERT INTO f02_registry_ext_meta VALUES ('registry_extension',1)")
        if fail_at == 'marker':raise RuntimeError('synthetic extension fault')
        validate_extension(c,required=True)
        commit()
    except BaseException:
        if c.in_transaction:rollback()
        raise
