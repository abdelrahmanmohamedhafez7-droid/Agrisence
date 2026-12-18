"""GC-S12 §5 D01 and §6 D02 — causal controls for conservation and exclusion.

Central reproduced four defects against the published S11 candidate:

``BLOB_TEXT_DIGEST_COLLISION=TRUE``       ``json.dumps(default=str)`` collapsed types.
``DIFFERENT_DDL_SAME_DIGEST=TRUE``        a CHECK constraint was invisible to the digest.
``SAME_PROCESS_UNRELATED_THREAD_WRITE=ALLOWED``  ownership was keyed on the pid.
``MALFORMED_LOCK_ADMISSION=ALLOWED``      an unreadable lock proved nothing, so it admitted.
``PREEXISTING_CONNECTION_WRITE_DURING_LEASE=ALLOWED``  the check ran only before ``connect``.

Every control below exercises the *actual* authoritative consumers (the G01 identity
authority, the F03 owned ledger, the allocation coordinator) with real threads and real
independent processes. No foreign-lock fixture stands in for a causal claim: where the
control needs a live second party, a second process really holds the lease.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

import services.g01.storage_adoption as G
from services.g01.backup_adapter import digest_for_path
from iot import f03_schema
import tests.f04_test_support as S

REPO_ROOT = Path(__file__).resolve().parents[2]


def _repo_root() -> Path:
    return REPO_ROOT


def _child(code: str, *args: str, timeout: float = 60.0) -> subprocess.CompletedProcess:
    """Run a real independent process that imports this package."""
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(REPO_ROOT)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run([sys.executable, "-B", "-c", textwrap.dedent(code), *args],
                          cwd=str(REPO_ROOT), env=environment, timeout=timeout,
                          capture_output=True, text=True)


class _ProcessHolder:
    """A real second process holding the maintenance lease for a real interval."""

    def __init__(self, root: Path):
        self.root = root
        self.process = None

    def __enter__(self):
        environment = dict(os.environ)
        environment["PYTHONPATH"] = str(REPO_ROOT)
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        self.process = subprocess.Popen(
            [sys.executable, "-B", "-c", textwrap.dedent("""
                import sys, time
                import services.g01.storage_adoption as G
                with G.maintenance_lease(sys.argv[1], caller="second-process"):
                    print("HELD", flush=True)
                    time.sleep(30)
                """), str(self.root)],
            cwd=str(REPO_ROOT), env=environment, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True)
        assert self.process.stdout.readline().strip() == "HELD"
        return self

    def __exit__(self, *exc):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            self.process.wait(timeout=20)
        return False


@pytest.fixture()
def allocation(tmp_path, monkeypatch):
    token = "s12-bootstrap-token-00000001"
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


def _digests(root: Path) -> dict:
    return {name: G._logical_digest(path)
            for name, path in G.allocation_files(root).items()}


# --------------------------------------------------------------------------- #
# D01 — type-preserving conservation and real schema identity
# --------------------------------------------------------------------------- #
def _db(path: Path, statement: str, rows=()) -> Path:
    with sqlite3.connect(str(path)) as connection:
        connection.execute(statement)
        for row in rows:
            connection.execute(row[0], row[1])
    return path


def test_d01_blob_and_text_do_not_collide(tmp_path):
    """Central's isolated result: BLOB b'x' vs TEXT "b'x'"."""
    blob_db = _db(tmp_path / "blob.sqlite3",
                  "CREATE TABLE probe (id INTEGER PRIMARY KEY, payload)",
                  [("INSERT INTO probe (payload) VALUES (?)", (b"x",))])
    text_db = _db(tmp_path / "text.sqlite3",
                  "CREATE TABLE probe (id INTEGER PRIMARY KEY, payload)",
                  [("INSERT INTO probe (payload) VALUES (?)", (b"x".__repr__(),))])
    assert G._logical_digest(blob_db) != G._logical_digest(text_db)


