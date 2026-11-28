"""B1.2 real-SQL constraints on synthetic SQLite connections only."""
import sqlite3

import pytest

from iot.f02_schema import DDL, MAX_SAFE, TABLES, SchemaError, install_schema, validate_schema

TS = '2026-01-01T00:00:00Z'
D = dict(mode='simulation', environment='test')


def ins(c, name, **values):
    c.execute('INSERT INTO '+name+' ('+','.join(values)+') VALUES ('+','.join('?' for _ in values)+')',tuple(values.values()))


def conn(path=':memory:'):
    c=sqlite3.connect(str(path));c.execute('PRAGMA foreign_keys=ON');return c


@pytest.fixture
def c():
    c=conn(); install_schema(c,migrated_at_utc=TS)
    try: yield c
    finally: c.close()


def setup(c):
    ins(c,'iot_deployment',**D,status='active',created_at_utc=TS)
    for t in ('t1','t2'):
        ins(c,'iot_tenant',**D,tenant_id=t,status='active')
        ins(c,'iot_plot',**D,tenant_id=t,farm_key='f'+t,plot_key='p',status='active')
    for n,role in (('main','main'),('camera','camera')):
        ins(c,'iot_node',**D,node_id=n,tenant_id='t1',node_role=role,lifecycle='active',created_at_utc=TS)
        ins(c,'iot_credential_ref',**D,node_id=n,credential_version=1,principal_ref='principal-'+n,status='active',created_at_utc=TS)
        ins(c,'iot_binding_revision',**D,node_id=n,binding_revision=1,tenant_id='t1',status='active',created_at_utc=TS)
    ins(c,'iot_channel',**D,node_id='main',channel_id='temp',created_at_utc=TS)
    ins(c,'iot_channel_revision',**D,node_id='main',binding_revision=1,channel_id='temp',tenant_id='t1',farm_key='ft1',plot_key='p',verification_status='synthetic',status='enabled')
    ins(c,'iot_resource_binding',**D,node_id='main',binding_revision=1,tenant_id='t1',farm_key='ft1',plot_key='p',resource_type='pump',resource_key='v1:["ft1","p"]' ,window_id='-',status='enabled')
    ins(c,'iot_boot',**D,node_id='main',boot_id='boot1',state='active',created_at_utc=TS,cursor_manifest_version=1)
    ins(c,'iot_session',**D,node_id='main',session_id='session1',boot_id='boot1',credential_version=1,binding_revision=1,state='active',created_at_utc=TS)
    for stream in ('telemetry','heartbeat'):
        ins(c,'iot_stream_cursor',**D,node_id='main',boot_id='boot1',stream=stream,initialized_at_utc=TS)


def event(c, **overrides):
    values=dict(**D,node_id='main',boot_id='boot1',stream='telemetry',sequence=1,event_id='event1',
        protocol_version='f01-msg/3.0',content_sha256='a'*64,session_id='session1',credential_version=1,binding_revision=1,
        tenant_id='t1',farm_key='ft1',plot_key='p',kind='telemetry',raw_utf8=b'{"sample":1}',received_at_utc=TS,disposition='accepted')
    values.update(overrides);ins(c,'iot_event',**values)


def obs(c, **overrides):
    values=dict(**D,node_id='main',boot_id='boot1',stream='telemetry',sequence=1,channel_id='temp',binding_revision=1,
        tenant_id='t1',farm_key='ft1',plot_key='p',wire_value=0,wire_unit='C',quality='fault',provenance='synthetic',
        verification_status='synthetic',observed_at_wire=TS,observed_at_utc=TS,received_at_utc=TS,normalization_status='raw_only')
    values.update(overrides);ins(c,'iot_observation',**values)


def schema_objects(c):
    return c.execute("SELECT type,name FROM sqlite_schema WHERE (name LIKE 'iot_%' OR tbl_name LIKE 'iot_%') AND sql IS NOT NULL ORDER BY 1,2").fetchall()


