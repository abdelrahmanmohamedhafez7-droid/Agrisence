"""Actual ordinary-admission guard for the future durable recovery journal."""
import hashlib
import json
import os
import pytest
from iot import f03_schema as schema
from test_f04_owner_stop_admission import world


def _journal():
    e={'authorization_id':'1'*64,'authority_sha256':'2'*64,'review_sha256':'3'*64,
       'state_sha256':'4'*64,'baseline_sha256':'5'*64,'intent_sha256':'6'*64,
       'previous_sha256':'0'*64,'action':'recover_ownership_only'}
    e['entry_sha256']=hashlib.sha256(json.dumps(e,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
    return {'format':'f03-reviewed-recovery-journal/1','phase':'complete','entries':[e]}


def _write(root, data):
    path=root/schema.RECOVERY_JOURNAL
    path.write_bytes(data if isinstance(data,bytes) else json.dumps(data).encode())
    path.chmod(0o600)
    return path


def test_absence_preserves_ordinary_admission(world):
    _,owner,_,_,_,_=world; assignment=owner.assignment;owner.close()
    with schema.admit_owned(assignment): pass


@pytest.mark.parametrize('variant', ['intent','missing-audit','bad-digest','unknown','duplicate-key','public-mode'])
def test_incomplete_or_malformed_journal_blocks_ordinary_admission(world,variant):
    _,owner,_,_,_,_=world; assignment=owner.assignment; owner.close(); j=_journal()
    if variant=='intent': j['phase']='intent'
    if variant=='missing-audit': j['entries']=[]
    if variant=='bad-digest': j['entries'][0]['entry_sha256']='0'*64
    if variant=='unknown': j['format']='unknown'
    data=b'{"format":"x","format":"y"}' if variant=='duplicate-key' else j
    path=_write(assignment.root,data)
    if variant=='public-mode':path.chmod(0o644)
    with pytest.raises(schema.OwnershipRecordError,match='recovery journal'):
        schema.admit_owned(assignment)
    assert path.exists()


def test_valid_audit_does_not_bypass_active_record(world):
    _,owner,_,_,_,_=world; assignment=owner.assignment;owner.close()
    j=_journal(); _write(assignment.root,j)
    # Synthetic existing clean record tests only the guard; no recovery is performed.
    record=assignment.root/schema.OWNERSHIP_RECORD
    obj=json.loads(record.read_bytes()); obj['recovery_journal_tail']=j['entries'][-1]['entry_sha256']
    record.write_text(json.dumps(obj))
    with schema.admit_owned(assignment): pass
    assert json.loads(record.read_bytes())['recovery_journal_tail']==j['entries'][-1]['entry_sha256']
    # A complete audit only removes the journal's veto. ACTIVE is still refused.
    record=assignment.root/schema.OWNERSHIP_RECORD
    obj=json.loads(record.read_bytes()); obj['state']='active';record.write_text(json.dumps(obj))
    with pytest.raises(schema.OwnershipRecordError,match='ACTIVE'):
        schema.admit_owned(assignment)


def test_symlink_journal_refused(world,tmp_path):
    _,owner,_,_,_,_=world; assignment=owner.assignment;owner.close()
    target=tmp_path/'other';target.write_text('{}');target.chmod(0o600)
    (assignment.root/schema.RECOVERY_JOURNAL).symlink_to(target)
    with pytest.raises(schema.OwnershipRecordError,match='recovery journal'):
        schema.admit_owned(assignment)


def test_missing_or_unbound_completed_journal_is_refused(world):
    _,owner,_,_,_,_=world; assignment=owner.assignment;owner.close()
    path=_write(assignment.root,_journal())
    with pytest.raises(schema.OwnershipRecordError,match='binding'):
        schema.admit_owned(assignment)
    record=assignment.root/schema.OWNERSHIP_RECORD
    obj=json.loads(record.read_bytes());obj['recovery_journal_tail']=_journal()['entries'][-1]['entry_sha256']
    record.write_text(json.dumps(obj));path.unlink()
    with pytest.raises(schema.OwnershipRecordError,match='binding'):
        schema.admit_owned(assignment)


def test_null_binding_is_not_legacy_absence(world):
    _,owner,_,_,_,_=world; assignment=owner.assignment;owner.close()
    record=assignment.root/schema.OWNERSHIP_RECORD
    obj=json.loads(record.read_bytes());obj['recovery_journal_tail']=None
    record.write_text(json.dumps(obj))
    with pytest.raises(schema.OwnershipRecordError,match='invalid ownership binding'):
        schema.admit_owned(assignment)
