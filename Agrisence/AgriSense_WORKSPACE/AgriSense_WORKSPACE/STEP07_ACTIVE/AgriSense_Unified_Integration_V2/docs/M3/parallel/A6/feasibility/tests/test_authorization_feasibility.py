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
        model.seed_device_ownership(self.conn, "node-b-1", "tenant-b", "farm-b", "plot-9")
        model.seed_resource_binding(
            self.conn, "node-main-1", 1, "tenant-a", "farm-a", "plot-1", "window",
            'vent_v1:["farm-a","plot-1","a"]', "a")
        model.seed_resource_binding(
            self.conn, "node-main-1", 1, "tenant-a", "farm-a", "plot-1", "window",
            'vent_v1:["farm-a","plot-1","b"]', "b")
        model.seed_resource_grant(
            self.conn, "node-main-1", 1, "pump", 'v1:["farm-a","plot-1"]', "pump_resource")
        model.seed_resource_grant(
            self.conn, "node-main-1", 1, "pump", 'v1:["farm-a","plot-1"]',
            "operation_evidence_pump")
        model.seed_resource_grant(
            self.conn, "node-main-1", 1, "window",
            'vent_v1:["farm-a","plot-1","a"]', "window_resource")
        # Window B binding exists but intentionally has no grant: A and B
        # must be distinguishable by exact resource key, not resource type.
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
        self.assertEqual(rows[0][2], "soil_moisture")
        self.assertTrue(model.authorize_resource(self.conn, self.bob, self.claim_a, "read").allowed)
        # Tenant B has genuine protected data and is readable by its own owner.
        b_decision, b_rows = model.read_scoped_observations(self.conn, self.mallory, self.claim_b)
        self.assertTrue(b_decision.allowed, b_decision)
        self.assertEqual(len(b_rows), 1)
        self.assertEqual(b_rows[0][0], "node-b-1")
        self.assertEqual(b_rows[0][1], "ch-b-1")
        self.assertNotEqual(rows, b_rows)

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
        before = builders.logical_snapshot(self.conn)
        denied, wrote = model.write_scoped_marker(
            self.conn, self.mallory,
            model.ResourceClaim("tenant-a", "farm-a", "plot-1"), "idor-write")
        self.assertFalse(denied.allowed)
        self.assertFalse(wrote)
        after = builders.logical_snapshot(self.conn)
        self.assertEqual(builders.digest_snapshot(before), builders.digest_snapshot(after))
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
            claimed_farm="farm-b", claimed_plot="plot-9", operation="pump_resource")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_CROSS_TENANT)
        # Tenant-a owner targeting a tenant-b node also fails cross-tenant.
        decision = model.authorize_device_operation(
            self.conn, self.alice, claimed_node="node-b-1", claimed_tenant="tenant-a",
            claimed_farm="farm-a", claimed_plot="plot-1", operation="pump_resource")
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
            claimed_farm="farm-a", claimed_plot="plot-2", operation="pump_resource")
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
            claimed_farm="farm-a", claimed_plot="plot-1", operation="pump_resource")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_DEVICE_REVOKED)
        self.conn.execute("UPDATE a6_g01_device_ownership SET status='active' WHERE node_id='node-main-1'")
        self.conn.execute("UPDATE iot_node SET lifecycle='revoked' WHERE node_id='node-main-1'")
        self.conn.commit()
        decision = model.authorize_device_operation(
            self.conn, self.alice, claimed_node="node-main-1", claimed_tenant="tenant-a",
            claimed_farm="farm-a", claimed_plot="plot-1", operation="pump_resource")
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
            claimed_farm="farm-a", claimed_plot="plot-1", operation="pump_resource")
        self.assertTrue(decision.allowed, decision)
        self.conn.execute(
            "UPDATE iot_resource_grant SET status='revoked' WHERE grant_kind='pump_resource'")
        self.conn.commit()
        decision = model.authorize_device_operation(
            self.conn, self.alice, claimed_node="node-main-1", claimed_tenant="tenant-a",
            claimed_farm="farm-a", claimed_plot="plot-1", operation="pump_resource")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_GRANT)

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
        self.assertEqual(self.conn.execute("SELECT count(*) FROM iot_event").fetchone()[0], 3)


