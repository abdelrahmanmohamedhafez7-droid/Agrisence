"""B1-B6 storage feasibility probes against source-derived nonempty fixtures."""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import textwrap
import time
from pathlib import Path

from feasibility.common import isolation
from feasibility.fixtures import builders
from feasibility.storage import migration_experiment as mig
from feasibility.tests.support import SyntheticDatabaseTest


class HistoricalPreservationTests(SyntheticDatabaseTest):
    """B1: complete ordered logical records must survive the isolated plan."""

    def test_greenhouse_nonempty_history_is_preserved_and_reopens(self):
        conn, path, before = self.build_greenhouse("gh-preserve.sqlite3")
        self.assertGreater(len(before["tables"]["irrigation_events"]["rows"]), 0)
        self.assertGreater(len(before["tables"]["vent_simulation_operations"]["rows"]), 0)
        conn.execute("BEGIN IMMEDIATE")
        result = mig.apply_greenhouse_plan(conn)
        conn.commit()
        self.assertTrue(result["light_migrated"])
        self.assertEqual(result["reconciliation_seeded"], 1)
        verdict = mig.greenhouse_v2_invariants(conn, before)
        self.assertTrue(verdict["preserved"], verdict)
        conn.close()

        reopened, att = self.reopen_db(path, purpose="greenhouse_reopen")
        again = mig.greenhouse_v2_invariants(reopened, before)
        self.assertTrue(again["preserved"], again)
        self.assertEqual(reopened.execute("PRAGMA user_version").fetchone()[0], 2)
        self.assertEqual(reopened.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(reopened.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_iot_v1_history_is_preserved_by_additive_shadow_plan(self):
        conn, path, before = self.build_iot("iot-preserve.sqlite3")
        # R1 fixture adds tenant-b state; historical CP01 fixture had 2/1.
        self.assertEqual(len(before["tables"]["iot_event"]["rows"]), 3)
        self.assertEqual(len(before["tables"]["iot_observation"]["rows"]), 2)
        conn.execute("BEGIN IMMEDIATE")
        result = mig.apply_iot_shadow_plan(conn)
        conn.commit()
        self.assertFalse(result["already_applied"])
        verdict = mig.iot_shadow_invariants(conn, before)
        self.assertTrue(verdict["preserved"], verdict)
        schema = mig.expected_source_schema_objects(conn)
        self.assertTrue(schema["exact"], schema)
        conn.close()
        reopened, _ = self.reopen_db(path, purpose="iot_reopen")
        self.assertTrue(mig.iot_shadow_invariants(reopened, before)["preserved"])

    def test_preservation_controls_detect_tampering(self):
        conn, _, before = self.build_greenhouse("gh-tamper.sqlite3")
        conn.execute("BEGIN IMMEDIATE")
        mig.apply_greenhouse_plan(conn)
        conn.commit()
        conn.execute("UPDATE irrigation_events SET payload='{\"delivered_ml\":999}' WHERE event_id='evt-irrig-0001'")
        conn.commit()
        verdict = mig.greenhouse_v2_invariants(conn, before)
        self.assertFalse(verdict["preserved"])
        self.assertTrue(any("irrigation_events" in p for p in verdict["problems"]))


class ConstraintTests(SyntheticDatabaseTest):
    """B2: FK, uniqueness, scope, cross-tenant and deletion restrictions."""

    def setUp(self):
        self.conn, _, self.before = self.build_iot("iot-constraints.sqlite3")
        self.conn.execute("BEGIN IMMEDIATE")
        mig.apply_iot_shadow_plan(self.conn)
        self.conn.commit()
        from feasibility.authorization import model
        model.seed_principal_scope(self.conn, "user-a", "tenant-a", "farm-a", "plot-1", "owner")
        model.seed_device_ownership(self.conn, "node-main-1", "tenant-a", "farm-a", "plot-1")
        self.conn.commit()
        self.assertEqual(self.conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def _rejected(self, sql, params=()):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(sql, params)
        self.conn.rollback()

    def test_foreign_keys_enabled_on_every_connection(self):
        fresh, att = isolation.connect_synthetic(
            isolation.assign_database(self.private_root, "fk-check.sqlite3"),
            self.private_root, purpose="constraint_fk_check",
            test_identity=self.id())
        self.addCleanup(self._close_db, fresh)
        self.assertEqual(fresh.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        self.assertEqual(att["foreign_keys"], 1)

    def test_required_scope_foreign_key(self):
        self._rejected(
            "INSERT INTO a6_g01_principal_scope VALUES('simulation','a6lab','user-x','tenant-a',"
            "'farm-a','no-such-plot','viewer','active','2026-01-01T00:00:00Z')")

    def test_cross_tenant_plot_binding_rejected(self):
        # farm-b/plot-9 belongs to tenant-b; binding it to tenant-a must fail.
        self._rejected(
            "INSERT INTO a6_g01_device_ownership VALUES('simulation','a6lab','node-main-1','tenant-a',"
            "'farm-b','plot-9','active','2026-01-01T00:00:00Z')")

    def test_invalid_device_owner_rejected(self):
        self._rejected(
            "INSERT INTO a6_g01_device_ownership VALUES('simulation','a6lab','no-such-node','tenant-a',"
            "'farm-a','plot-1','active','2026-01-01T00:00:00Z')")

    def test_membership_uniqueness(self):
        self._rejected(
            "INSERT INTO a6_g01_principal_scope VALUES('simulation','a6lab','user-a','tenant-a',"
            "'farm-a','plot-1','viewer','active','2026-01-01T00:00:00Z')")

    def test_role_check_constraint(self):
        self._rejected(
            "INSERT INTO a6_g01_principal_scope VALUES('simulation','a6lab','user-r','tenant-a',"
            "'farm-a','plot-1','superuser','active','2026-01-01T00:00:00Z')")

    def test_existing_historical_delete_restriction(self):
        self._rejected("DELETE FROM iot_event WHERE event_id='evt-iot-0001'")
        self._rejected("DELETE FROM iot_observation")
        self._rejected("DELETE FROM iot_registry_audit")

    def test_rejected_writes_leave_durable_state_unchanged(self):
        before = builders.logical_snapshot(self.conn)
        try:
            self.conn.execute(
                "INSERT INTO a6_g01_device_ownership VALUES('simulation','a6lab','node-main-1','tenant-a',"
                "'farm-b','plot-9','active','2026-01-01T00:00:00Z')")
        except sqlite3.IntegrityError:
            self.conn.rollback()
        after = builders.logical_snapshot(self.conn)
        self.assertEqual(builders.digest_snapshot(before), builders.digest_snapshot(after))


class TransactionRollbackTests(SyntheticDatabaseTest):
    """B3: explicit transaction, injected failures, durable state after reopen."""

    def test_application_exception_rolls_back_all_migration_steps(self):
        conn, path, before = self.build_greenhouse("gh-rollback.sqlite3")
        conn.execute("BEGIN IMMEDIATE")
        with self.assertRaises(mig.MigrationError):
            mig.apply_greenhouse_plan(conn, fail_at="after_light_copy")
        conn.rollback()
        after = builders.logical_snapshot(conn)
        self.assertEqual(builders.digest_snapshot(before), builders.digest_snapshot(after))
        conn.close()
        reopened, _ = self.reopen_db(path, purpose="rollback_reopen")
        self.assertEqual(builders.digest_snapshot(builders.logical_snapshot(reopened)),
                         builders.digest_snapshot(before))
        self.assertEqual(reopened.execute("PRAGMA user_version").fetchone()[0], 1)

    def test_failure_after_reconciliation_leaves_no_partial_state(self):
        conn, _, before = self.build_greenhouse("gh-rollback2.sqlite3")
        conn.execute("BEGIN IMMEDIATE")
        with self.assertRaises(mig.MigrationError):
            mig.apply_greenhouse_plan(conn, fail_at="after_reconciliation")
        conn.rollback()
        after = builders.logical_snapshot(conn)
        self.assertEqual(builders.digest_snapshot(before), builders.digest_snapshot(after))
        self.assertNotIn("vent_legacy_reconciliation", after["tables"])
        self.assertEqual([r[1] for r in conn.execute("PRAGMA table_info(light_samples)")],
                         ["kind", "timestamp_utc", "payload", "created_at"])

    def test_commit_is_required_for_durability(self):
        conn, path, _ = self.build_greenhouse("gh-uncommitted.sqlite3")
        conn.execute("BEGIN IMMEDIATE")
        mig.apply_greenhouse_plan(conn)
        # Simulate a process that exits without commit/close via rollback.
        conn.rollback()
        conn.close()
        reopened, _ = self.reopen_db(path, purpose="commit_required_reopen")
        self.assertEqual(reopened.execute("PRAGMA user_version").fetchone()[0], 1)
        self.assertNotIn("vent_legacy_reconciliation",
                         {r[0] for r in reopened.execute("SELECT name FROM sqlite_schema WHERE type='table'")})


class ProcessInterruptionTests(SyntheticDatabaseTest):
    def test_subprocess_interruption_before_commit_leaves_legacy_state(self):
        conn, path, before = self.build_greenhouse("gh-interrupt.sqlite3")
        conn.close()
        worker = Path(__file__).resolve().parents[1] / "storage" / "interrupt_worker.py"
        env = {
            "PATH": "/usr/bin:/bin", "LC_ALL": "C", "PYTHONHASHSEED": "0",
            "A6_PRIVATE_ROOT": str(self.private_root),
            isolation.ACCOUNTING_ENV: os.environ[isolation.ACCOUNTING_ENV],
            isolation.ATTESTATION_ENV: os.environ[isolation.ATTESTATION_ENV],
            "A6_EXECUTED_CANDIDATE": os.environ.get("A6_EXECUTED_CANDIDATE", "unknown"),
            isolation.OBSERVATION_DIR_ENV: os.environ.get(
                isolation.OBSERVATION_DIR_ENV, ""),
            isolation.RUNNER_PID_ENV: str(os.getpid()),
        }
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(worker), str(path), str(self.private_root), "greenhouse"],
            capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(proc.returncode, 23, proc.stderr)
        reopened, _ = self.reopen_db(path, purpose="interruption_reopen")
        after = builders.logical_snapshot(reopened)
        self.assertEqual(builders.digest_snapshot(after), builders.digest_snapshot(before))
        self.assertEqual(reopened.execute("PRAGMA user_version").fetchone()[0], 1)
        self.assertEqual(reopened.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertNotIn("vent_legacy_reconciliation", after["tables"])



class MigrationIdempotenceTests(SyntheticDatabaseTest):
    """B4: repeated application is a no-op; inconsistent partial state rejected."""

    def test_greenhouse_plan_twice_is_noop(self):
        conn, _, before = self.build_greenhouse("gh-idem.sqlite3")
        conn.execute("BEGIN IMMEDIATE"); first = mig.apply_greenhouse_plan(conn); conn.commit()
        snapshot1 = builders.logical_snapshot(conn)
        conn.execute("BEGIN IMMEDIATE"); second = mig.apply_greenhouse_plan(conn); conn.commit()
        snapshot2 = builders.logical_snapshot(conn)
        self.assertTrue(first["light_migrated"])
        self.assertFalse(second["light_migrated"])
        self.assertEqual(second["reconciliation_seeded"], 0)
        self.assertEqual(builders.digest_snapshot(snapshot1), builders.digest_snapshot(snapshot2))
        self.assertTrue(mig.greenhouse_v2_invariants(conn, before)["preserved"])

    def test_iot_shadow_plan_twice_is_noop(self):
        conn, _, before = self.build_iot("iot-idem.sqlite3")
        conn.execute("BEGIN IMMEDIATE"); mig.apply_iot_shadow_plan(conn); conn.commit()
        s1 = builders.logical_snapshot(conn)
        conn.execute("BEGIN IMMEDIATE"); second = mig.apply_iot_shadow_plan(conn); conn.commit()
        s2 = builders.logical_snapshot(conn)
        self.assertTrue(second["already_applied"])
        self.assertEqual(builders.digest_snapshot(s1), builders.digest_snapshot(s2))
        self.assertTrue(mig.iot_shadow_invariants(conn, before)["preserved"])

    def test_partial_iot_shadow_state_is_rejected(self):
        conn, _, _ = self.build_iot("iot-partial.sqlite3")
        conn.execute(mig.IOT_SHADOW_DDL[0])
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        with self.assertRaises(mig.MigrationError):
            mig.apply_iot_shadow_plan(conn)
        conn.rollback()
        self.assertIn("a6_g01_principal_scope",
                      {r[0] for r in conn.execute("SELECT name FROM sqlite_schema WHERE type='table'")})
        self.assertNotIn("a6_g01_migration_marker",
                         {r[0] for r in conn.execute("SELECT name FROM sqlite_schema WHERE type='table'")})

    def test_future_greenhouse_version_rejected(self):
        conn, _, _ = self.build_greenhouse("gh-future.sqlite3")
        conn.execute("PRAGMA user_version=99")
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        with self.assertRaises(mig.MigrationError):
            mig.apply_greenhouse_plan(conn)
        conn.rollback()
        self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 99)


class BackupRestoreTests(SyntheticDatabaseTest):
    """B5: online SQLite backup into a different private path + verification."""

    def test_nonempty_backup_restore_is_logically_equivalent(self):
        source, source_path, before = self.build_greenhouse("gh-backup-source.sqlite3")
        conn_result = mig.apply_greenhouse_plan(source)
        source.commit()
        self.assertTrue(conn_result["light_migrated"])
        expected = builders.logical_snapshot(source)
        expected_digest = builders.digest_snapshot(expected)

        restore_name = f"gh-restored-{self._testMethodName}.sqlite3"
        source.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        dest, restore_path, dest_att = self.backup_db(source, restore_name)
        try:
            pass
        finally:
            dest.close()
        restored, att = self.reopen_db(restore_path, purpose="restored_verification")
        self.assertEqual(dest_att["main_path"], str(restore_path))
        actual = builders.logical_snapshot(restored)
        self.assertEqual(builders.digest_snapshot(actual), expected_digest)
        self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(restored.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertNotEqual(att["inode"], Path(source_path).stat().st_ino)
        self.assertNotEqual(str(restore_path), str(source_path))
        # Reopened usable state: a further idempotent plan run changes nothing.
        before_second = builders.logical_snapshot(restored)
        restored.execute("BEGIN IMMEDIATE"); second = mig.apply_greenhouse_plan(restored); restored.commit()
        self.assertFalse(second["light_migrated"])
        self.assertEqual(builders.digest_snapshot(builders.logical_snapshot(restored)),
                         builders.digest_snapshot(before_second))

    def test_raw_copy_note_is_not_used_as_consistency_evidence(self):
        # This test records the deliberate design choice: the probe uses the
        # sqlite3 backup API. Raw file copying is not claimed consistent.
        source, _, _ = self.build_greenhouse("gh-backup-note.sqlite3")
        self.assertTrue(hasattr(source, "backup"))
        self.assertTrue(callable(source.backup))


class ConcurrencyTests(SyntheticDatabaseTest):
    """B6: independent connections, bounded waits, deterministic final state."""

    def test_concurrent_shadow_plan_single_winner(self):
        conn1, path, before = self.build_iot("iot-concurrent.sqlite3")
        conn2, att2 = isolation.connect_synthetic(
            path, self.private_root, timeout=2.0,
            purpose="concurrency_competitor", test_identity=self.id())
        self.addCleanup(self._close_db, conn2)
        conn1.execute("BEGIN IMMEDIATE")
        mig.apply_iot_shadow_plan(conn1)
        start = time.monotonic()
        try:
            conn2.execute("BEGIN IMMEDIATE")
            conn2.execute("SELECT count(*) FROM iot_node").fetchone()
            conn2.rollback()
            lock_observed = False
        except sqlite3.OperationalError as exc:
            lock_observed = "locked" in str(exc).lower()
        elapsed = time.monotonic() - start
        conn1.commit()
        self.assertLess(elapsed, 10.0)
        self.assertTrue(lock_observed, "expected bounded SQLITE_BUSY on concurrent writer")
        # The second connection now applies the plan after the winner commits.
        conn2.execute("BEGIN IMMEDIATE")
        result = mig.apply_iot_shadow_plan(conn2)
        conn2.commit()
        self.assertTrue(result["already_applied"])
        self.assertTrue(mig.iot_shadow_invariants(conn1, before)["preserved"])

    def test_unique_active_binding_enforced_across_connections(self):
        conn1, path, _ = self.build_iot("iot-unique.sqlite3")
        conn2, _ = isolation.connect_synthetic(
            path, self.private_root, timeout=2.0,
            purpose="active_binding_competitor", test_identity=self.id())
        self.addCleanup(self._close_db, conn2)
        # Otherwise valid competing revision/tenant for the same authoritative
        # node: the only applicable rejection is the one-active-binding rule.
        with self.assertRaises(sqlite3.IntegrityError) as caught:
            conn2.execute(
                "INSERT INTO iot_binding_revision VALUES('simulation','a6lab','node-main-1',2,"
                "'tenant-a','active','2026-01-02T00:00:00Z',NULL)")
        # The actual source trigger rejects a second active binding revision
        # with this specific causal message; the node and tenant both exist,
        # so no missing relationship explains the rejection.
        self.assertIn("active identity exists", str(caught.exception).lower())
        conn2.rollback()
        self.assertEqual(conn1.execute(
            "SELECT count(*) FROM iot_binding_revision WHERE status='active'").fetchone()[0], 2)
        self.assertEqual(conn1.execute(
            "SELECT tenant_id,binding_revision,status FROM iot_binding_revision").fetchall(),
            [("tenant-a", 1, "active"), ("tenant-b", 1, "active")])
        self.assertEqual(conn1.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_stale_authorization_state_is_re_evaluated(self):
        from feasibility.authorization import model
        conn1, path, _ = self.build_iot("iot-stale.sqlite3")
        conn1.execute("BEGIN IMMEDIATE"); mig.apply_iot_shadow_plan(conn1); conn1.commit()
        model.seed_principal_scope(conn1, "user-a", "tenant-a", "farm-a", "plot-1", "viewer")
        model.seed_device_ownership(conn1, "node-main-1", "tenant-a", "farm-a", "plot-1")
        conn1.commit()
        conn1.commit()
        principal = model.Principal("user-a", "human")
        claim = model.ResourceClaim("tenant-a", "farm-a", "plot-1")
        self.assertTrue(model.authorize_resource(conn1, principal, claim, "read").allowed)
        conn2, _ = isolation.connect_synthetic(
            path, self.private_root, timeout=2.0,
            purpose="stale_authorization_writer", test_identity=self.id())
        self.addCleanup(self._close_db, conn2)
        conn2.execute("BEGIN IMMEDIATE")
        conn2.execute("UPDATE a6_g01_principal_scope SET status='revoked' WHERE principal_ref='user-a'")
        conn2.commit()
        decision = model.authorize_resource(conn1, principal, claim, "read")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_MEMBERSHIP)


class CompositeTenantOwnershipTests(SyntheticDatabaseTest):
    """R02: composite authoritative node/tenant relationship is causal."""

    def setUp(self):
        self.conn, _, self.before = self.build_iot("iot-ownership.sqlite3")
        self.conn.execute("BEGIN IMMEDIATE")
        mig.apply_iot_shadow_plan(self.conn)
        self.conn.commit()
        from feasibility.authorization import model
        model.seed_device_ownership(self.conn, "node-main-1", "tenant-a", "farm-a", "plot-1")
        self.conn.commit()

    def test_valid_same_tenant_ownership_succeeds(self):
        from feasibility.authorization import model
        model.seed_device_ownership(self.conn, "node-cam-1", "tenant-a", "farm-a", "plot-1")
        self.conn.commit()
        row = self.conn.execute(
            "SELECT tenant_id,farm_key,plot_key,status FROM a6_g01_device_ownership "
            "WHERE node_id='node-cam-1'").fetchone()
        self.assertEqual(row, ("tenant-a", "farm-a", "plot-1", "active"))
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_noncolliding_cross_tenant_node_rejected_by_composite_fk(self):
        """node-cam-1 belongs to tenant-a in iot_node; tenant-b plot is valid.

        The row is otherwise valid and does not collide with the existing
        ownership primary key (node-main-1). Rejection must therefore be the
        composite authoritative (mode,environment,node_id,tenant_id) FK.
        """
        from feasibility.authorization import model
        before = builders.logical_snapshot(self.conn)
        with self.assertRaises(sqlite3.IntegrityError) as caught:
            model.seed_device_ownership(self.conn, "node-cam-1", "tenant-b", "farm-b", "plot-9")
        self.assertIn("FOREIGN KEY", str(caught.exception).upper())
        self.conn.rollback()
        after = builders.logical_snapshot(self.conn)
        self.assertEqual(builders.digest_snapshot(before), builders.digest_snapshot(after))
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM a6_g01_device_ownership WHERE node_id='node-cam-1'"
        ).fetchone()[0], 0)

    def test_duplicate_ownership_rejected_separately(self):
        from feasibility.authorization import model
        before = builders.logical_snapshot(self.conn)
        with self.assertRaises(sqlite3.IntegrityError) as caught:
            model.seed_device_ownership(self.conn, "node-main-1", "tenant-a", "farm-a", "plot-1")
        self.assertIn("UNIQUE", str(caught.exception).upper())
        self.conn.rollback()
        self.assertEqual(builders.digest_snapshot(builders.logical_snapshot(self.conn)),
                         builders.digest_snapshot(before))

    def test_missing_node_rejected(self):
        from feasibility.authorization import model
        with self.assertRaises(sqlite3.IntegrityError) as caught:
            model.seed_device_ownership(self.conn, "no-such-node", "tenant-a", "farm-a", "plot-1")
        self.assertIn("FOREIGN KEY", str(caught.exception).upper())
        self.conn.rollback()

    def test_missing_plot_rejected(self):
        from feasibility.authorization import model
        with self.assertRaises(sqlite3.IntegrityError) as caught:
            model.seed_device_ownership(self.conn, "node-cam-1", "tenant-a", "farm-a", "no-plot")
        self.assertIn("FOREIGN KEY", str(caught.exception).upper())
        self.conn.rollback()


class CompleteMigrationStateTests(SyntheticDatabaseTest):
    """R04: marker alone is never sufficient for already_applied."""

    def setUp(self):
        self.conn, _, self.before = self.build_iot("iot-structure.sqlite3")
        self.conn.execute("BEGIN IMMEDIATE")
        mig.apply_iot_shadow_plan(self.conn)
        self.conn.commit()

    def test_complete_valid_plan_idempotence_unchanged(self):
        s1 = builders.logical_snapshot(self.conn)
        self.conn.execute("BEGIN IMMEDIATE")
        result = mig.apply_iot_shadow_plan(self.conn)
        self.conn.commit()
        s2 = builders.logical_snapshot(self.conn)
        self.assertTrue(result["already_applied"])
        self.assertTrue(result["validated"])
        self.assertEqual(builders.digest_snapshot(s1), builders.digest_snapshot(s2))

    def test_marker_with_missing_table_rejected_unchanged(self):
        self.conn.execute("DROP TABLE a6_g01_device_ownership")
        self.conn.commit()
        before = builders.logical_snapshot(self.conn)
        self.conn.execute("BEGIN IMMEDIATE")
        with self.assertRaises(mig.MigrationError) as caught:
            mig.apply_iot_shadow_plan(self.conn)
        self.assertIn("shadow table set", str(caught.exception))
        self.conn.rollback()
        self.assertEqual(builders.digest_snapshot(builders.logical_snapshot(self.conn)),
                         builders.digest_snapshot(before))

    def test_marker_with_materially_malformed_schema_rejected(self):
        # Remove the tenant-consistent composite node relationship by
        # rebuilding the table without that foreign key, preserving marker and
        # table name. This is a real structural defect, not a missing table.
        self.conn.execute("PRAGMA foreign_keys=OFF")
        self.conn.execute("BEGIN IMMEDIATE")
        self.conn.execute("ALTER TABLE a6_g01_device_ownership RENAME TO a6_g01_device_ownership_old")
        self.conn.execute("""CREATE TABLE a6_g01_device_ownership (
            mode TEXT NOT NULL, environment TEXT NOT NULL, node_id TEXT NOT NULL,
            tenant_id TEXT NOT NULL, farm_key TEXT NOT NULL, plot_key TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('active','revoked')),
            enrolled_at_utc TEXT NOT NULL,
            PRIMARY KEY(mode,environment,node_id),
            FOREIGN KEY(mode,environment,tenant_id,farm_key,plot_key)
                REFERENCES iot_plot(mode,environment,tenant_id,farm_key,plot_key)
                ON UPDATE RESTRICT ON DELETE RESTRICT
        )""")
        self.conn.execute("DROP TABLE a6_g01_device_ownership_old")
        self.conn.commit()
        self.conn.execute("PRAGMA foreign_keys=ON")
        before = builders.logical_snapshot(self.conn)
        verdict = mig.validate_shadow_structure(self.conn)
        self.assertFalse(verdict["valid"])
        self.assertTrue(any("foreign-key relationship" in p for p in verdict["problems"]), verdict)
        self.conn.execute("BEGIN IMMEDIATE")
        with self.assertRaises(mig.MigrationError) as caught:
            mig.apply_iot_shadow_plan(self.conn)
        self.assertIn("complete shadow state invalid", str(caught.exception))
        self.conn.rollback()
        self.assertEqual(builders.digest_snapshot(builders.logical_snapshot(self.conn)),
                         builders.digest_snapshot(before))

    def test_missing_required_check_constraint_rejected(self):
        self.conn.execute("PRAGMA foreign_keys=OFF")
        self.conn.execute("BEGIN IMMEDIATE")
        self.conn.execute("ALTER TABLE a6_g01_principal_scope RENAME TO a6_g01_principal_scope_old")
        self.conn.execute("""CREATE TABLE a6_g01_principal_scope (
            mode TEXT NOT NULL, environment TEXT NOT NULL, principal_ref TEXT NOT NULL,
            tenant_id TEXT NOT NULL, farm_key TEXT NOT NULL, plot_key TEXT NOT NULL,
            role TEXT NOT NULL, status TEXT NOT NULL,
            created_at_utc TEXT NOT NULL,
            PRIMARY KEY(mode,environment,principal_ref,tenant_id,farm_key,plot_key),
            FOREIGN KEY(mode,environment,tenant_id,farm_key,plot_key)
                REFERENCES iot_plot(mode,environment,tenant_id,farm_key,plot_key)
                ON UPDATE RESTRICT ON DELETE RESTRICT
        )""")
        self.conn.execute("DROP TABLE a6_g01_principal_scope_old")
        self.conn.commit()
        self.conn.execute("PRAGMA foreign_keys=ON")
        verdict = mig.validate_shadow_structure(self.conn)
        self.assertFalse(verdict["valid"])
        self.assertTrue(any("CHECK" in p or "declared DDL" in p for p in verdict["problems"]), verdict)

    def test_partial_schema_without_marker_rejected(self):
        self.conn.execute("BEGIN IMMEDIATE")
        self.conn.execute("DROP TABLE a6_g01_migration_marker")
        self.conn.execute("DROP TABLE a6_g01_device_ownership")
        self.conn.commit()
        before = builders.logical_snapshot(self.conn)
        self.conn.execute("BEGIN IMMEDIATE")
        with self.assertRaises(mig.MigrationError):
            mig.apply_iot_shadow_plan(self.conn)
        self.conn.rollback()
        self.assertEqual(builders.digest_snapshot(builders.logical_snapshot(self.conn)),
                         builders.digest_snapshot(before))

    def test_unsupported_marker_version_rejected(self):
        self.conn.execute("BEGIN IMMEDIATE")
        self.conn.execute("UPDATE a6_g01_migration_marker SET version=2 WHERE plan='a6-g01-scope-shadow'")
        self.conn.commit()
        before = builders.logical_snapshot(self.conn)
        self.conn.execute("BEGIN IMMEDIATE")
        with self.assertRaises(mig.MigrationError) as caught:
            mig.apply_iot_shadow_plan(self.conn)
        self.assertIn("unsupported", str(caught.exception))
        self.conn.rollback()
        self.assertEqual(builders.digest_snapshot(builders.logical_snapshot(self.conn)),
                         builders.digest_snapshot(before))


if __name__ == "__main__":
    import unittest
    unittest.main()