def test_d01_every_distinct_type_is_distinct(tmp_path):
    values = [1, 1.0, "1", b"1", None]
    digests = []
    for index, value in enumerate(values):
        path = _db(tmp_path / f"type-{index}.sqlite3",
                   "CREATE TABLE probe (payload)",
                   [("INSERT INTO probe (payload) VALUES (?)", (value,))])
        digests.append(G._logical_digest(path))
    assert len(set(digests)) == len(values)


def test_d01_identical_content_in_different_insertion_order_agrees(tmp_path):
    """The S11 version asserted ``digest(one) == digest(one)`` — a tautology.

    This control uses two *distinct databases* holding the same logical content that
    was inserted in different orders: the digests must agree, and the row order in the
    physical file is genuinely different.
    """
    forward = _db(tmp_path / "forward.sqlite3", "CREATE TABLE probe (payload TEXT)",
                  [("INSERT INTO probe VALUES ('a'), ('b'), ('c')", ())])
    reverse = _db(tmp_path / "reverse.sqlite3", "CREATE TABLE probe (payload TEXT)",
                  [("INSERT INTO probe VALUES ('c'), ('b'), ('a')", ())])
    with sqlite3.connect(str(forward)) as connection:
        assert [row[0] for row in connection.execute("SELECT payload FROM probe")] == \
            ["a", "b", "c"]
    with sqlite3.connect(str(reverse)) as connection:
        assert [row[0] for row in connection.execute("SELECT payload FROM probe")] == \
            ["c", "b", "a"]
    assert G._logical_digest(forward) == G._logical_digest(reverse)
    # ... and a real content difference is still a difference
    changed = _db(tmp_path / "changed.sqlite3", "CREATE TABLE probe (payload TEXT)",
                  [("INSERT INTO probe VALUES ('a'), ('b'), ('d')", ())])
    assert G._logical_digest(forward) != G._logical_digest(changed)


def test_d01_different_ddl_is_a_different_identity(tmp_path):
    """Central's DIFFERENT_DDL_SAME_DIGEST, closed by the existing serializer."""
    constrained = _db(tmp_path / "constrained.sqlite3",
                      "CREATE TABLE probe (payload INTEGER CHECK (payload > 0))",
                      [("INSERT INTO probe VALUES (1)", ())])
    unconstrained = _db(tmp_path / "unconstrained.sqlite3",
                        "CREATE TABLE probe (payload INTEGER)",
                        [("INSERT INTO probe VALUES (1)", ())])
    assert G._logical_digest(constrained) != G._logical_digest(unconstrained)
    unique = _db(tmp_path / "unique.sqlite3",
                 "CREATE TABLE probe (payload INTEGER)",
                 [("INSERT INTO probe VALUES (1)", ()),
                  ("CREATE UNIQUE INDEX probe_unique ON probe (payload)", ())])
    assert G._logical_digest(unique) != G._logical_digest(unconstrained)
    # type affinity declared in the DDL is also an identity difference
    text_typed = _db(tmp_path / "text-typed.sqlite3",
                     "CREATE TABLE probe (payload TEXT)",
                     [("INSERT INTO probe VALUES ('1')", ())])
    assert G._logical_digest(text_typed) != G._logical_digest(unconstrained)


def test_d01_the_coordinator_reuses_the_single_serializer(allocation):
    """One serializer, not a second one: the coordinator's digest is the backup one."""
    from services.g01.backup_adapter import canonical_digest
    with sqlite3.connect(f"file:{allocation['app']}?mode=ro", uri=True) as connection:
        assert G._logical_digest(allocation["app"]) == canonical_digest(connection)