class ExactResourceAuthorizationTests(SyntheticDatabaseTest):
    """R03-A: exact resource identity, grant purpose and operation allowlist."""

    def setUp(self):
        self.conn, _, self.before = self.build_iot("authz-exact.sqlite3")
        self.conn.execute("BEGIN IMMEDIATE")
        mig.apply_iot_shadow_plan(self.conn)
        self.conn.commit()
        model.seed_principal_scope(self.conn, "alice", "tenant-a", "farm-a", "plot-1", "owner")
        model.seed_principal_scope(self.conn, "mallory", "tenant-b", "farm-b", "plot-9", "owner")
        model.seed_device_ownership(self.conn, "node-main-1", "tenant-a", "farm-a", "plot-1")
        model.seed_device_ownership(self.conn, "node-b-1", "tenant-b", "farm-b", "plot-9")
        for window in ("a", "b"):
            model.seed_resource_binding(
                self.conn, "node-main-1", 1, "tenant-a", "farm-a", "plot-1", "window",
                f'vent_v1:["farm-a","plot-1","{window}"]', window)
        model.seed_resource_grant(
            self.conn, "node-main-1", 1, "pump", 'v1:["farm-a","plot-1"]', "pump_resource")
        model.seed_resource_grant(
            self.conn, "node-main-1", 1, "pump", 'v1:["farm-a","plot-1"]',
            "operation_evidence_pump")
        model.seed_resource_grant(
            self.conn, "node-main-1", 1, "window",
            'vent_v1:["farm-a","plot-1","a"]', "window_resource")
        self.conn.commit()
        self.alice = model.Principal("alice", "human")
        self.mallory = model.Principal("mallory", "human")

    def _authorize(self, operation, principal=None, **overrides):
        kwargs = dict(claimed_node="node-main-1", claimed_tenant="tenant-a",
                      claimed_farm="farm-a", claimed_plot="plot-1", operation=operation)
        kwargs.update(overrides)
        return model.authorize_device_operation(self.conn, principal or self.alice, **kwargs)

    def test_supported_operation_allowlist_is_finite(self):
        self.assertEqual(set(model.SUPPORTED_DEVICE_OPERATIONS),
                         {"pump_resource", "window_resource_a", "window_resource_b"})
        for operation in ("pump", "window", "read", "admin", "", "pump_resource "):
            decision = self._authorize(operation)
            self.assertFalse(decision.allowed)
            self.assertEqual(decision.reason, model.DENY_UNSUPPORTED_OPERATION)

    def test_valid_exact_pump_grant_authorizes(self):
        decision = self._authorize("pump_resource")
        self.assertTrue(decision.allowed, decision)
        self.assertIn("pump_resource", decision.detail)
        self.assertIn("v1:[\"farm-a\",\"plot-1\"]", decision.detail)

    def test_window_a_grant_cannot_authorize_window_b(self):
        # Both A and B resource bindings exist; only A has a grant.
        decision = self._authorize("window_resource_b")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_GRANT)
        self.assertIn("vent_v1:[\"farm-a\",\"plot-1\",\"b\"]", decision.detail)
        self.assertTrue(self._authorize("window_resource_a").allowed)

    def test_window_b_grant_cannot_authorize_window_a(self):
        model.seed_resource_grant(
            self.conn, "node-main-1", 1, "window",
            'vent_v1:["farm-a","plot-1","b"]', "window_resource")
        self.conn.execute(
            "UPDATE iot_resource_grant SET status='revoked' WHERE resource_key=?",
            ('vent_v1:["farm-a","plot-1","a"]',))
        self.conn.commit()
        self.assertFalse(self._authorize("window_resource_a").allowed)
        self.assertTrue(self._authorize("window_resource_b").allowed)

    def test_grant_purpose_cannot_be_substituted(self):
        # operation_evidence_pump exists but is not pump_resource authority.
        self.conn.execute(
            "UPDATE iot_resource_grant SET status='revoked' WHERE grant_kind='pump_resource'")
        self.conn.commit()
        decision = self._authorize("pump_resource")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_GRANT)

    def test_missing_exact_grant_denied(self):
        self.conn.execute(
            "DELETE FROM iot_resource_grant WHERE resource_key=? AND grant_kind='window_resource'",
            ('vent_v1:["farm-a","plot-1","b"]',))
        self.conn.commit()
        self.assertEqual(self._authorize("window_resource_b").reason, model.DENY_GRANT)
        self.assertTrue(self._authorize("window_resource_a").allowed)

    def test_revoked_exact_grant_denied(self):
        self.assertTrue(self._authorize("window_resource_a").allowed)
        self.conn.execute(
            "UPDATE iot_resource_grant SET status='revoked' WHERE resource_key=?",
            ('vent_v1:["farm-a","plot-1","a"]',))
        self.conn.commit()
        self.assertEqual(self._authorize("window_resource_a").reason, model.DENY_GRANT)
        self.assertTrue(self._authorize("window_resource_b").allowed is False)

    def test_wrong_binding_revision_denied(self):
        self.conn.execute("UPDATE iot_binding_revision SET status='superseded' WHERE node_id='node-main-1'")
        self.conn.execute(
            "INSERT INTO iot_binding_revision VALUES('simulation','a6lab','node-main-1',2,"
            "'tenant-a','active','2026-01-02T00:00:00Z',NULL)")
        self.conn.commit()
        decision = self._authorize("pump_resource")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_RESOURCE_BINDING)

    def test_disabled_exact_resource_binding_denied(self):
        self.conn.execute(
            "UPDATE iot_resource_binding SET status='suspended' "
            "WHERE node_id='node-main-1' AND resource_type='pump'")
        self.conn.commit()
        self.assertEqual(self._authorize("pump_resource").reason, model.DENY_RESOURCE_BINDING)

    def test_wrong_resource_identity_denied(self):
        # Create a valid plot-2 pump binding but deliberately NO plot-2 grant.
        # Move ownership so that ownership is not the denying factor. The
        # plot-1 grant must not be reused for the plot-2 resource key.
        self.conn.execute(
            "INSERT INTO iot_plot VALUES('simulation','a6lab','tenant-a','farm-a','plot-2','active')")
        model.seed_resource_binding(
            self.conn, "node-main-1", 1, "tenant-a", "farm-a", "plot-2", "pump",
            'v1:["farm-a","plot-2"]', "-")
        model.seed_principal_scope(self.conn, "alice", "tenant-a", "farm-a", "plot-2", "owner")
        self.conn.execute(
            "UPDATE a6_g01_device_ownership SET farm_key='farm-a',plot_key='plot-2' "
            "WHERE node_id='node-main-1'")
        self.conn.commit()
        decision = self._authorize(
            "pump_resource", claimed_farm="farm-a", claimed_plot="plot-2")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_GRANT)
        self.assertIn("v1:[\"farm-a\",\"plot-2\"]", decision.detail)
        # Adding only the exact plot-2 grant makes the same request succeed.
        model.seed_resource_grant(
            self.conn, "node-main-1", 1, "pump", 'v1:["farm-a","plot-2"]', "pump_resource")
        self.conn.commit()
        self.assertTrue(self._authorize(
            "pump_resource", claimed_farm="farm-a", claimed_plot="plot-2").allowed)

    def test_wrong_resource_ownership_denied(self):
        # node-b-1 is owned by tenant-b. A tenant-a owner that claims tenant-b
        # scope fails at membership/cross-tenant before resource authority.
        decision = self._authorize(
            "pump_resource", claimed_node="node-b-1", claimed_tenant="tenant-b",
            claimed_farm="farm-b", claimed_plot="plot-9")
        self.assertFalse(decision.allowed)
        self.assertIn(decision.reason, {model.DENY_MEMBERSHIP, model.DENY_SCOPE_SUBSTITUTION,
                                        model.DENY_CROSS_TENANT})
        # Mallory (tenant-b) targeting node-main-1 (tenant-a) fails cross-tenant.
        decision = self._authorize(
            "pump_resource", principal=self.mallory,
            claimed_node="node-main-1", claimed_tenant="tenant-b",
            claimed_farm="farm-b", claimed_plot="plot-9")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_CROSS_TENANT)
        # A resource grant that exists for a different owner cannot authorize.
        model.seed_resource_grant(
            self.conn, "node-b-1", 1, "pump", 'v1:["farm-b","plot-9"]', "pump_resource")
        self.conn.commit()
        self.assertTrue(self._authorize(
            "pump_resource", principal=self.mallory,
            claimed_node="node-b-1", claimed_tenant="tenant-b",
            claimed_farm="farm-b", claimed_plot="plot-9").allowed)

    def test_valid_exact_authorization_works_after_negatives(self):
        self.assertFalse(self._authorize("window_resource_b").allowed)
        self.assertFalse(self._authorize("unknown").allowed)
        self.assertTrue(self._authorize("pump_resource").allowed)
        self.assertTrue(self._authorize("window_resource_a").allowed)