@pytest.mark.parametrize('file_db',[False,True])
def test_creation_validation_preserves_unrelated_and_vent(tmp_path,file_db):
    c=conn(tmp_path/'schema.sqlite' if file_db else ':memory:')
    try:
        c.execute('PRAGMA user_version=2');c.execute('CREATE TABLE unrelated(id INTEGER PRIMARY KEY, payload BLOB NOT NULL)')
        c.execute('INSERT INTO unrelated VALUES(?,?)',(7,b'unchanged'));c.commit()
        install_schema(c,migrated_at_utc=TS)
        assert {r[0] for r in c.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name LIKE 'iot_%'")}==set(TABLES)
        assert c.execute('SELECT component,version,migrated_at_utc FROM iot_schema_meta').fetchall()==[('f02_iot',1,TS)]
        assert c.execute('PRAGMA user_version').fetchone()==(2,)
        assert c.execute('SELECT * FROM unrelated').fetchall()==[(7,b'unchanged')]
        assert c.execute('PRAGMA foreign_key_check').fetchall()==[]
        assert c.execute('PRAGMA integrity_check').fetchone()==('ok',)
        validate_schema(c)
        assert not c.in_transaction
    finally:c.close()


def test_installer_foreign_keys_and_transaction_ownership():
    c=sqlite3.connect(':memory:')
    try:
        with pytest.raises(SchemaError,match='foreign keys'): install_schema(c,migrated_at_utc=TS)
        c.execute('PRAGMA foreign_keys=ON');c.execute('CREATE TABLE existing(x)');c.execute('INSERT INTO existing VALUES (1)')
        with pytest.raises(SchemaError,match='ownership'): install_schema(c,migrated_at_utc=TS)
        assert c.in_transaction and c.execute('SELECT * FROM existing').fetchall()==[(1,)]
        c.rollback();assert not schema_objects(c)
    finally:c.close()


@pytest.mark.parametrize('stage',['ddl:0',f'ddl:{len(DDL)//2}','before_marker','after_marker'])
@pytest.mark.parametrize('file_db',[False,True])
def test_install_failure_rolls_back_and_retry(tmp_path,stage,file_db):
    c=conn(tmp_path/'rollback.sqlite' if file_db else ':memory:')
    try:
        c.execute('PRAGMA user_version=2');c.execute('CREATE TABLE unrelated(x TEXT)');c.execute("INSERT INTO unrelated VALUES ('keep')");c.commit()
        with pytest.raises(RuntimeError,match='synthetic schema-install failure'):install_schema(c,migrated_at_utc=TS,_fail_at=stage)
        assert not c.in_transaction and not schema_objects(c)
        assert c.execute('PRAGMA user_version').fetchone()==(2,)
        assert c.execute('SELECT * FROM unrelated').fetchall()==[('keep',)]
        install_schema(c,migrated_at_utc=TS);validate_schema(c)
    finally:c.close()


def test_partial_conflicting_schema_refused_without_loss():
    c=conn()
    try:
        c.execute('CREATE TABLE iot_boot(x)');c.execute('CREATE TABLE unrelated(x)');c.execute('INSERT INTO unrelated VALUES (9)');c.commit()
        before=schema_objects(c)
        with pytest.raises(SchemaError,match='partial or conflicting'): install_schema(c,migrated_at_utc=TS)
        assert schema_objects(c)==before and c.execute('SELECT * FROM unrelated').fetchall()==[(9,)] and not c.in_transaction
    finally:c.close()


def test_no_install_over_complete_or_temp_schema(c):
    before=schema_objects(c)
    with pytest.raises(SchemaError,match='partial or conflicting'):install_schema(c,migrated_at_utc=TS)
    assert schema_objects(c)==before
    c.execute('CREATE TEMP TABLE iot_fake(x)')
    with pytest.raises(SchemaError,match='temp'): install_schema(c,migrated_at_utc=TS)
    with pytest.raises(SchemaError,match='reference'):validate_schema(c)


@pytest.mark.parametrize('mutation',[
    'DROP TABLE iot_heartbeat',
    'ALTER TABLE iot_node RENAME COLUMN inventory_ref TO inventory_wrong',
    'DROP INDEX iot_one_active_boot',
    'DROP TRIGGER iot_boot_no_delete',
    'CREATE TABLE iot_unexpected(x)',
    'CREATE TRIGGER extra_trigger AFTER INSERT ON iot_boot BEGIN SELECT 1; END',
])
def test_schema_tampering_rejected(c,mutation):
    c.execute(mutation)
    with pytest.raises(SchemaError,match='reference'):validate_schema(c)


def test_altered_check_constraint_rejected():
    # Replace one table with a minimally altered CHECK and then inspect it;
    # this is not just a missing-name test.
    c=conn();install_schema(c,migrated_at_utc=TS)
    try:
        c.execute('DROP TABLE iot_schema_meta')
        sql=TABLES['iot_schema_meta'].replace("version=1", "version IN (1,2)")
        c.execute(sql)
        with pytest.raises(SchemaError,match='reference'):validate_schema(c)
    finally:c.close()


def test_wrong_metadata_with_schema_restored(c):
    trigger=c.execute("SELECT sql FROM sqlite_schema WHERE name='iot_schema_meta_immutable'").fetchone()[0]
    c.execute('DROP TRIGGER iot_schema_meta_immutable')
    c.execute('PRAGMA ignore_check_constraints=ON')
    c.execute('UPDATE iot_schema_meta SET version=2')
    c.execute(trigger);c.execute('PRAGMA ignore_check_constraints=OFF')
    with pytest.raises(SchemaError,match='metadata'):validate_schema(c)


def test_invalid_fk_existing_data_detected(c):
    c.commit();c.execute('PRAGMA foreign_keys=OFF')
    ins(c,'iot_tenant',**D,tenant_id='orphan',status='active');c.commit();c.execute('PRAGMA foreign_keys=ON')
    with pytest.raises(SchemaError,match='foreign key violations'):validate_schema(c)


def test_disabled_checks_rejected(c):
    c.execute('PRAGMA ignore_check_constraints=ON')
    with pytest.raises(SchemaError,match='CHECK constraints'):validate_schema(c)


def test_deployment_mode_and_single_environment(c):
    ins(c,'iot_deployment',**D,status='active',created_at_utc=TS)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_deployment',mode='physical',environment='x',status='active',created_at_utc=TS)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_deployment',mode='simulation',environment='x',status='active',created_at_utc=TS)
    validate_schema(c,expected_environment='test')
    with pytest.raises(SchemaError,match='environment'):validate_schema(c,expected_environment='other')