def test_d01_the_schema_identity_is_bound_into_snapshot_verification(allocation):
    """A snapshot whose DDL was altered no longer verifies: schema is part of identity."""
    record = {
        "schema": G.JOURNAL_SCHEMA,
        "digest_representation": G.CANONICAL_REPRESENTATION,
        "run_id": "run-schema-identity", "domains": []}
    snapshot_dir = allocation["root"] / G.MAINTENANCE_DIR / "snapshots" / record["run_id"]
    snapshot_dir.mkdir(parents=True, mode=0o700)
    domains = G.allocation_domains(allocation["root"])
    for relative, domain in domains.items():
        snapshot = snapshot_dir / relative.replace("/", "__")
        G._online_snapshot(domain["path"], snapshot)
        record["domains"].append({
            "path": relative, "domain": domain["domain"],
            "snapshot": str(snapshot.relative_to(allocation["root"])),
            "snapshot_sha256": G._file_sha256(snapshot),
            "logical_digest": G._logical_digest(snapshot)})
    G.verify_journal_snapshots(allocation["root"], record, domains)

    # add a real constraint to the snapshot: the rows are untouched, the identity is not.
    target = snapshot_dir / "app_state.sqlite3"
    with sqlite3.connect(str(target)) as connection:
        table = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchone()[0]
        column = connection.execute(
            f'PRAGMA table_info("{table}")').fetchone()[1]
        connection.execute(
            f'CREATE UNIQUE INDEX probe_snapshot_constraint ON '
            f'"{table}" ("{column}")')
    # content digest is unchanged by a constraint alone ...
    assert G._logical_digest(target) != record["domains"][0]["logical_digest"]
    # ... so verification refuses the altered snapshot rather than accepting it
    with pytest.raises(G.G01PolicyError):
        G.verify_journal_snapshots(allocation["root"], record, domains)


def test_d01_a_legacy_journal_is_recovered_never_discarded(allocation):
    """A pre-GC-S12 journal keeps its authority: verified as written, then recovered."""
    root = allocation["root"]
    before = _digests(root)
    domains = G.allocation_domains(root)
    run_id = "run-legacy-v3"
    snapshot_dir = root / G.MAINTENANCE_DIR / "snapshots" / run_id
    snapshot_dir.mkdir(parents=True, mode=0o700)
    entries = []
    for relative, domain in domains.items():
        snapshot = snapshot_dir / relative.replace("/", "__")
        G._online_snapshot(domain["path"], snapshot)
        entries.append({
            "path": relative, "domain": domain["domain"],
            "snapshot": str(snapshot.relative_to(root)),
            "snapshot_sha256": G._file_sha256(snapshot),
            # written the way the historical implementation wrote it (S11: v1)
            "logical_digest": digest_for_path(snapshot, "g01-canonical-v1")})
    journal = root / G.MAINTENANCE_DIR / G.JOURNAL_NAME
    journal.write_text(json.dumps({
        "schema": "g01-migration-journal-v3", "run_id": run_id,
        "started_utc": "2026-12-17T00:00:00Z", "phase": "SNAPSHOTS_VERIFIED",
        "domains": entries}))
    # the interrupted migration really diverged a domain (a row is gone)
    with sqlite3.connect(str(allocation["app"])) as connection:
        for (table,) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall():
            if connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]:
                connection.execute(
                    f'DELETE FROM "{table}" WHERE rowid = '
                    f'(SELECT MAX(rowid) FROM "{table}")')
                break
    assert G._logical_digest(allocation["app"]) != before["app_state.sqlite3"]

    outcome = G.recover_interrupted_migration(root)
    assert outcome["recovered"] is True
    assert outcome["legacy_digest"] is True
    assert outcome["journal_schema"] == "g01-migration-journal-v3"
    assert outcome["digest_representation"] == "g01-canonical-v1"
    assert "historical" in outcome["disposition"]
    assert not journal.exists()
    assert _digests(root) == before


def test_d01_a_legacy_journal_that_fails_verification_is_preserved(allocation):
    root = allocation["root"]
    domains = G.allocation_domains(root)
    run_id = "run-legacy-bad"
    snapshot_dir = root / G.MAINTENANCE_DIR / "snapshots" / run_id
    snapshot_dir.mkdir(parents=True, mode=0o700)
    entries = []
    for relative, domain in domains.items():
        snapshot = snapshot_dir / relative.replace("/", "__")
        G._online_snapshot(domain["path"], snapshot)
        entries.append({"path": relative, "domain": domain["domain"],
                        "snapshot": str(snapshot.relative_to(root)),
                        "snapshot_sha256": G._file_sha256(snapshot),
                        "logical_digest": digest_for_path(snapshot, "g01-canonical-v1")})
    journal = root / G.MAINTENANCE_DIR / G.JOURNAL_NAME
    journal.write_text(json.dumps({"schema": "g01-migration-journal-v3",
                                   "run_id": run_id, "domains": entries}))
    with open(snapshot_dir / "app_state.sqlite3", "r+b") as stream:
        stream.write(b"corrupt-legacy-snapshot")
    with pytest.raises(G.G01PolicyError):
        G.recover_interrupted_migration(root)
    # the unresolved journal is durable evidence: older schema is never a reason to drop it
    assert journal.is_file()
    assert G.recovery_blocked(root) is not None


