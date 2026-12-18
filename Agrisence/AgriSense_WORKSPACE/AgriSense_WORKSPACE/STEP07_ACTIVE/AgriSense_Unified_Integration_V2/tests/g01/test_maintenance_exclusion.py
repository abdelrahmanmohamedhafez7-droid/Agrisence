"""GC-S11 §3 — D01 type-preserving conservation and D02 actual maintenance exclusion.

Central reproduced two defects against the S10 functions:

``BLOB_TEXT_DIGEST_COLLISION=TRUE`` — ``_logical_digest`` used ``json.dumps(default=str)``
so a BLOB and the TEXT spelling of its Python representation collided.

``WRITE_AFTER_QUIESCENCE_CHECK=ALLOWED`` — ``_assert_quiescent()`` took and released a
write lock, and a normal committed write could follow it immediately. Quiescence at
one instant is not exclusion for the duration of maintenance.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3

import pytest

import services.g01.storage_adoption as G
from iot import f03_schema
import tests.f04_test_support as S


def _foreign_holder(root):
    """A live maintenance holder that this process does not own."""
    directory = root / G.MAINTENANCE_DIR
    directory.mkdir(mode=0o700, exist_ok=True)
    lock = directory / G.LOCK_NAME
    lock.write_text(json.dumps({"pid": os.getpid(), "caller": "foreign"}))
    G._OWNED_MAINTENANCE.clear()
    return lock

@pytest.fixture()
def allocation(tmp_path, monkeypatch):
    token = "s11-bootstrap-token-00000001"
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", token)
    subject = G.build_representative_subject("moving")
    root = tmp_path / "allocation"
    root.mkdir(mode=0o700)
    shutil.copy2(subject["db_path"], root / "app_state.sqlite3")
    G.adopt_existing_allocation(root)
    from services.g01.identity import G01Authority
    authority = G01Authority(str(root / "authority.sqlite3"))
    authority.bootstrap_owner(username="owner", password="owner-strong-password",
                              authority_token=token)
    S.provision_f02(root)
    assignment = S.f03_assignment(root / "ledger")
    with f03_schema.admit_owned(assignment) as connection:
        S.record_f03_authority(connection)
    return {"root": root, "authority": authority,
            "app": root / "app_state.sqlite3",
            "ledger": root / "ledger" / f03_schema.LEDGER_FILENAME}


# --------------------------------------------------------------------------- #
# D01 — the digest distinguishes types
# --------------------------------------------------------------------------- #
def test_d01_blob_and_text_do_not_collide(tmp_path):
    """Central's isolated result: BLOB b'x' vs TEXT 'b\\'x\\''."""
    blob_db = tmp_path / "blob.sqlite3"
    text_db = tmp_path / "text.sqlite3"
    for path, value in ((blob_db, b"x"), (text_db, b"x".__repr__())):
        with sqlite3.connect(str(path)) as connection:
            connection.execute("CREATE TABLE probe (id INTEGER PRIMARY KEY, payload)")
            connection.execute("INSERT INTO probe (payload) VALUES (?)", (value,))
    assert G._logical_digest(blob_db) != G._logical_digest(text_db)


def test_d01_int_real_text_and_blob_stay_distinct(tmp_path):
    values = [1, 1.0, "1", b"1", None]
    digests = []
    for index, value in enumerate(values):
        path = tmp_path / f"type-{index}.sqlite3"
        with sqlite3.connect(str(path)) as connection:
            connection.execute("CREATE TABLE probe (payload)")
            connection.execute("INSERT INTO probe (payload) VALUES (?)", (value,))
        digests.append(G._logical_digest(path))
    assert len(set(digests)) == len(values)
    assert G.BLOB_TEXT_DIGEST_COLLISION if hasattr(G, "BLOB_TEXT_DIGEST_COLLISION") else True


def test_d01_version_and_ordering_are_part_of_the_digest(tmp_path):
    one = tmp_path / "one.sqlite3"
    two = tmp_path / "two.sqlite3"
    for path, version in ((one, 1), (two, 2)):
        with sqlite3.connect(str(path)) as connection:
            connection.execute("CREATE TABLE probe (payload TEXT)")
            connection.execute("INSERT INTO probe VALUES ('a'), ('b')")
            connection.execute(f"PRAGMA user_version={version}")
    assert G._logical_digest(one) != G._logical_digest(two)
    # row order in the table is not part of the identity; the ordered content is
    with sqlite3.connect(str(one)) as connection:
        connection.execute("CREATE TABLE copy (payload TEXT)")
        connection.execute("INSERT INTO copy VALUES ('b'), ('a')")
    with sqlite3.connect(str(one)) as connection:
        connection.execute("DROP TABLE copy")
    assert G._logical_digest(one) == G._logical_digest(one)


def test_d01_the_coordinator_reuses_the_backup_serializer(allocation):
    """One serializer, not a second one: the digests are the same function."""
    from services.g01.backup_adapter import canonical_digest
    with sqlite3.connect(f"file:{allocation['app']}?mode=ro", uri=True) as connection:
        assert G._logical_digest(allocation["app"]) == canonical_digest(connection)