def test_node_tenant_plot_identity_and_null_constraints(c):
    setup(c)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_node',**D,node_id='main',tenant_id='t1',node_role='main',lifecycle='active',created_at_utc=TS)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_plot',**D,tenant_id='t2',farm_key='ft1',plot_key='p',status='active')
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_node',**D,node_id='x',tenant_id='t1',node_role='other',lifecycle='active',created_at_utc=TS)
    ins(c,'iot_channel',**D,node_id='main',channel_id='other',created_at_utc=TS)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_channel_revision',**D,node_id='main',binding_revision=1,channel_id='other',tenant_id='t2',farm_key='ft2',plot_key='p',verification_status='synthetic',status='enabled')
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_plot',**D,tenant_id='t1',farm_key='f',plot_key=None,status='active')
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_session',**D,node_id='main',session_id='x',boot_id=None,credential_version=1,binding_revision=1,state='active',created_at_utc=TS)


@pytest.mark.parametrize('rtype,window', [('pump','a'),('window','-'),('window','c'),('other','a')])
def test_invalid_resource_window_combinations(c,rtype,window):
    setup(c)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_resource_binding',**D,node_id='main',binding_revision=1,tenant_id='t1',farm_key='ft1',plot_key='p',resource_type=rtype,resource_key='bad',window_id=window,status='enabled')


def test_distinct_window_a_b_and_no_camera_capabilities(c):
    setup(c)
    for window in ('a','b'):
        ins(c,'iot_resource_binding',**D,node_id='main',binding_revision=1,tenant_id='t1',farm_key='ft1',plot_key='p',resource_type='window',resource_key='vent_v1:["ft1","p","'+window+'"]' ,window_id=window,status='enabled')
        ins(c,'iot_resource_grant',**D,node_id='main',binding_revision=1,resource_type='window',resource_key='vent_v1:["ft1","p","'+window+'"]' ,grant_kind='window_resource',status='active')
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_resource_binding',**D,node_id='main',binding_revision=1,tenant_id='t1',farm_key='ft1',plot_key='p',resource_type='window',resource_key='vent_v1: ["ft1", "p", "a"]' ,window_id='a',status='enabled')
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_resource_binding',**D,node_id='camera',binding_revision=1,tenant_id='t1',farm_key='ft1',plot_key='p',resource_type='pump',resource_key='v1:["ft1","p"]' ,window_id='-',status='enabled')
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_resource_grant',**D,node_id='camera',binding_revision=1,resource_type='pump',resource_key='v1:["ft1","p"]' ,grant_kind='pump_resource',status='active')
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_node_grant',**D,node_id='main',binding_revision=1,grant_kind='camera_capture',status='active')
    ins(c,'iot_node_grant',**D,node_id='camera',binding_revision=1,grant_kind='camera_capture',status='active')