# --------------------------------------------------------------------------- #
# D02 — operation-specific exclusion across real threads and processes
# --------------------------------------------------------------------------- #
def test_d02_same_process_unrelated_thread_is_refused(allocation):
    """Central's SAME_PROCESS_UNRELATED_THREAD_WRITE, now refused in the same process."""
    outcomes = []

    def attempt():
        try:
            with allocation["authority"]._connect() as connection:
                connection.execute("SELECT 1").fetchone()
            outcomes.append(("admitted", None))
        except G.G01PolicyError as exc:
            outcomes.append(("refused", str(exc)))

    with G.maintenance_lease(allocation["root"], caller="migrate"):
        thread = threading.Thread(target=attempt)
        thread.start()
        thread.join(timeout=30)
        assert outcomes and outcomes[0][0] == "refused", outcomes
        assert "maintenance_" in outcomes[0][1], outcomes[0][1]
        # the token is operation-scoped: a thread born inside the lease does not hold it
        assert G._MAINTENANCE_TOKEN.get() is not None

    attempt()
    assert outcomes[-1][0] == "admitted"


def test_d02_the_owner_operation_keeps_its_own_access(allocation):
    with G.maintenance_lease(allocation["root"], caller="migrate"):
        with allocation["authority"]._connect() as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM g01_users").fetchone()[0] == 1
        assert G.maintenance_owner_of(allocation["app"])["owned_by_this_operation"] is True
    assert G.maintenance_owner_of(allocation["app"]) is None
    with allocation["authority"]._connect() as connection:
        assert connection.execute("SELECT 1").fetchone()[0] == 1


def test_d02_an_independent_process_is_refused(allocation):
    with _ProcessHolder(allocation["root"]):
        completed = _child("""
            import json, sys
            from services.g01.identity import G01Authority
            try:
                authority = G01Authority(sys.argv[1])
                with authority._connect() as connection:
                    connection.execute("SELECT 1").fetchone()
                print(json.dumps({"admitted": True}))
            except Exception as exc:
                print(json.dumps({"admitted": False, "cause": str(exc)}))
            """, str(allocation["root"] / "authority.sqlite3"))
    assert completed.returncode == 0, completed.stderr[-800:]
    result = json.loads(completed.stdout.strip().splitlines()[-1])
    assert result["admitted"] is False
    assert "maintenance_in_progress" in result["cause"]


def test_d02_a_pre_existing_connection_blocks_maintenance_admission(allocation):
    """Central's PREEXISTING_CONNECTION_WRITE_DURING_LEASE: the lease cannot start."""
    opener = allocation["authority"].opens_ledger()
    with opener.managed_connection(str(allocation["authority"].db_path),
                                  operation_id="pre-existing") as connection:
        assert connection.execute("SELECT 1").fetchone()[0] == 1
        assert G.in_flight_operations(allocation["root"]) == 1
        with pytest.raises(G.G01PolicyError) as exc:
            with G.maintenance_lease(allocation["root"], caller="migrate"):
                pass
        assert "operations_in_flight" in str(exc.value)
        # the writer keeps its ability to write *because no exclusive lease was granted*:
        # exclusive admission is what protects the interval, not a raw-file trick
        assert G.maintenance_owner_of(allocation["app"]) is None
    assert G.in_flight_operations(allocation["root"]) == 0
    with G.maintenance_lease(allocation["root"], caller="migrate"):
        assert G.maintenance_owner_of(allocation["app"])["owned_by_this_operation"]