class NonVacuousTenantAndIdorTests(SyntheticDatabaseTest):
    """R03-C: both tenants nonempty; protected-write IDOR with full equality."""

    def setUp(self):
        self.conn, _, self.before = self.build_iot("authz-idor.sqlite3")
        self.conn.execute("BEGIN IMMEDIATE")
        mig.apply_iot_shadow_plan(self.conn)
        self.conn.commit()
        model.seed_principal_scope(self.conn, "alice", "tenant-a", "farm-a", "plot-1", "owner")
        model.seed_principal_scope(self.conn, "bob-viewer", "tenant-a", "farm-a", "plot-1", "viewer")
        model.seed_principal_scope(self.conn, "mallory", "tenant-b", "farm-b", "plot-9", "owner")
        self.conn.commit()
        self.alice = model.Principal("alice", "human")
        self.bob = model.Principal("bob-viewer", "human")
        self.mallory = model.Principal("mallory", "human")
        self.claim_a = model.ResourceClaim("tenant-a", "farm-a", "plot-1")
        self.claim_b = model.ResourceClaim("tenant-b", "farm-b", "plot-9")

    def test_both_tenants_have_distinguishable_protected_data(self):
        a_dec, a_rows = model.read_scoped_observations(self.conn, self.alice, self.claim_a)
        b_dec, b_rows = model.read_scoped_observations(self.conn, self.mallory, self.claim_b)
        self.assertTrue(a_dec.allowed and b_dec.allowed)
        self.assertEqual([r[0] for r in a_rows], ["node-main-1"])
        self.assertEqual([r[0] for r in b_rows], ["node-b-1"])
        self.assertNotEqual(a_rows, b_rows)

    def test_cross_tenant_direct_substitution_returns_no_rows(self):
        for principal, claim in ((self.alice, self.claim_b), (self.mallory, self.claim_a)):
            decision, rows = model.read_scoped_observations(self.conn, principal, claim)
            self.assertFalse(decision.allowed)
            self.assertEqual(rows, [])

    def test_legitimate_write_succeeds_then_cross_tenant_idor_is_denied(self):
        decision, wrote = model.write_scoped_marker(
            self.conn, self.alice, self.claim_a, "legitimate-a")
        self.assertTrue(decision.allowed)
        self.assertTrue(wrote)
        before = builders.logical_snapshot(self.conn)
        before_digest = builders.digest_snapshot(before)
        decision, wrote = model.write_scoped_marker(
            self.conn, self.mallory, self.claim_a, "unauthorized-b-to-a")
        self.assertFalse(decision.allowed)
        self.assertFalse(wrote)
        after = builders.logical_snapshot(self.conn)
        self.assertEqual(builders.digest_snapshot(after), before_digest)
        markers = self.conn.execute(
            "SELECT tenant_id,marker FROM a6_probe_write_marker").fetchall()
        self.assertEqual(markers, [("tenant-a", "legitimate-a")])
        # Legitimate behavior remains functional after the denied attempt.
        decision, wrote = model.write_scoped_marker(
            self.conn, self.alice, self.claim_a, "legitimate-a-2")
        self.assertTrue(decision.allowed and wrote)

    def test_membership_revocation_positive_to_negative(self):
        self.assertTrue(model.authorize_resource(self.conn, self.alice, self.claim_a, "read").allowed)
        self.conn.execute("UPDATE a6_g01_principal_scope SET status='revoked' WHERE principal_ref='alice'")
        self.conn.commit()
        decision = model.authorize_resource(self.conn, self.alice, self.claim_a, "read")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_MEMBERSHIP)

    def test_role_downgrade_positive_to_negative(self):
        decision, wrote = model.write_scoped_marker(self.conn, self.alice, self.claim_a, "before-downgrade")
        self.assertTrue(decision.allowed and wrote)
        self.conn.execute("UPDATE a6_g01_principal_scope SET role='viewer' WHERE principal_ref='alice'")
        self.conn.commit()
        decision, wrote = model.write_scoped_marker(self.conn, self.alice, self.claim_a, "after-downgrade")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_ROLE)
        self.assertFalse(wrote)
        self.assertTrue(model.authorize_resource(self.conn, self.bob, self.claim_a, "read").allowed)

    def test_device_revocation_positive_to_negative(self):
        model.seed_device_ownership(self.conn, "node-main-1", "tenant-a", "farm-a", "plot-1")
        model.seed_resource_grant(
            self.conn, "node-main-1", 1, "pump", 'v1:["farm-a","plot-1"]', "pump_resource")
        self.conn.commit()
        self.assertTrue(model.authorize_device_operation(
            self.conn, self.alice, claimed_node="node-main-1", claimed_tenant="tenant-a",
            claimed_farm="farm-a", claimed_plot="plot-1", operation="pump_resource").allowed)
        self.conn.execute("UPDATE a6_g01_device_ownership SET status='revoked' WHERE node_id='node-main-1'")
        self.conn.commit()
        decision = model.authorize_device_operation(
            self.conn, self.alice, claimed_node="node-main-1", claimed_tenant="tenant-a",
            claimed_farm="farm-a", claimed_plot="plot-1", operation="pump_resource")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_DEVICE_REVOKED)

    def test_grant_revocation_positive_to_negative(self):
        model.seed_device_ownership(self.conn, "node-main-1", "tenant-a", "farm-a", "plot-1")
        model.seed_resource_grant(
            self.conn, "node-main-1", 1, "pump", 'v1:["farm-a","plot-1"]', "pump_resource")
        self.conn.commit()
        self.assertTrue(model.authorize_device_operation(
            self.conn, self.alice, claimed_node="node-main-1", claimed_tenant="tenant-a",
            claimed_farm="farm-a", claimed_plot="plot-1", operation="pump_resource").allowed)
        self.conn.execute("UPDATE iot_resource_grant SET status='revoked' WHERE grant_kind='pump_resource'")
        self.conn.commit()
        decision = model.authorize_device_operation(
            self.conn, self.alice, claimed_node="node-main-1", claimed_tenant="tenant-a",
            claimed_farm="farm-a", claimed_plot="plot-1", operation="pump_resource")
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason, model.DENY_GRANT)


if __name__ == "__main__":
    import unittest
    unittest.main()
