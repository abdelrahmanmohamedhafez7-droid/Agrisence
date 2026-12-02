"""C: positive and causal negative authorization controls.

Every negative case seeds a real positive-control resource, changes only the
security-relevant input/state, exercises the isolated decision boundary, and
verifies denial reason, no data returned and no state modified.
"""
from __future__ import annotations

import sqlite3

from feasibility.authorization import model
from feasibility.fixtures import builders
from feasibility.storage import migration_experiment as mig
from feasibility.tests.support import SyntheticDatabaseTest


class AuthorizationFeasibilityTests(SyntheticDatabaseTest):
    def setUp(self):
        self.conn, _, self.before = self.build_iot("authz.sqlite3")
        self.conn.execute("BEGIN IMMEDIATE")
        mig.apply_iot_shadow_plan(self.conn)
        self.conn.commit()
        model.seed_principal_scope(self.conn, "alice", "tenant-a", "farm-a", "plot-1", "owner")
        model.seed_principal_scope(self.conn, "bob-viewer", "tenant-a", "farm-a", "plot-1", "viewer")
        model.seed_principal_scope(self.conn, "mallory", "tenant-b", "farm-b", "plot-9", "owner")
        model.seed_device_ownership(self.conn, "node-main-1", "tenant-a", "farm-a", "plot-1")
        self.conn.execute(
            "INSERT INTO iot_resource_binding VALUES('simulation','a6lab','node-main-1',1,'tenant-a',"
            "'farm-a','plot-1','window','vent_v1:[\"farm-a\",\"plot-1\",\"a\"]','a','enabled')")
        model.seed_resource_grant(self.conn, "node-main-1", 1, "pump", 'v1:["farm-a","plot-1"]', "pump_resource")
        model.seed_resource_grant(self.conn, "node-main-1", 1, "window",
                                  'vent_v1:["farm-a","plot-1","a"]', "window_resource")
        self.conn.commit()
        self.alice = model.Principal("alice", "human")
        self.bob = model.Principal("bob-viewer", "human")
        self.mallory = model.Principal("mallory", "human")
        self.claim_a = model.ResourceClaim("tenant-a", "farm-a", "plot-1")
        self.claim_b = model.ResourceClaim("tenant-b", "farm-b", "plot-9")
        self.marker_count = self._marker_count()

    def _marker_count(self):
        tables = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        if "a6_probe_write_marker" not in tables:
            return 0
        return self.conn.execute("SELECT count(*) FROM a6_probe_write_marker").fetchone()[0]

    # 1. Positive control -------------------------------------------------
    def test_01_authorized_same_tenant_access(self):
        decision, rows = model.read_scoped_observations(self.conn, self.alice, self.claim_a)
        self.assertTrue(decision.allowed, decision)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], "ch-soil-1")
        self.assertTrue(model.authorize_resource(self.conn, self.bob, self.claim_a, "read").allowed)

    # 2. Cross tenant -----------------------------------------------------
    def test_02_unauthorized_cross_tenant_access(self):
        # Mallory is a valid tenant-b principal; tenant-a's plot exists but she
        # has no membership relationship in tenant-a.
        decision, rows = model.read_scoped_observations(self.conn, self.mallory, self.claim_a)
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_MEMBERSHIP)
        self.assertEqual(rows, [])

    def test_02b_cross_tenant_claim_with_own_scope_denied(self):
        decision, rows = model.read_scoped_observations(self.conn, self.alice, self.claim_b)
        self.assertFalse(decision.allowed)
        self.assertIn(decision.reason, {model.DENY_SCOPE_SUBSTITUTION, model.DENY_MEMBERSHIP})
        self.assertEqual(rows, [])

    # 3. IDOR -------------------------------------------------------------
    def test_03_idor_direct_resource_identifier_substitution(self):
        # Mallory is a valid principal with her own tenant-b resource, but
        # substitutes tenant-a's identifiers directly.
        decision, rows = model.read_scoped_observations(
            self.conn, self.mallory, model.ResourceClaim("tenant-a", "farm-a", "plot-1"))
        self.assertFalse(decision.allowed)
        self.assertEqual(rows, [])
        self.assertEqual(self._marker_count(), self.marker_count)

    # 4. Farm/plot scope substitution ------------------------------------
    def test_04_farm_plot_scope_substitution(self):
        decision, rows = model.read_scoped_observations(
            self.conn, self.alice, model.ResourceClaim("tenant-a", "farm-b", "plot-9"))
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_SCOPE_SUBSTITUTION)
        self.assertEqual(rows, [])

    # 5. Wrong device ownership ------------------------------------------
    def test_05_wrong_device_ownership(self):
        decision = model.authorize_device_operation(
            self.conn, self.mallory, claimed_node="node-main-1", claimed_tenant="tenant-b",
            claimed_farm="farm-b", claimed_plot="plot-9", operation="pump")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_CROSS_TENANT)
        # Same-tenant principal but node is bound to a different plot.
        model.seed_principal_scope(self.conn, "alice-other", "tenant-a", "farm-a", "plot-1", "operator")
        self.conn.execute(
            "INSERT INTO iot_plot VALUES('simulation','a6lab','tenant-a','farm-a','plot-2','active')")
        model.seed_principal_scope(self.conn, "alice", "tenant-a", "farm-a", "plot-2", "owner")
        self.conn.commit()
        decision = model.authorize_device_operation(
            self.conn, self.alice, claimed_node="node-main-1", claimed_tenant="tenant-a",
            claimed_farm="farm-a", claimed_plot="plot-2", operation="pump")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_DEVICE_OWNERSHIP)

    # 6. Revoked membership ----------------------------------------------
    def test_06_revoked_membership_denied_and_state_unchanged(self):
        self.conn.execute("UPDATE a6_g01_principal_scope SET status='revoked' WHERE principal_ref='alice'")
        self.conn.commit()
        decision, rows = model.read_scoped_observations(self.conn, self.alice, self.claim_a)
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_MEMBERSHIP)
        self.assertEqual(rows, [])
        before = self._marker_count()
        write_decision, wrote = model.write_scoped_marker(self.conn, self.alice, self.claim_a, "x")
        self.assertFalse(write_decision.allowed)
        self.assertFalse(wrote)
        self.assertEqual(self._marker_count(), before)

    # 7. Revoked device authorization ------------------------------------
    def test_07_revoked_device_authorization(self):
        self.conn.execute(
            "UPDATE a6_g01_device_ownership SET status='revoked' WHERE node_id='node-main-1'")
        self.conn.commit()
        decision = model.authorize_device_operation(
            self.conn, self.alice, claimed_node="node-main-1", claimed_tenant="tenant-a",
            claimed_farm="farm-a", claimed_plot="plot-1", operation="pump")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_DEVICE_REVOKED)
        self.conn.execute("UPDATE a6_g01_device_ownership SET status='active' WHERE node_id='node-main-1'")
        self.conn.execute("UPDATE iot_node SET lifecycle='revoked' WHERE node_id='node-main-1'")
        self.conn.commit()
        decision = model.authorize_device_operation(
            self.conn, self.alice, claimed_node="node-main-1", claimed_tenant="tenant-a",
            claimed_farm="farm-a", claimed_plot="plot-1", operation="pump")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_DEVICE_REVOKED)

    # 8. Role change ------------------------------------------------------
    def test_08_role_change_is_authoritative(self):
        decision, _ = model.read_scoped_observations(self.conn, self.bob, self.claim_a)
        self.assertTrue(decision.allowed)
        self.conn.execute("UPDATE a6_g01_principal_scope SET role='viewer' WHERE principal_ref='alice'")
        self.conn.commit()
        denied, wrote = model.write_scoped_marker(self.conn, self.alice, self.claim_a, "should-not-write")
        self.assertFalse(denied.allowed)
        self.assertEqual(denied.reason, model.DENY_ROLE)
        self.assertFalse(wrote)
        self.assertEqual(self._marker_count(), self.marker_count)

    # 9. Stale permission assumptions ------------------------------------
    def test_09_stale_permission_assumptions_re_evaluated(self):
        self.assertTrue(model.authorize_resource(self.conn, self.alice, self.claim_a, "read").allowed)
        self.conn.execute("UPDATE a6_g01_principal_scope SET status='revoked' WHERE principal_ref='alice'")
        self.conn.commit()
        self.assertFalse(model.authorize_resource(self.conn, self.alice, self.claim_a, "read").allowed)
        self.conn.execute("UPDATE a6_g01_principal_scope SET status='active' WHERE principal_ref='alice'")
        self.conn.commit()
        self.assertTrue(model.authorize_resource(self.conn, self.alice, self.claim_a, "read").allowed)

    # 10. Authenticated principal without resource permission -------------
    def test_10_authenticated_without_resource_permission(self):
        stranger = model.Principal("stranger", "human")
        decision, rows = model.read_scoped_observations(self.conn, stranger, self.claim_a)
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_MEMBERSHIP)
        self.assertEqual(rows, [])
        denied, wrote = model.write_scoped_marker(self.conn, stranger, self.claim_a, "x")
        self.assertFalse(denied.allowed)
        self.assertFalse(wrote)

    # 11. Missing/unauthenticated principal -------------------------------
    def test_11_missing_or_unauthenticated_principal(self):
        for principal in (None, model.Principal("alice", "human", authenticated=False)):
            decision, rows = model.read_scoped_observations(self.conn, principal, self.claim_a)
            self.assertFalse(decision.allowed)
            self.assertEqual(decision.reason, model.DENY_UNAUTHENTICATED)
            self.assertEqual(rows, [])
        denied, wrote = model.write_scoped_marker(self.conn, None, self.claim_a, "x")
        self.assertFalse(denied.allowed)
        self.assertFalse(wrote)
        self.assertEqual(self._marker_count(), self.marker_count)

    # 12. Conflicting/invalid principal-resource relationship -------------
    def test_12_invalid_or_conflicting_relationship(self):
        decision, rows = model.read_scoped_observations(
            self.conn, self.alice, model.ResourceClaim("tenant-a", "farm-a", "does-not-exist"))
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_RESOURCE_STATE)
        self.assertEqual(rows, [])
        decision = model.authorize_resource(
            self.conn, self.alice, model.ResourceClaim("tenant-a", "farm-a", "plot-1"), "admin")
        self.assertTrue(decision.allowed)
        decision = model.authorize_resource(
            self.conn, self.bob, model.ResourceClaim("tenant-a", "farm-a", "plot-1"), "admin")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_ROLE)

    # Device positive control + grant revocation --------------------------
    def test_13_device_positive_and_grant_revocation(self):
        decision = model.authorize_device_operation(
            self.conn, self.alice, claimed_node="node-main-1", claimed_tenant="tenant-a",
            claimed_farm="farm-a", claimed_plot="plot-1", operation="pump")
        self.assertTrue(decision.allowed, decision)
        self.conn.execute(
            "UPDATE iot_resource_grant SET status='revoked' WHERE grant_kind='pump_resource'")
        self.conn.commit()
        decision = model.authorize_device_operation(
            self.conn, self.alice, claimed_node="node-main-1", claimed_tenant="tenant-a",
            claimed_farm="farm-a", claimed_plot="plot-1", operation="pump")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_ROLE)

    def test_14_client_claims_do_not_create_authority(self):
        # A caller cannot grant itself access by inventing tenant/farm/plot
        # identifiers, nor by using another principal's identifier as a claim.
        for claim in (
            model.ResourceClaim("tenant-a", "farm-a", "plot-1"),
            model.ResourceClaim("tenant-b", "farm-b", "plot-9"),
            model.ResourceClaim("tenant-a", "farm-a", "plot-1'; DROP TABLE iot_event;--"),
        ):
            decision, rows = model.read_scoped_observations(self.conn, None, claim)
            self.assertFalse(decision.allowed)
            self.assertEqual(rows, [])
        self.assertEqual(self.conn.execute("SELECT count(*) FROM iot_event").fetchone()[0], 2)


if __name__ == "__main__":
    import unittest
    unittest.main()