def test_active_boot_and_session_uniqueness_and_replace(c):
    setup(c)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_boot',**D,node_id='main',boot_id='boot2',state='active',created_at_utc=TS,cursor_manifest_version=1)
    ins(c,'iot_boot',**D,node_id='main',boot_id='boot2',state='blocked',created_at_utc=TS,cursor_manifest_version=1)
    with pytest.raises(sqlite3.IntegrityError):c.execute("UPDATE OR REPLACE iot_boot SET state='active' WHERE boot_id='boot2'")
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_session',**D,node_id='main',session_id='session2',boot_id='boot1',credential_version=1,binding_revision=1,state='active',created_at_utc=TS)
    ins(c,'iot_session',**D,node_id='main',session_id='session2',boot_id='boot1',credential_version=1,binding_revision=1,state='revoked',created_at_utc=TS)
    with pytest.raises(sqlite3.IntegrityError):c.execute("UPDATE OR REPLACE iot_session SET state='active' WHERE session_id='session2'")
    assert c.execute('SELECT count(*) FROM iot_boot').fetchone()==(2,)
    assert c.execute('SELECT count(*) FROM iot_session').fetchone()==(2,)


@pytest.mark.parametrize('bad',[-1,MAX_SAFE+1,1.5])
def test_revision_and_sequence_bounds(c,bad):
    setup(c)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_binding_revision',**D,node_id='main',binding_revision=bad,tenant_id='t1',status='superseded',created_at_utc=TS)
    with pytest.raises(sqlite3.IntegrityError):event(c,sequence=bad)


def test_sequence_and_revision_boundary_values(c):
    setup(c)
    ins(c,'iot_binding_revision',**D,node_id='main',binding_revision=0,tenant_id='t1',status='superseded',created_at_utc=TS)
    ins(c,'iot_binding_revision',**D,node_id='main',binding_revision=MAX_SAFE,tenant_id='t1',status='superseded',created_at_utc=TS)
    event(c,sequence=0,event_id='zero');event(c,sequence=MAX_SAFE,event_id='maximum')
    assert c.execute('SELECT sequence FROM iot_event ORDER BY sequence').fetchall()==[(0,),(MAX_SAFE,)]


def test_event_uniqueness_across_boot_and_stream(c):
    setup(c);event(c)
    with pytest.raises(sqlite3.IntegrityError):event(c,stream='heartbeat',kind='heartbeat',sequence=0,farm_key=None,plot_key=None)
    ins(c,'iot_boot',**D,node_id='main',boot_id='boot2',state='blocked',created_at_utc=TS,cursor_manifest_version=1)
    ins(c,'iot_stream_cursor',**D,node_id='main',boot_id='boot2',stream='telemetry',initialized_at_utc=TS)
    ins(c,'iot_session',**D,node_id='main',session_id='session2',boot_id='boot2',credential_version=1,binding_revision=1,state='revoked',created_at_utc=TS)
    with pytest.raises(sqlite3.IntegrityError):event(c,boot_id='boot2',session_id='session2',sequence=2)


@pytest.mark.parametrize('overrides',[
    {'stream':'heartbeat','kind':'telemetry'},
    {'session_id':'missing'}, {'binding_revision':2}, {'boot_id':'missing'},
    {'farm_key':None}, {'plot_key':None}, {'tenant_id':'t2','farm_key':'ft2'},
    {'content_sha256':'G'*64},{'raw_utf8':b''}, {'protocol_version':'f01-msg/2.0'},
])
def test_event_required_references_and_values(c,overrides):
    setup(c)
    with pytest.raises(sqlite3.IntegrityError):event(c,**overrides)


def test_missing_cursor_explicit(c):
    setup(c)
    ins(c,'iot_boot',**D,node_id='main',boot_id='boot2',state='blocked',created_at_utc=TS,cursor_manifest_version=1)
    ins(c,'iot_session',**D,node_id='main',session_id='session2',boot_id='boot2',credential_version=1,binding_revision=1,state='revoked',created_at_utc=TS)
    with pytest.raises(sqlite3.IntegrityError):event(c,boot_id='boot2',session_id='session2')


def test_observation_scope_and_channel_fk(c):
    setup(c);event(c)
    with pytest.raises(sqlite3.IntegrityError):obs(c,channel_id='missing')
    with pytest.raises(sqlite3.IntegrityError):obs(c,tenant_id='t2',farm_key='ft2')
    with pytest.raises(sqlite3.IntegrityError):obs(c,farm_key='different')
    with pytest.raises(sqlite3.IntegrityError):obs(c,binding_revision=2)
    with pytest.raises(sqlite3.IntegrityError):obs(c,sequence=2)
    obs(c)
    assert c.execute('SELECT quality,wire_value FROM iot_observation').fetchone()==('fault',0.0)