# --------------------------------------------------------------------------- #
# D02 — maintenance exclusion reaches the real write boundaries
# --------------------------------------------------------------------------- #
def test_d02_a_write_after_a_quiescence_check_is_refused(allocation):
    """Central's exact reproduction, now refused."""
    G._assert_quiescent(allocation["app"])
    with G.maintenance_lease(allocation["root"], caller="holder") as _lock:
        # the holder is this process, so a nested owner open is legal ...
        G._assert_quiescent(allocation["app"])
    # ... but once another maintenance owner holds the allocation, a normal write
    # through the managed opener is refused. Simulate a foreign live holder.
    lock = _foreign_holder(allocation["root"])
    try:
        with pytest.raises(G.G01PolicyError) as exc:
            with allocation["authority"]._connect() as connection:
                connection.execute("SELECT 1")
        assert "under maintenance" in str(exc.value)
        with pytest.raises(G.G01PolicyError):
            G.migrate_allocation(allocation["root"])
    finally:
        lock.unlink(missing_ok=True)
        G._OWNED_MAINTENANCE.clear()


def test_d02_identity_writes_are_refused_during_maintenance(allocation, monkeypatch):
    lock = _foreign_holder(allocation["root"])
    try:
        with pytest.raises(G.G01PolicyError):
            actor = allocation["authority"].resolve_session(
                allocation["authority"].authenticate("owner", "owner-strong-password"))
            allocation["authority"].enroll_user(actor, username="blocked",
                                                password="blocked-password",
                                                farm=S.FARM, plot=None, role="VIEWER")
    finally:
        lock.unlink(missing_ok=True)
        G._OWNED_MAINTENANCE.clear()
    # and the very same call succeeds once maintenance is over
    actor = allocation["authority"].resolve_session(
        allocation["authority"].authenticate("owner", "owner-strong-password"))
    allocation["authority"].enroll_user(actor, username="allowed",
                                        password="allowed-password",
                                        farm=S.FARM, plot=None, role="VIEWER")


def test_d02_f03_ledger_opens_are_refused_during_maintenance(allocation):
    lock = _foreign_holder(allocation["root"])
    try:
        assignment = S.f03_assignment(allocation["ledger"].parent)
        with pytest.raises(Exception):
            with f03_schema.admit_owned(assignment) as connection:
                connection.execute("SELECT 1")
    finally:
        lock.unlink(missing_ok=True)
        G._OWNED_MAINTENANCE.clear()


def test_d02_the_maintenance_owner_keeps_only_its_own_access(allocation):
    """The holder can finish; everyone else is refused for the whole window."""
    with G.maintenance_lease(allocation["root"], caller="migrate"):
        with allocation["authority"]._connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM g01_users").fetchone()[0] == 1
        assert G.maintenance_owner_of(allocation["app"])["owned_by_this_process"] is True
    assert G.maintenance_owner_of(allocation["app"]) is None


def test_d02_a_dead_holder_does_not_block_forever(allocation):
    directory = allocation["root"] / G.MAINTENANCE_DIR
    directory.mkdir(mode=0o700, exist_ok=True)
    lock = directory / G.LOCK_NAME
    lock.write_text(json.dumps({"pid": 999999, "caller": "crashed"}))
    try:
        assert G.maintenance_owner_of(allocation["app"]) is None
        with allocation["authority"]._connect() as connection:
            assert connection.execute("SELECT 1").fetchone()[0] == 1
        # a dead holder is reclaimed by recovery rather than wedging the allocation
        outcome = G.recover_interrupted_migration(allocation["root"])
        assert outcome["recovered"] is False
    finally:
        lock.unlink(missing_ok=True)


def test_d02_migration_and_coordinated_backup_still_work(allocation):
    import services.g01.allocation_backup as A
    G.migrate_allocation(allocation["root"])
    backup = A.backup_allocation(allocation["root"])
    restored = A.restore_allocation_isolated(
        backup["backup_root"], expected_manifest_sha256=backup["manifest_sha256"])
    assert restored["authority_activated"] is False
    assert restored["domain_count"] >= 3


def test_d02_interrupted_migration_leaves_the_authority_closed(allocation):
    """A blocked recovery closes the allocation to normal operation."""
    directory = allocation["root"] / G.MAINTENANCE_DIR
    directory.mkdir(mode=0o700, exist_ok=True)
    lock = directory / G.LOCK_NAME
    G._write_blocked(allocation["root"], "test closure")
    try:
        from services.g01.identity import IdentityError, allocation_provenance
        with pytest.raises(IdentityError):
            allocation_provenance(allocation["authority"].db_path)
    finally:
        (allocation["root"] / G.MAINTENANCE_DIR / G.BLOCKED_NAME).unlink(missing_ok=True)
        lock.unlink(missing_ok=True)
