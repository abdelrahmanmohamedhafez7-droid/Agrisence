"""CP01-R1 adversarial tests for isolated trusted-scope and evidence proposal seams."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.parallel.p7_alerts_notifications.r1_seams import (  # noqa: E402
    AuthorityStatus,
    AuthorityUnavailable,
    EvidenceProposal,
    ForgedScope,
    InconsistentScope,
    ProposalClassification,
    ScopeClaims,
    ScopeIdentity,
    ScopeMatch,
    ScopeMismatch,
    ScopeUnavailable,
    TrustedScopeContext,
    compare_scope_claims,
    propose_f01_message,
    propose_source_record,
    synthetic_scope_context,
)


class R1ScopeTests(unittest.TestCase):
    def setUp(self):
        self.identity = ScopeIdentity(
            tenant_id="tenant-alpha",
            farm_id="farm-one",
            plot_id="plot-east",
            crop_id="crop-tomato",
            device_id="device-pump-1",
        )
        self.trusted = synthetic_scope_context(self.identity, context_ref="test-scope-1")
        self.claims = {
            "tenant_id": "tenant-alpha",
            "farm_id": "farm-one",
            "plot_id": "plot-east",
            "crop_id": "crop-tomato",
            "device_id": "device-pump-1",
        }

    def test_scope_match_is_explicitly_synthetic_and_non_dispatchable(self):
        match = compare_scope_claims(trusted_context=self.trusted, claims=self.claims)
        self.assertIsInstance(match, ScopeMatch)
        self.assertEqual(match.identity.as_tuple(), self.identity.as_tuple())
        self.assertEqual(match.authority_status, "SYNTHETIC_FIXTURE_ONLY")
        self.assertFalse(match.claims_are_authority)
        self.assertFalse(match.dispatch_permitted)

    def test_each_scope_dimension_mismatch_is_rejected(self):
        for dimension in self.claims:
            changed = dict(self.claims)
            changed[dimension] += "-foreign"
            with self.subTest(dimension=dimension):
                with self.assertRaises(ScopeMismatch) as raised:
                    compare_scope_claims(trusted_context=self.trusted, claims=changed)
                self.assertEqual(raised.exception.dimension, dimension)

    def test_missing_context_and_each_missing_dimension_fail_closed(self):
        with self.assertRaises(AuthorityUnavailable):
            compare_scope_claims(trusted_context=None, claims=self.claims)
        with self.assertRaises(ScopeUnavailable):
            compare_scope_claims(trusted_context=self.trusted, claims=None)
        for dimension in self.claims:
            missing = dict(self.claims)
            del missing[dimension]
            with self.subTest(dimension=dimension):
                with self.assertRaises(ScopeUnavailable):
                    compare_scope_claims(trusted_context=self.trusted, claims=missing)

    def test_blank_and_malformed_scope_context_is_rejected(self):
        for dimension in self.claims:
            invalid = dict(self.claims)
            invalid[dimension] = " "
            with self.subTest(dimension=dimension):
                with self.assertRaises(ScopeUnavailable):
                    ScopeClaims.from_payload(invalid)
        with self.assertRaises(ScopeUnavailable):
            TrustedScopeContext(self.identity, "synthetic_fixture", "")

    def test_forged_authority_in_caller_payload_is_rejected(self):
        for authority_field in ("authority", "scope_authority", "trusted_scope", "is_authorized"):
            forged = dict(self.claims)
            forged[authority_field] = "trusted"
            with self.subTest(field=authority_field):
                with self.assertRaises(ForgedScope):
                    ScopeClaims.from_payload(forged)

    def test_nested_and_flat_conflicting_scope_is_rejected(self):
        conflicting = dict(self.claims)
        conflicting["scope"] = dict(self.claims, farm_id="farm-two")
        with self.assertRaises(InconsistentScope):
            ScopeClaims.from_payload(conflicting)

    def test_nested_scope_with_cross_tenant_claim_is_rejected(self):
        nested = dict(self.claims)
        nested["tenant_id"] = "tenant-foreign"
        with self.assertRaises(ScopeMismatch) as raised:
            compare_scope_claims(
                trusted_context=self.trusted,
                claims={"scope": nested},
            )
        self.assertEqual(raised.exception.dimension, "tenant_id")

    def test_unverified_context_cannot_authorize_matching_claims(self):
        unverified = TrustedScopeContext(self.identity, "unverified", "unverified-context")
        with self.assertRaises(AuthorityUnavailable):
            compare_scope_claims(trusted_context=unverified, claims=self.claims)

    def test_scope_payload_is_not_mutated_and_device_stays_distinct(self):
        original = dict(self.claims)
        match = compare_scope_claims(trusted_context=self.trusted, claims=self.claims)
        self.assertEqual(self.claims, original)
        self.assertEqual(match.identity.device_id, "device-pump-1")
        self.assertNotIn("node_id", self.claims)


class R1EvidenceProposalTests(unittest.TestCase):
    def setUp(self):
        from iot import f01_contracts as f01

        self.f01 = f01
        self.deployment = f01.Deployment(mode="simulation", environment="r1-test")

    def _source_record(self, **overrides):
        from scripts.parallel.p7_alerts_notifications.r1_seams import (
            F02C_SOURCE_BLOB_SHA1,
            F02C_SOURCE_REF,
        )

        record = {
            "source_family": "f02c.liveness",
            "source_ref": F02C_SOURCE_REF,
            "source_version": f"git-blob-sha1:{F02C_SOURCE_BLOB_SHA1}",
            "source_blob_sha1": F02C_SOURCE_BLOB_SHA1,
            "source_record_id": "receipt-r1-01",
            "source_event_id": "event-r1-01",
            "source_state": "OFFLINE",
            "evidence_timestamp": "2026-12-14T12:00:00Z",
            "provenance": "source_record",
            "synthetic": False,
        }
        record.update(overrides)
        return record

    def _f01_raw(self, *, quality="ok", provenance="unverified", synthetic=False,
                 evidence_timestamp="2026-12-14T12:00:00Z", state="completed"):
        content = {
            "protocol_version": self.f01.PROTOCOL_VERSION_V3,
            "mode": "simulation",
            "environment": "r1-test",
            "node_id": "node-pump-1",
            "boot_id": "boot-r1-1",
            "direction": "up",
            "stream": "operation_evidence",
            "sequence": 1,
            "event_id": "event-f01-r1-1",
            "kind": "operation_evidence",
            "binding_revision": 1,
            "sent_at": "2026-12-14T12:00:00Z",
            "body": {
                "operation_id": "operation-r1-1",
                "operation_version": 1,
                "resource_type": "pump",
                "resource_key": 'v1:["farm-one","plot-east"]',
                "observed_at": "2026-12-14T12:00:00Z",
                "evidence": {
                    "source": "flow-meter-fixture",
                    "quality": quality,
                    "delivered_ml": 10.0,
                    "flow_ml_per_min": 30.0,
                    "evidence_timestamp": evidence_timestamp,
                    "calibration_provenance": provenance,
                    **({"synthetic": synthetic} if provenance == "synthetic_fixture" else {}),
                },
            },
        }
        import rfc8785

        wrapper = {
            "session_id": "session-r1-1",
            "content": content,
            "sha256": hashlib.sha256(rfc8785.dumps(content)).hexdigest(),
        }
        return json.dumps(wrapper, separators=(",", ":"), ensure_ascii=False)

    def test_recognized_f02c_source_requires_exact_entry_blob_and_version(self):
        proposal = propose_source_record(self._source_record())
        self.assertEqual(proposal.classification,
                         ProposalClassification.RECOGNIZED_SOURCE_BACKED)
        self.assertEqual(proposal.schema_version, "p7-evidence-proposal/1")
        self.assertEqual(proposal.source_state, "OFFLINE")
        self.assertEqual(proposal.authority_status, AuthorityStatus.UNVERIFIED)
        self.assertFalse(proposal.dispatch_permitted)
        self.assertFalse(proposal.persistence_permitted)
        self.assertFalse(proposal.lifecycle_effect)

    def test_f02c_unknown_and_unavailable_remain_unknown_not_fresh(self):
        cases = (
            ("f02c.liveness", "UNKNOWN"),
            ("f02c.freshness", "UNKNOWN"),
            ("f02c.freshness", "UNAVAILABLE"),
        )
        for family, state in cases:
            with self.subTest(family=family, state=state):
                proposal = propose_source_record(self._source_record(
                    source_family=family, source_state=state))
                self.assertEqual(proposal.classification,
                                 ProposalClassification.UNKNOWN_UNAVAILABLE)
                self.assertEqual(proposal.source_state, state)
                self.assertNotEqual(proposal.source_state, "FRESH")
                self.assertFalse(proposal.dispatch_permitted)

    def test_f02c_offline_is_a_label_not_a_physical_state(self):
        proposal = propose_source_record(self._source_record(source_state="OFFLINE"))
        self.assertEqual(proposal.classification,
                         ProposalClassification.RECOGNIZED_SOURCE_BACKED)
        self.assertEqual(proposal.source_state, "OFFLINE")
        self.assertFalse(hasattr(proposal, "physical_state"))

    def test_unknown_source_or_blob_version_is_not_source_backed(self):
        cases = (
            {"source_family": "f02c.liveness", "source_blob_sha1": "0" * 40,
             "source_version": "git-blob-sha1:" + "0" * 40},
            {"source_family": "future.unknown", "source_ref": "iot/future.py"},
        )
        for changes in cases:
            with self.subTest(changes=changes):
                proposal = propose_source_record(self._source_record(**changes))
                self.assertEqual(proposal.classification,
                                 ProposalClassification.UNSUPPORTED_SOURCE_VERSION)

    def test_source_vocabulary_and_shape_errors_are_invalid(self):
        cases = (
            self._source_record(source_state="NORMAL"),
            self._source_record(source_state=""),
            self._source_record(evidence_timestamp=""),
            self._source_record(evidence_timestamp="2026-12-14T12:00:00"),
            self._source_record(evidence_timestamp="2026-12-14T12:00:00-00:00"),
            self._source_record(provenance=""),
            self._source_record(synthetic="false"),
            self._source_record(provenance="synthetic_fixture", synthetic=False),
            self._source_record(provenance="source_record", synthetic=True),
        )
        for record in cases:
            with self.subTest(record=record):
                proposal = propose_source_record(record)
                self.assertEqual(proposal.classification,
                                 ProposalClassification.INVALID_EVIDENCE)
                self.assertFalse(proposal.dispatch_permitted)

    def test_malformed_record_and_payload_authority_fail_safely(self):
        for value in (None, [], "not-an-object"):
            with self.subTest(value=value):
                self.assertEqual(propose_source_record(value).classification,
                                 ProposalClassification.INVALID_EVIDENCE)
        forged = self._source_record(authority_status="trusted")
        self.assertEqual(propose_source_record(forged).classification,
                         ProposalClassification.INVALID_EVIDENCE)

    def test_validated_f01_operation_evidence_is_source_backed_not_authorized(self):
        proposal = propose_f01_message(
            self._f01_raw(),
            expected_deployment=self.deployment,
            expected_protocol_version=self.f01.PROTOCOL_VERSION_V3,
        )
        self.assertEqual(proposal.classification,
                         ProposalClassification.RECOGNIZED_SOURCE_BACKED)
        self.assertEqual(proposal.source_ref, "iot/f01_contracts.py")
        self.assertEqual(proposal.source_version, self.f01.PROTOCOL_VERSION_V3)
        self.assertEqual(proposal.source_state, "operation_evidence")
        self.assertEqual(proposal.provenance, "unverified")
        self.assertEqual(proposal.authority_status, AuthorityStatus.UNVERIFIED)
        self.assertFalse(proposal.dispatch_permitted)

    def test_f01_explicit_synthetic_fixture_is_labeled_synthetic(self):
        proposal = propose_f01_message(
            self._f01_raw(provenance="synthetic_fixture", synthetic=True),
            expected_deployment=self.deployment,
            expected_protocol_version=self.f01.PROTOCOL_VERSION_V3,
        )
        self.assertEqual(proposal.classification, ProposalClassification.SYNTHETIC_FIXTURE)
        self.assertEqual(proposal.provenance, "synthetic_fixture")
        self.assertTrue(proposal.synthetic)
        self.assertEqual(proposal.authority_status, AuthorityStatus.UNVERIFIED)
        self.assertFalse(proposal.dispatch_permitted)

    def test_f01_unknown_quality_is_unknown_not_healthy(self):
        proposal = propose_f01_message(
            self._f01_raw(quality="unknown"),
            expected_deployment=self.deployment,
            expected_protocol_version=self.f01.PROTOCOL_VERSION_V3,
        )
        self.assertEqual(proposal.classification,
                         ProposalClassification.UNKNOWN_UNAVAILABLE)
        self.assertEqual(proposal.source_state, "operation_evidence")
        self.assertEqual(proposal.authority_status, AuthorityStatus.UNVERIFIED)

    def test_f01_rejects_invalid_timestamp_and_provenance(self):
        invalid_timestamp = propose_f01_message(
            self._f01_raw(evidence_timestamp="2026-12-14T12:00:00"),
            expected_deployment=self.deployment,
            expected_protocol_version=self.f01.PROTOCOL_VERSION_V3,
        )
        invalid_provenance = propose_f01_message(
            self._f01_raw(provenance="verified"),
            expected_deployment=self.deployment,
            expected_protocol_version=self.f01.PROTOCOL_VERSION_V3,
        )
        self.assertEqual(invalid_timestamp.classification,
                         ProposalClassification.INVALID_EVIDENCE)
        self.assertEqual(invalid_provenance.classification,
                         ProposalClassification.INVALID_EVIDENCE)

    def test_f01_strict_parser_rejects_duplicate_keys(self):
        raw = self._f01_raw()
        content = json.loads(raw)["content"]
        import rfc8785

        digest = hashlib.sha256(rfc8785.dumps(content)).hexdigest()
        duplicated = (
            '{"session_id":"session-r1-1","session_id":"forged",'
            + '"content":' + json.dumps(content, separators=(",", ":"))
            + ',"sha256":"' + digest + '"}'
        )
        proposal = propose_f01_message(
            duplicated,
            expected_deployment=self.deployment,
            expected_protocol_version=self.f01.PROTOCOL_VERSION_V3,
        )
        self.assertEqual(proposal.classification,
                         ProposalClassification.INVALID_EVIDENCE)

    def test_f01_unsupported_or_mismatched_version_is_not_reinterpreted(self):
        unsupported = propose_f01_message(
            self._f01_raw(), expected_deployment=self.deployment,
            expected_protocol_version="f01-msg/9.0",
        )
        mismatch = propose_f01_message(
            self._f01_raw(), expected_deployment=self.deployment,
            expected_protocol_version=self.f01.PROTOCOL_VERSION_V2,
        )
        self.assertEqual(unsupported.classification,
                         ProposalClassification.UNSUPPORTED_SOURCE_VERSION)
        self.assertEqual(mismatch.classification,
                         ProposalClassification.UNSUPPORTED_SOURCE_VERSION)

    def test_f01_missing_trusted_deployment_context_is_unavailable(self):
        proposal = propose_f01_message(
            self._f01_raw(), expected_deployment=None,
            expected_protocol_version=self.f01.PROTOCOL_VERSION_V3,
        )
        self.assertEqual(proposal.classification,
                         ProposalClassification.UNKNOWN_UNAVAILABLE)
        self.assertEqual(proposal.authority_status, AuthorityStatus.UNVERIFIED)

    def test_f01_raw_type_errors_fail_safely(self):
        self.assertEqual(propose_f01_message(
            None, expected_deployment=self.deployment,
            expected_protocol_version=self.f01.PROTOCOL_VERSION_V3,
        ).classification, ProposalClassification.INVALID_EVIDENCE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