def test_observation_profile_pair_quality_and_numeric_domain(c):
    setup(c);event(c)
    with pytest.raises(sqlite3.IntegrityError):obs(c,quality=None)
    with pytest.raises(sqlite3.IntegrityError):obs(c,wire_value=float('inf'))
    with pytest.raises(sqlite3.IntegrityError):obs(c,calibration_profile_id='p')
    with pytest.raises(sqlite3.IntegrityError):obs(c,normalization_status='supported',normalized_value=1,normalized_unit='C')
    obs(c,normalization_status='supported',normalized_value=1,normalized_unit='C',calibration_profile_id='p',calibration_profile_version='1')


def test_history_identity_immutability_and_replacement(c):
    setup(c);event(c);obs(c)
    for statement in ["DELETE FROM iot_boot", "DELETE FROM iot_event", "UPDATE iot_node SET tenant_id='t2'", "UPDATE iot_boot SET boot_id='reused'", "UPDATE iot_event SET content_sha256='x'", "UPDATE iot_observation SET quality='ok'", "DELETE FROM iot_plot"]:
        with pytest.raises(sqlite3.IntegrityError):c.execute(statement)
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT OR REPLACE INTO iot_boot(mode,environment,node_id,boot_id,state,created_at_utc,cursor_manifest_version) VALUES ('simulation','test','main','boot1','active','now',1)")
    assert c.execute('SELECT count(*) FROM iot_event').fetchone()==(1,)
    assert c.execute('SELECT quality FROM iot_observation').fetchone()==('fault',)
    c.execute("UPDATE iot_boot SET state='superseded' WHERE boot_id='boot1'")
    assert c.execute("SELECT state FROM iot_boot WHERE boot_id='boot1'").fetchone()==('superseded',)


@pytest.mark.parametrize('environment',['bad space','-first','é', 'x'*129,'has\x00null',''])
def test_environment_identifier_rejected(c,environment):
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_deployment',mode='simulation',environment=environment,status='active',created_at_utc=TS)


@pytest.mark.parametrize('key,window', [
    ('vent_v1:["ft1","p"]','a'),
    ('vent_v1:["ft1","p","b"]','a'),
    ('vent_v1:["ft1","other","a"]','a'),
    ('vent_v1:[null,"p","a"]','a'),
    ('vent_v1:not-json','a'),
])
def test_window_key_structural_scope_and_no_legacy_mapping(c,key,window):
    setup(c)
    with pytest.raises(sqlite3.IntegrityError):
        ins(c,'iot_resource_binding',**D,node_id='main',binding_revision=1,tenant_id='t1',farm_key='ft1',plot_key='p',resource_type='window',resource_key=key,window_id=window,status='enabled')


def test_heartbeat_fk_and_history(c):
    setup(c)
    event(c,stream='heartbeat',kind='heartbeat',sequence=9,event_id='hb',farm_key=None,plot_key=None)
    v=dict(**D,node_id='main',boot_id='boot1',stream='heartbeat',sequence=9,binding_revision=1,status='online',sent_at_wire=TS,sent_at_utc=TS,received_at_utc=TS)
    ins(c,'iot_heartbeat',**v)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_heartbeat',**{**v,'sequence':10})
    with pytest.raises(sqlite3.IntegrityError):c.execute("UPDATE iot_heartbeat SET status='online'")
    validate_schema(c,expected_environment='test')


def test_gap_ranges_and_audit_are_immutable(c):
    setup(c)
    gap=dict(**D,node_id='main',boot_id='boot1',stream='telemetry',first_missing=0,last_missing=2,detected_by_sequence=3,detected_at_utc=TS)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_sequence_gap',**{**gap,'last_missing':3})
    ins(c,'iot_sequence_gap',**gap)
    ins(c,'iot_registry_audit',audit_id='audit1',**D,node_id='main',action='enrolled',actor_ref='synthetic-actor',occurred_at_utc=TS,details_json='{}')
    for sql in ('DELETE FROM iot_sequence_gap','UPDATE iot_registry_audit SET details_json="{}"'):
        with pytest.raises(sqlite3.IntegrityError):c.execute(sql)