def test_d02_admission_cannot_race_a_registration(allocation):
    """Threads opening and closing while maintenance tries to admit: never both.

    Each authoritative open either drains before the lease or is refused by it, so no
    open is ever in flight inside the exclusive interval.
    """
    admitted = threading.Event()
    stop = threading.Event()
    opens_inside_window = []
    window = {}

    def worker():
        while not stop.is_set():
            try:
                with allocation["authority"]._connect() as connection:
                    connection.execute("SELECT 1").fetchone()
                    started, ended = window.get("start"), window.get("end")
                    if started and ended and started <= time.monotonic() <= ended:
                        opens_inside_window.append(time.monotonic())
            except G.G01PolicyError as exc:
                assert "maintenance_" in str(exc)
            except sqlite3.Error:
                pass

    workers = [threading.Thread(target=worker) for _ in range(4)]
    for thread in workers:
        thread.start()
    try:
        for _ in range(6):
            try:
                with G.maintenance_lease(allocation["root"], caller="race"):
                    window["start"] = time.monotonic()
                    assert G.in_flight_operations(allocation["root"]) == 0
                    time.sleep(0.02)
                    window["end"] = time.monotonic()
                admitted.set()
            except G.G01PolicyError as exc:
                assert "operations_in_flight" in str(exc)
    finally:
        stop.set()
        for thread in workers:
            thread.join(timeout=30)
    assert admitted.is_set(), "maintenance admission never succeeded"
    assert opens_inside_window == []


def test_d02_malformed_ownership_state_fails_closed(allocation):
    """An unreadable claim is treated as live: normal *and* maintenance are refused."""
    directory = allocation["root"] / G.MAINTENANCE_DIR
    directory.mkdir(mode=0o700, exist_ok=True)
    lock = directory / G.LOCK_NAME
    # GC-S13 §4: a record carrying pid+caller (and nothing else) is a KNOWN historical
    # format, not corruption, so it is exercised separately below. These bodies are
    # genuinely unreadable or genuinely unknown in shape.
    bodies = ["{not-json", "[]", json.dumps({"pid": os.getpid()}),
              json.dumps({"caller": "x", "operation_id": ""}),
              json.dumps({"pid": os.getpid(), "caller": "x", "extra": 1})]
    for body in bodies:
        lock.write_text(body)
        with pytest.raises(G.G01PolicyError) as normal:
            with allocation["authority"]._connect():
                pass
        assert "malformed_ownership_state" in str(normal.value)
        with pytest.raises(G.G01PolicyError) as maintenance:
            with G.maintenance_lease(allocation["root"], caller="migrate"):
                pass
        assert "malformed_ownership_state" in str(maintenance.value)
        # F03 sees the same boundary, with the same cause
        with pytest.raises(Exception) as ledger:
            with f03_schema.admit_owned(
                    S.f03_assignment(allocation["ledger"].parent)):
                pass
        assert "malformed_ownership_state" in str(ledger.value)
    lock.unlink()
    with allocation["authority"]._connect() as connection:
        assert connection.execute("SELECT 1").fetchone()[0] == 1


