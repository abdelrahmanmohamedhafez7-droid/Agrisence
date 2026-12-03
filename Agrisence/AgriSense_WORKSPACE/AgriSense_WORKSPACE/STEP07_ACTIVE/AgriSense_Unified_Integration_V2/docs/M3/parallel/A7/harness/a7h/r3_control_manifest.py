"""A7-CP01-R3-B: derive the committed authoritative control manifest from actual source.

The manifest is generated, never hand-written and never fabricated to hit a target total. It reads
the real test modules, extracts the control ids each test node actually records, and attaches the
declared semantics that the verifier enforces. Regenerating it against a changed source tree
therefore changes the manifest, which is the point: the manifest is an assertion about source.

Usage:
    python3 -m a7h.r3_control_manifest --write <path>
    python3 -m a7h.r3_control_manifest --print
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

HARNESS_ROOT = Path(__file__).resolve().parent.parent
TESTS = HARNESS_ROOT / "tests"

SCHEMA = "a7-r3-control-manifest/1"

# Families are assigned from the control-id prefix and the owning module, which is a fact about the
# existing accepted suite rather than a design preference.
FAMILY_BY_MODULE = {
    "test_01_baseline.py": "ordinary_path_baseline",
    "test_02_propagation.py": "publisher_principal_propagation",
    "test_03_negatives.py": "authorization_and_identity_negatives",
    "test_04_tls.py": "tls_and_mtls_profiles",
    "test_05_property_faults.py": "property_mode_fault_containment",
    "test_06_private_root.py": "private_root_assignment",
    "test_07_acl_preflight.py": "acl_preflight",
    "test_08_f01_vectors.py": "canonical_f01_vectors",
    "test_09_qos.py": "qos_semantics",
    "test_10_retention.py": "retention_and_expiry",
    "test_11_vector_transport.py": "canonical_vector_transport",
    "test_12_supported_profile.py": "supported_profile",
    "test_13_supported_tls.py": "selected_tls_lifecycle",
    "test_14_g01_process_identity.py": "process_identity_discrepancy",
    "test_15_r2_end_to_end_policy.py": "end_to_end_policy",
    "test_16_r2r1_residual_correction.py": "residual_correction",
    "test_17_r2r1_evidence_emission.py": "evidence_emission",
    "test_18_r2r2_final_narrow_closure.py": "final_narrow_closure",
    "test_19_r2r2_field_level.py": "field_level_attribution",
    "test_20_r3_runner_engineering.py": "runner_engineering",
}

# Declared semantics for controls whose PASS string is not sufficient. Every entry here encodes a
# domain fact that a producer could otherwise fake by writing PASS.
SEMANTICS: dict[str, dict[str, Any]] = {
    "A7-R2R1-G01b": {
        "semantic_rules": [
            {"rule": "puback_is_authorization_denial", "field": "puback_codes"},
        ],
    },
    "A7-R2R2-G06": {
        "required_observations": {"denied_count": 6},
        "semantic_rules": [
            {"rule": "puback_is_authorization_denial", "field": "puback_codes"},
            {"rule": "puback_zero_is_not_admission", "field": "permitted_positive.puback_reason_code",
             "admission_field": "permitted_positive.admitted"},
            {"rule": "rejection_requires_stage", "field": "permitted_positive.admitted",
             "stage_field": "permitted_positive.boundary_stage",
             "allowed_stages": ["trusted_context.stream_capability"]},
        ],
    },
    "A7-R2R2-G03C": {
        "required_observations": {
            "causal_disposition": "EXPIRY_CAUSAL_VERIFICATION_ESTABLISHED",
        },
        "semantic_rules": [
            {"rule": "absence_requires_positive_control",
             "field": "causal_requirements.expiring_value_absent_late",
             "positive_control_field": "causal_requirements.late_reader_positive_control"},
        ],
    },
    "A7-Q01": {
        "semantic_rules": [
            {"rule": "qos_retransmission_distinct_from_republish"},
        ],
    },
    "A7-R3-CAM01": {
        "semantic_rules": [
            {"rule": "admitted_requires_stage", "admission_field": "admitted",
             "stage_field": "stage", "required_stage": "trusted_context.accepted"},
            {"rule": "synthetic_non_admission_not_production_claim",
             "claim_field": "production_effect_claimed"},
        ],
    },
}

# Controls that are deliberately adverse observations of the environment rather than proofs that a
# defence worked. They must never be read as prevention evidence.
ADVERSE_ONLY = {"A7-N24", "A7-N25", "A7-R03"}


def _nodes_and_controls() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for module in sorted(TESTS.glob("test_*.py")):
        src = module.read_text(encoding="utf-8")
        family = FAMILY_BY_MODULE.get(module.name, "unclassified")
        for part in re.split(r"^(?=def test_)", src, flags=re.M):
            m = re.match(r"def (test_\w+)", part)
            if not m:
                continue
            func = m.group(1)
            node = f"tests/{module.name}::{func}"
            ids = re.findall(r"(?:control|record_not_executed)\(\s*['\"]([A-Za-z0-9-]+)['\"]", part)
            ids = sorted(set(ids))
            if not ids:
                # A test node without an explicit recorder call still executes real assertions; it is
                # inventoried under a derived node-scoped identifier instead of being dropped.
                ids = [f"NODE-{module.stem.upper()}-{func.upper()}"]
            for cid in ids:
                rows.append({
                    "control_id": cid,
                    "pytest_node_id": node,
                    "parameterized_case_identities": [],
                    "control_family": family,
                    "applicable_transport_profile": ("selected_supported_tls"
                                                     if module.name.startswith(("test_12", "test_13",
                                                                                "test_16", "test_17",
                                                                                "test_18", "test_19"))
                                                     else "development_profiles"),
                    "mandatory": True,
                    "adverse_observation_only": cid in ADVERSE_ONLY,
                    "required_evidence_artifacts": [],
                    "expected_measured_outcome": "PASS",
                    "expected_causal_rejection_stage": None,
                    "expected_causal_reason_where_required": None,
                    "required_positive_observations": [],
                    "required_negative_observations": [],
                    "permitted_nonapplicability": None,
                    "nonapplicability_source_authority": None,
                    "prerequisite_requirements": [],
                    "downstream_dependencies": [],
                    "semantics": SEMANTICS.get(cid, {}),
                })
    return rows


def build() -> dict[str, Any]:
    controls = _nodes_and_controls()
    controls.sort(key=lambda c: (c["control_id"], c["pytest_node_id"]))
    ids = [c["control_id"] for c in controls]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    nodes = sorted({c["pytest_node_id"] for c in controls})
    families = sorted({c["control_family"] for c in controls})
    return {
        "schema": SCHEMA,
        "generated_from": "harness/tests/test_*.py (actual source scan)",
        "control_count": len(controls),
        "test_node_count": len(nodes),
        "families": families,
        "duplicate_control_ids_across_nodes": dupes,
        "controls": controls,
    }


def digest(manifest: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8")
    ).hexdigest()


SCOPE_ROOT = Path(__file__).resolve().parent.parent.parent


def _resolve_target(raw: Path) -> Path:
    """Resolve the write target and refuse anything outside the authorized scope.

    A repo-relative path interpreted from ``harness/`` silently created a duplicated nested tree
    (``harness/Agrisence/.../A7/...``) that still looked like a successful write. A relative path is
    therefore always resolved against the scope root, and any target outside it is refused outright.
    """
    target = raw if raw.is_absolute() else (SCOPE_ROOT / raw)
    target = target.resolve()
    scope = SCOPE_ROOT.resolve()
    if scope != target and scope not in target.parents:
        raise SystemExit(
            f"REFUSED: manifest target {target} is outside the authorized A7 scope {scope}")
    return target


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    manifest = build()
    body = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    if "--write" in argv:
        target = _resolve_target(Path(argv[argv.index("--write") + 1]))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
        print(f"wrote {target}")
        print(f"control_count={manifest['control_count']}")
        print(f"test_node_count={manifest['test_node_count']}")
        print(f"manifest_sha256={digest(manifest)}")
        return 0
    if "--print" in argv:
        print(f"control_count={manifest['control_count']}")
        print(f"test_node_count={manifest['test_node_count']}")
        print(f"manifest_sha256={digest(manifest)}")
        return 0
    print("usage: python3 -m a7h.r3_control_manifest [--write PATH | --print]", file=sys.stderr)
    return 64


if __name__ == "__main__":
    raise SystemExit(main())