def test_attempt_optional_event_reference_is_complete_and_fk_backed(c):
    setup(c);event(c)
    fields=dict(attempt_id='attempt1',**D,received_at_utc=TS,disposition='duplicate',reason_code='same',accepted_event_key='event1',accepted_node_id='main',accepted_boot_id='boot1',accepted_stream='telemetry',accepted_sequence=1)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_ingest_attempt',**{**fields,'attempt_id':'partial','accepted_sequence':None})
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_ingest_attempt',**{**fields,'attempt_id':'missing','accepted_sequence':2})
    ins(c,'iot_ingest_attempt',**fields)
    ins(c,'iot_ingest_attempt',attempt_id='rejected',**D,received_at_utc=TS,disposition='rejected',reason_code='invalid')
    with pytest.raises(sqlite3.IntegrityError):c.execute("UPDATE iot_ingest_attempt SET reason_code='changed'")


def test_column_and_trigger_ddl_match_and_fk_on_all_tables(c):
    assert set(TABLES)=={row[0] for row in c.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name LIKE 'iot_%'")}
    for table_name in set(TABLES)-{'iot_schema_meta','iot_deployment'}:
        assert c.execute(f'PRAGMA foreign_key_list({table_name})').fetchall(),table_name
    validate_schema(c)


def test_missing_registry_parents_and_nullable_audit_scope(c):
    setup(c)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_registry_audit',audit_id='x',**D,node_id='missing',action='change',actor_ref='actor',occurred_at_utc=TS,details_json='{}')
    ins(c,'iot_registry_audit',audit_id='deployment-audit',**D,node_id=None,action='created',actor_ref='actor',occurred_at_utc=TS,details_json='{}')
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_channel_grant',**D,node_id='main',binding_revision=1,channel_id='missing',grant_kind='telemetry_channel',status='active')
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_resource_grant',**D,node_id='main',binding_revision=1,resource_type='pump',resource_key='missing',grant_kind='pump_resource',status='active')


def test_unsupported_grants_and_invalid_cursor(c):
    setup(c)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_channel_grant',**D,node_id='main',binding_revision=1,channel_id='temp',grant_kind='camera_capture',status='active')
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_resource_grant',**D,node_id='main',binding_revision=1,resource_type='pump',resource_key='v1:["ft1","p"]',grant_kind='window_resource',status='active')
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_stream_cursor',**D,node_id='main',boot_id='boot1',stream='commands',initialized_at_utc=TS)


def test_iot_rows_and_unrelated_rows_still_validate(c):
    setup(c);event(c);obs(c)
    c.execute('CREATE TABLE unrelated(id INTEGER PRIMARY KEY)')
    c.execute('INSERT INTO unrelated VALUES (1)')
    validate_schema(c,expected_environment='test')
    assert c.execute('PRAGMA foreign_key_check').fetchall()==[]


def test_disposable_file_reopen_validates_schema(tmp_path):
    path=tmp_path/'reopen.sqlite'
    a=conn(path)
    try:
        a.execute('PRAGMA user_version=2');install_schema(a,migrated_at_utc=TS)
        ins(a,'iot_deployment',**D,status='active',created_at_utc=TS);a.commit()
    finally:a.close()
    b=conn(path)
    try:
        before=schema_objects(b);validate_schema(b,expected_environment='test')
        assert schema_objects(b)==before and b.execute('PRAGMA user_version').fetchone()==(2,)
        b.execute('DROP INDEX iot_event_scope_receipt')
        with pytest.raises(SchemaError,match='reference'):validate_schema(b)
    finally:b.close()


def test_profile_and_hash_sql_types(c):
    setup(c)
    with pytest.raises(sqlite3.IntegrityError):event(c,content_sha256=b'a'*64)
    event(c)
    with pytest.raises(sqlite3.IntegrityError):obs(c,calibration_profile_id='p'*513,calibration_profile_version='v1')


def test_inconsistent_deployment_data_rejected(c):
    ins(c,'iot_deployment',**D,status='active',created_at_utc=TS)
    trigger=c.execute("SELECT sql FROM sqlite_schema WHERE name='iot_deployment_immutable'").fetchone()[0]
    c.execute('DROP TRIGGER iot_deployment_immutable')
    c.execute('PRAGMA ignore_check_constraints=ON')
    c.execute("UPDATE iot_deployment SET mode='physical'")
    c.execute(trigger);c.execute('PRAGMA ignore_check_constraints=OFF')
    with pytest.raises(SchemaError,match='deployment profile'):validate_schema(c)


@pytest.mark.parametrize('timestamp',['','now','2026-02-30T00:00:00Z','2026-01-01T00:00:00+02:00','2026-01-01T00:00:00-00:00',None])
def test_invalid_migration_utc_rejected(timestamp):
    c=conn()
    try:
        with pytest.raises(SchemaError,match='UTC'):install_schema(c,migrated_at_utc=timestamp)
        assert not schema_objects(c) and not c.in_transaction
    finally:c.close()


def test_or_replace_event_id_does_not_remove_history(c):
    setup(c);event(c)
    values=(D['mode'],D['environment'],'main','boot1','heartbeat',2,'event1','f01-msg/3.0','a'*64,'session1',1,1,'t1',None,None,'heartbeat',b'{}',TS,'accepted')
    with pytest.raises(sqlite3.IntegrityError):
        c.execute('INSERT OR REPLACE INTO iot_event(mode,environment,node_id,boot_id,stream,sequence,event_id,protocol_version,content_sha256,session_id,credential_version,binding_revision,tenant_id,farm_key,plot_key,kind,raw_utf8,received_at_utc,disposition) VALUES ('+','.join('?' for _ in values)+')',values)
    assert c.execute('SELECT event_id,stream FROM iot_event').fetchall()==[('event1','telemetry')]


def test_heartbeat_optional_plot_must_be_both_or_neither(c):
    setup(c)
    event(c,stream='heartbeat',kind='heartbeat',sequence=1,event_id='hb0',farm_key=None,plot_key=None)
    event(c,stream='heartbeat',kind='heartbeat',sequence=2,event_id='hb1',farm_key='ft1',plot_key='p')
    with pytest.raises(sqlite3.IntegrityError):event(c,stream='heartbeat',kind='heartbeat',sequence=3,event_id='hb2',farm_key='ft1',plot_key=None)


def test_validation_supports_sqlite_row_factory(c):
    c.row_factory=sqlite3.Row
    validate_schema(c)


def test_missing_binding_and_active_binding_replace_rejected(c):
    setup(c)
    ins(c,'iot_channel',**D,node_id='main',channel_id='aux',created_at_utc=TS)
    with pytest.raises(sqlite3.IntegrityError):
        ins(c,'iot_channel_revision',**D,node_id='main',binding_revision=999,channel_id='aux',tenant_id='t1',farm_key='ft1',plot_key='p',verification_status='synthetic',status='enabled')
    with pytest.raises(sqlite3.IntegrityError):
        ins(c,'iot_session',**D,node_id='main',session_id='missing-binding',boot_id='boot1',credential_version=1,binding_revision=999,state='revoked',created_at_utc=TS)
    ins(c,'iot_binding_revision',**D,node_id='main',binding_revision=2,tenant_id='t1',status='revoked',created_at_utc=TS)
    with pytest.raises(sqlite3.IntegrityError):c.execute("UPDATE OR REPLACE iot_binding_revision SET status='active' WHERE node_id='main' AND binding_revision=2")
    assert c.execute("SELECT binding_revision FROM iot_binding_revision WHERE node_id='main' AND status='active'").fetchall()==[(1,)]


def test_malformed_migration_timestamp_in_metadata_is_rejected(c):
    trigger=c.execute("SELECT sql FROM sqlite_schema WHERE name='iot_schema_meta_immutable'").fetchone()[0]
    c.execute('DROP TRIGGER iot_schema_meta_immutable')
    c.execute("UPDATE iot_schema_meta SET migrated_at_utc='not-a-timestamp'")
    c.execute(trigger)
    with pytest.raises(SchemaError,match='metadata'):validate_schema(c)


@pytest.mark.parametrize('rtype,window,prefix,overhead', [('pump','-','v1:',11),('window','a','vent_v1:',20)])
def test_resource_key_f01_maximum_and_matching_grants(c,rtype,window,prefix,overhead):
    import json
    from iot.f01_contracts import _resource, ContractRejected
    setup(c)
    farm='f'*(4096-overhead); plot='p'
    ins(c,'iot_plot',**D,tenant_id='t1',farm_key=farm,plot_key=plot,status='active')
    parts=[farm,plot]+([] if rtype=='pump' else [window])
    key=prefix+json.dumps(parts,ensure_ascii=False,separators=(',',':'))
    assert len(key)==4096 and len(key)>512
    assert _resource(rtype,key,require_scope=True).resource_key==key
    ins(c,'iot_resource_binding',**D,node_id='main',binding_revision=1,tenant_id='t1',farm_key=farm,plot_key=plot,resource_type=rtype,resource_key=key,window_id=window,status='enabled')
    ins(c,'iot_resource_grant',**D,node_id='main',binding_revision=1,resource_type=rtype,resource_key=key,grant_kind='pump_resource' if rtype=='pump' else 'window_resource',status='active')
    assert c.execute('SELECT length(resource_key) FROM iot_resource_grant').fetchone()==(4096,)
    farm2=farm+'f'; key2=prefix+json.dumps([farm2,plot]+([] if rtype=='pump' else [window]),ensure_ascii=False,separators=(',',':'))
    ins(c,'iot_plot',**D,tenant_id='t1',farm_key=farm2,plot_key=plot,status='active')
    with pytest.raises(ContractRejected):_resource(rtype,key2,require_scope=True)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_resource_binding',**D,node_id='main',binding_revision=1,tenant_id='t1',farm_key=farm2,plot_key=plot,resource_type=rtype,resource_key=key2,window_id=window,status='enabled')
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_resource_grant',**D,node_id='main',binding_revision=1,resource_type=rtype,resource_key=key2,grant_kind='pump_resource' if rtype=='pump' else 'window_resource',status='active')


def test_resource_f01_nul_scope_and_noncanonical_encoding(c):
    import json
    from iot.f01_contracts import _resource, ContractRejected
    setup(c);farm='farm\x00tail';plot='p'
    key='v1:'+json.dumps([farm,plot],ensure_ascii=False,separators=(',',':'))
    _resource('pump',key,require_scope=True)
    ins(c,'iot_plot',**D,tenant_id='t1',farm_key=farm,plot_key=plot,status='active')
    ins(c,'iot_resource_binding',**D,node_id='main',binding_revision=1,tenant_id='t1',farm_key=farm,plot_key=plot,resource_type='pump',resource_key=key,window_id='-',status='enabled')
    ins(c,'iot_resource_grant',**D,node_id='main',binding_revision=1,resource_type='pump',resource_key=key,grant_kind='pump_resource',status='active')
    # Legacy SQLite json_extract truncates at NUL; an equal prefix is not equal scope.
    wrong='vent_v1:'+json.dumps(['farm\x00wrong',plot,'a'],ensure_ascii=False,separators=(',',':'))
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_resource_binding',**D,node_id='main',binding_revision=1,tenant_id='t1',farm_key=farm,plot_key=plot,resource_type='window',resource_key=wrong,window_id='a',status='enabled')
    noncanonical='vent_v1: '+json.dumps([farm,plot,'a'],ensure_ascii=False)
    with pytest.raises(ContractRejected):_resource('window',noncanonical,require_scope=True)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_resource_binding',**D,node_id='main',binding_revision=1,tenant_id='t1',farm_key=farm,plot_key=plot,resource_type='window',resource_key=noncanonical,window_id='a',status='enabled')


@pytest.mark.parametrize('digest', ['a'*63,'a'*65,'A'*64,'g'*64,'a'*64+'\x00hidden',b'a'*64])
def test_digest_bad_sql_event_and_optional_attempt(c,digest):
    setup(c)
    with pytest.raises(sqlite3.IntegrityError):event(c,content_sha256=digest)
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_ingest_attempt',attempt_id='bad',**D,content_sha256=digest,received_at_utc=TS,disposition='rejected',reason_code='bad')


def test_good_and_nullable_digest_sql(c):
    setup(c);event(c,content_sha256='abcdef0123456789'*4)
    ins(c,'iot_ingest_attempt',attempt_id='no-digest',**D,content_sha256=None,received_at_utc=TS,disposition='rejected',reason_code='bad')
    ins(c,'iot_ingest_attempt',attempt_id='has-digest',**D,content_sha256='a'*64,received_at_utc=TS,disposition='rejected',reason_code='bad')


@pytest.mark.parametrize('field', ['node_id','session_id','boot_id','event_id'])
def test_optional_attempt_identifier_nul_rejected(c,field):
    setup(c)
    values=dict(attempt_id='bad-id',**D,received_at_utc=TS,disposition='rejected',reason_code='bad')
    values[field]='ok\0hidden'
    with pytest.raises(sqlite3.IntegrityError):ins(c,'iot_ingest_attempt',**values)


@pytest.mark.parametrize('field,value', [('calibration_profile_id','id\0hidden'),('calibration_profile_version','v1\0hidden')])
def test_optional_profile_identity_nul_rejected(c,field,value):
    setup(c);event(c)
    values={'calibration_profile_id':'id','calibration_profile_version':'v1'};values[field]=value
    with pytest.raises(sqlite3.IntegrityError):obs(c,**values)