def test_d02_historical_ownership_record_is_a_known_claim_not_corruption(allocation):
    """GC-S13 §4: a pre-S12 record (pid/caller/at_utc) is honoured, not relabelled.

    A crashed historical migration left exactly that shape. Treating it as malformed
    would wedge every genuine historical allocation, so the record is read as a KNOWN
    older claim: a live holder refuses (same cause as any live holder), and a dead
    holder may only be reclaimed by the verified recovery path.
    """
    directory = allocation["root"] / G.MAINTENANCE_DIR
    directory.mkdir(mode=0o700, exist_ok=True)
    lock = directory / G.LOCK_NAME
    legacy = {"pid": os.getpid(), "caller": "migrate", "at_utc": "2026-01-01T00:00:00Z"}
    lock.write_text(json.dumps(legacy))
    state = G.read_maintenance_state(allocation["root"])
    assert state["state"] == "held"
    assert state["record_format"] == "g01-maintenance-record-v1"
    assert state["operation_id"] == f"legacy-{os.getpid()}-2026-01-01T00:00:00Z"
    with pytest.raises(G.G01PolicyError) as live:
        with G.maintenance_lease(allocation["root"], caller="migrate"):
            pass
    assert "maintenance_in_progress" in str(live.value)
    # a dead historical holder: refused for anyone but verified recovery. Liveness is
    # stubbed here because this control is about the RECORD FORMAT; real process death
    # is exercised by the SIGKILL control in test_cross_process_exclusion.py.
    dead = dict(legacy, pid=4242)
    lock.write_text(json.dumps(dead))
    original = G._pid_alive
    G._pid_alive = lambda pid: False
    try:
        with pytest.raises(G.G01PolicyError) as stale:
            with G.maintenance_lease(allocation["root"], caller="migrate",
                                     reclaim_dead=True):
                pass
        assert "dead_holder_requires_recovery" in str(stale.value)
        token = G._MAINTENANCE_TOKEN.set(G.RECOVERY_TOKEN)
        try:
            # the recovery path reclaims the stale claim and publishes its own
            with G.maintenance_lease(allocation["root"], caller="recovery",
                                     reclaim_dead=True):
                assert (allocation["root"] / G.MAINTENANCE_DIR / G.LOCK_NAME).exists()
        finally:
            G._MAINTENANCE_TOKEN.reset(token)
    finally:
        G._pid_alive = original
    state = G.read_maintenance_state(allocation["root"])
    assert state["state"] == "absent"


def test_d02_f03_ledger_is_refused_during_maintenance(allocation):
    outcomes = []

    def attempt():
        try:
            with f03_schema.admit_owned(S.f03_assignment(allocation["ledger"].parent)) as connection:
                connection.execute("SELECT 1").fetchone()
            outcomes.append(("admitted", None))
        except Exception as exc:  # noqa: BLE001 - the cause is the evidence
            outcomes.append(("refused", str(exc)))

    with G.maintenance_lease(allocation["root"], caller="migrate"):
        thread = threading.Thread(target=attempt)
        thread.start()
        thread.join(timeout=30)
    assert outcomes and outcomes[0][0] == "refused", outcomes
    assert "maintenance_" in outcomes[0][1]
    attempt()
    assert outcomes[-1][0] == "admitted"


def test_d02_f03_required_enforcement_cannot_silently_disappear(allocation, monkeypatch):
    """§6 D02-E: the S11 ``except ImportError: pass`` bypass is gone."""
    import builtins
    real_import = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name == "services.g01.storage_adoption" or name.endswith(".storage_adoption"):
            raise ImportError("simulated missing exclusion boundary")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded)
    with pytest.raises(f03_schema.F03SchemaError) as exc:
        with f03_schema.admit_owned(S.f03_assignment(allocation["ledger"].parent)):
            pass
    assert "refusing to admit an unguarded ledger" in str(exc.value)
    monkeypatch.setattr(builtins, "__import__", real_import)
    # the ledger itself was never touched by the refused admission
    assert allocation["ledger"].is_file()


def test_d02_a_crashed_holder_is_reclaimed_only_by_verified_recovery(allocation):
    """A real SIGKILLed holder leaves a stale claim; only recovery may reclaim it."""
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(REPO_ROOT)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    process = subprocess.Popen(
        [sys.executable, "-B", "-c", textwrap.dedent("""
            import sys, time
            import services.g01.storage_adoption as G
            with G.maintenance_lease(sys.argv[1], caller="to-be-killed"):
                print("HELD", flush=True)
                time.sleep(60)
            """), str(allocation["root"])],
        cwd=str(REPO_ROOT), env=environment, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True)
    assert process.stdout.readline().strip() == "HELD"
    process.send_signal(signal.SIGKILL)
    process.wait(timeout=30)

    state = G.read_maintenance_state(allocation["root"])
    assert state["state"] == "held" and state["alive"] is False
    # the dead holder does not wedge normal operation ...
    with allocation["authority"]._connect() as connection:
        assert connection.execute("SELECT 1").fetchone()[0] == 1
    # ... but reclamation is not an ordinary operation's privilege
    with pytest.raises(G.G01PolicyError) as refused:
        with G.maintenance_lease(allocation["root"], caller="migrate", reclaim_dead=True):
            pass
    assert "dead_holder_requires_recovery" in str(refused.value)
    token = G._MAINTENANCE_TOKEN.set(G.RECOVERY_TOKEN)
    try:
        with G.maintenance_lease(allocation["root"], caller="recovery", reclaim_dead=True):
            assert G.maintenance_owner_of(allocation["app"])["owned_by_this_operation"]
    finally:
        G._MAINTENANCE_TOKEN.reset(token)
    assert G.read_maintenance_state(allocation["root"])["state"] == "absent"


