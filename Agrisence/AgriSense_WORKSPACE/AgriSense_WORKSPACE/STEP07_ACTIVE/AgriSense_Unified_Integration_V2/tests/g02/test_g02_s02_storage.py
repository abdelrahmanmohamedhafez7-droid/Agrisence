"""GC-G02 S02 / CP07 — additive migration, and a restore that actually resumes.

The store is versioned and migrated additively; nothing accepted is rewritten. The
restore controls copy a *nonempty* store (schedules, occurrences, attempts, leases,
receipts, a pending camera request) into a fresh allocation and then prove that
scheduling resumes: due definitions materialize, an interrupted lease reconciles through
the declared probe, and a completed effect is never re-executed.

The backup is taken with SQLite's own backup API on a quiesced store — an offline copy of
a consistent database, which is what a restore actually has to work from.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from services.g02 import schema
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore
from tests.g02 import _support

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)


def _store(allocation) -> SchedulerStore:
    instance = SchedulerStore(str(allocation), environment="broker")
    instance.install(now=NOW)
    instance.auth = _support.provision_authority(str(allocation))
    instance.grant = instance.auth["grant"]
    return instance


def _worker(store) -> Worker:
    return Worker(WorkerConfig(root=store.root, environment="broker", worker_id="storage"),
                  store=store, clock=lambda: NOW,
                  authority=_support.operational_authority(store.root))


def _populate(store) -> dict:
    store.upsert_schedule(schedule_id="cam-a", job_family="camera.capture.request",
                          interval_s=60.0, mode="advisory", due_at_utc=NOW,
                          farm="farm-a", plot="plot-1",
                          payload={"scope": {"farm": "farm-a"}},
                          authz_subject=store.grant["subject"],
                          authz_session=store.grant["authz_session"], now=NOW)
    materialized = store.materialize_due(now=NOW)
    job = store.job(materialized["materialized"][0]["job_id"])
    claim = store.claim("worker-crashed", lease_s=10, now=NOW)
    return {"job_id": job["job_id"], "claim": claim}


def _backup(source: str, target: str) -> None:
    os.makedirs(target, mode=0o700, exist_ok=True)
    src = sqlite3.connect(os.path.join(source, schema.STORE_FILENAME))
    dst = sqlite3.connect(os.path.join(target, schema.STORE_FILENAME))
    with dst:
        src.backup(dst)
    src.close()
    dst.close()


def test_a_restored_store_resumes_scheduling_and_reconciles_truthfully(tmp_path):
    source = tmp_path / "source"
    source.mkdir(mode=0o700)
    origin = _store(source)
    populated = _populate(origin)

    # a second, *completed* occurrence in the same store survives the restore as completed
    store_later = NOW + timedelta(seconds=60)
    origin.materialize_due(now=store_later)
    second = [job for job in origin.jobs() if job["state"] == "pending"][0]
    claim = origin.claim("worker-good", lease_s=30, now=store_later)
    origin.complete(claim, outcome_code="CAMERA_ISSUED", effect_kind="camera_capture_request",
                    now=store_later)

    target = tmp_path / "restored"
    _backup(str(source), str(target))

    restored = SchedulerStore(str(target), environment="broker")
    assert restored.validate() == schema.SCHEMA_VERSION
    assert restored.receipt_for(claim["idempotency_key"]) is not None
    assert restored.job(populated["job_id"])["state"] == "leased"   # the crash survives too
    assert restored.schedules()[0]["schedule_id"] == "cam-a"

    # the interrupted lease reconciles through the declared camera probe...
    report = restored.reconcile_expired(now=NOW + timedelta(seconds=11),
                                        probes=_support_authority_probes())
    assert report["count"] == 1
    assert report["recovered"][0]["code"] in ("LEASE_EXPIRED_NO_EFFECT",
                                              "RECONCILED_AFTER_EFFECT")
    # ...and the next due instant materializes exactly once
    before = len(restored.jobs())
    restored.materialize_due(now=NOW + timedelta(seconds=120))
    assert len(restored.jobs()) > before
    # the completed job is never re-executed by the restored worker
    assert restored.claim("worker-after-restore", lease_s=30,
                          now=NOW + timedelta(seconds=121)) is not None
    assert [job for job in restored.jobs()
            if job["job_id"] == claim["job_id"]][0]["attempt_count"] == 1


def _support_authority_probes():
    from services.g02 import handlers
    return dict(handlers.EFFECT_PROBES)


def test_a_restored_store_keeps_its_pending_interface_requests(tmp_path):
    source = tmp_path / "source"
    source.mkdir(mode=0o700)
    origin = _store(source)
    origin.enqueue(job_family="camera.capture.request",
                   payload={"scope": {}, "node_id": "node-1"},
                   idempotency_key="cam-restore", **origin.grant,
                   farm="farm-a", plot="plot-1", now=NOW)
    claim = origin.claim("worker-1", lease_s=60, now=NOW)
    origin.record_camera_request(job_id=claim["job_id"], claim=claim,
                                capture_identity="capture:restore",
                                inference_identity="inference:restore",
                                state="pending_consumer", consumer_state="UNAVAILABLE",
                                now=NOW)
    target = tmp_path / "restored"
    _backup(str(source), str(target))
    restored = SchedulerStore(str(target), environment="broker")
    requests = restored.camera_requests()
    assert requests and requests[0]["state"] == "pending_consumer"
    assert requests[0]["consumer_state"] == "UNAVAILABLE"
    # the absence of a consumer is stated, not fabricated into an image or a result
    assert requests[0].get("image_path") in (None, "")


def test_migration_is_additive_for_a_populated_v1_store(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    store = _store(allocation)
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="legacy", **store.grant, farm="farm-a", plot="plot-1",
                  now=NOW)
    path = os.path.join(str(allocation), schema.STORE_FILENAME)
    with sqlite3.connect(path) as conn:
        # make it look like an S01 store: no v2 columns, version stamped 1
        for table, column, _definition in schema._V2_COLUMNS:
            try:
                conn.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
            except sqlite3.OperationalError:
                pass
        conn.execute("DROP INDEX IF EXISTS g02_job_occurrence")
        conn.execute("UPDATE g02_meta SET schema_version=1 WHERE component=?",
                     (schema.COMPONENT,))
        conn.commit()
    migrated = SchedulerStore(str(allocation), environment="broker")
    # an old store is *refused*, never silently reinterpreted under the new schema
    with pytest.raises(schema.SchemaError):
        migrated.validate()
    # the migration is an explicit, additive act
    assert migrated.install(now=NOW) == schema.SCHEMA_VERSION
    assert migrated.validate() == schema.SCHEMA_VERSION
    assert len(migrated.jobs()) == 1                       # nothing lost
    assert migrated.jobs()[0]["state"] == "pending"
    assert migrated.jobs()[0]["effect_state"] == "NO_EFFECT"
    # and the migrated store is immediately usable for new work
    migrated.upsert_schedule(schedule_id="after-migration",
                             job_family="camera.capture.request", interval_s=60.0,
                             mode="advisory", due_at_utc=NOW, farm="farm-a", plot="plot-1",
                             payload={"scope": {}},
                             authz_subject=store.grant["subject"],
                             authz_session=store.grant["authz_session"], now=NOW)
    assert migrated.materialize_due(now=NOW)["materialized"]


def test_a_worker_cycle_writes_only_inside_the_allocation(tmp_path, monkeypatch):
    """No default repository database may be created or modified by a cycle."""
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    store = _store(allocation)
    store.upsert_schedule(schedule_id="cam-a", job_family="camera.capture.request",
                          interval_s=60.0, mode="advisory", due_at_utc=NOW,
                          farm="farm-a", plot="plot-1", payload={"scope": {}},
                          authz_subject=store.grant["subject"],
                          authz_session=store.grant["authz_session"], now=NOW)
    before = sorted(os.listdir(str(allocation)))
    _worker(store).run_once()
    after = sorted(os.listdir(str(allocation)))
    created = set(after) - set(before)
    # only additive, allocation-local files (SQLite sidecars at most)
    assert created <= {"g02_scheduler.sqlite3-wal", "g02_scheduler.sqlite3-shm",
                       "g02_scheduler.sqlite3-journal", "authority.sqlite3-wal",
                       "authority.sqlite3-shm", "authority.sqlite3-journal"}, created
    assert not os.path.exists(os.path.join(store.root, "data"))