def test_d02_refusal_leaves_no_protected_mutation(allocation):
    before = _digests(allocation["root"])
    def authoritative_read():
        with allocation["authority"]._connect() as connection:
            connection.execute("SELECT 1").fetchone()

    with _ProcessHolder(allocation["root"]):
        for attempt in (authoritative_read,
                        lambda: G.migrate_allocation(allocation["root"]),
                        lambda: f03_schema.admit_owned(
                            S.f03_assignment(allocation["ledger"].parent))):
            with pytest.raises(G.G01PolicyError):
                attempt()
        # no journal exists, so recovery takes no lease and mutates nothing
        assert G.recover_interrupted_migration(allocation["root"])["recovered"] is False
    assert _digests(allocation["root"]) == before


def test_d02_a_refused_required_operation_is_accounted_not_lost(allocation):
    """§7: a rejected required operation must not disappear from the population."""
    from services.g01.sqlite_open_reconciliation import qualify_campaign
    opener = allocation["authority"].opens_ledger()
    observations, failures, stages = (len(opener.observations), len(opener.failures),
                                     len(opener.stage_failures))
    with _ProcessHolder(allocation["root"]):
        with pytest.raises(G.G01PolicyError):
            with opener.managed_connection(str(allocation["authority"].db_path),
                                           operation_id="required-authoritative-op") as connection:
                connection.execute("SELECT 1").fetchone()
    assert len(opener.observations) == observations + 1
    assert len(opener.failures) == failures + 1
    recorded = opener.observations[-1]
    assert recorded.outcome == "failed" and recorded.operation_id == \
        "required-authoritative-op"
    assert opener.failures[-1].kind == "G01PolicyError"
    assert any(stage.get("refusal") for stage in opener.stage_failures[stages:])
    # the campaign verdict is therefore NOT a pass: the refusal is visible in accounting
    approved = opener.declare_expected(operation_ids={"required-authoritative-op"},
                                       root_count=1, child_count=0)
    verdict = qualify_campaign(opener, expected=approved)
    assert verdict.ok is False
    # and the refusal really was a refusal, with its exact cause recorded
    causes = [stage["detail"] for stage in opener.stage_failures
              if stage.get("operation_id") == "required-authoritative-op"]
    assert causes and "maintenance_" in causes[0]


def test_d02_interrupted_migration_leaves_the_authority_closed(allocation):
    G._write_blocked(allocation["root"], "test closure")
    try:
        from services.g01.identity import IdentityError, allocation_provenance
        with pytest.raises(IdentityError):
            allocation_provenance(allocation["authority"].db_path)
    finally:
        (allocation["root"] / G.MAINTENANCE_DIR / G.BLOCKED_NAME).unlink(missing_ok=True)


def test_d02_migration_and_coordinated_backup_still_work(allocation):
    """§6 D02-F: the corrections conserve migration, rollback and backup semantics."""
    import services.g01.allocation_backup as A
    G.migrate_allocation(allocation["root"])
    backup = A.backup_allocation(allocation["root"])
    restored = A.restore_allocation_isolated(
        backup["backup_root"], expected_manifest_sha256=backup["manifest_sha256"])
    assert restored["authority_activated"] is False
    assert restored["domain_count"] >= 3
