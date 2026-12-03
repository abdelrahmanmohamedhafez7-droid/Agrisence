"""Emit the reconciled matrix and inventories from the executed observations.

This runs after ``test_16`` in the same session, so the control recorder already
holds this candidate's actual observations. It asserts only that emission is
complete and internally consistent; the substantive assertions live in
``test_16``.
"""

from __future__ import annotations

import json
import os

import pytest

from a7h import r2r1_reconcile as rc
from a7h import r2r1_temporal as tp
from r2r1_emit_evidence import emit

CORRECTIVE_CANDIDATE = os.environ.get("A7_CORRECTIVE_CANDIDATE", "UNRECORDED")


@pytest.fixture(scope="module")
def previous_controls() -> object:
    path = os.environ.get("A7_PREVIOUS_CONTROLS_JSON")
    from pathlib import Path
    return Path(path) if path else None


def test_r2r1_g02_emit_reconciled_matrix(run_root, f01, registry, recorder,
                                         previous_controls):
    controls_path = run_root.base / "controls.json"
    produced = emit(run_root.base, f01, registry, candidate=CORRECTIVE_CANDIDATE,
                    previous_controls_path=previous_controls)

    with recorder.control(
        "A7-R2R1-G02", family="reconciliation",
        title="complete machine-readable reconciliation of all 51 selected vectors",
        expected=("every selected vector appears exactly once with its canonical source identity, "
                  "its applicability classification and either this candidate's corrective "
                  "observation or an explicitly attributed reused observation"),
        causal_stage="matrix_reconciliation",
    ) as ctl:
        assert produced["cases"] == 51
        completeness = produced["completeness"]
        assert completeness["complete_distinct_inventory"], completeness
        assert completeness["duplicate_ids"] == []
        assert completeness["missing_ids"] == []
        assert completeness["unexpected_ids"] == []

        summary = produced["summary"]
        status = summary["reconciliation_status"]
        # The corrective candidate must have produced real observations, not a PREDICTED_ONLY table.
        assert status["CORRECTIVE_CANDIDATE_OBSERVATION"] >= 15, status
        assert status["REUSED_PRIOR_OBSERVATION"] >= 30, status
        classification = summary["classification"]
        assert classification["STRUCTURAL_INGRESS_EXPERIMENT"] == 3, classification
        assert classification["BROKER_AUTHORIZATION_DENIAL"] == 12, classification
        assert classification["GENUINELY_NONAPPLICABLE_ROUTE"] == 0, classification
        assert classification["NEGATIVE_MQTT_CAPABILITY_PROBE"] == 5, classification
        assert classification["POSITIVE_SELECTED_ROUTE_APPLICABLE"] == 31, classification
        # camera upload is canonical HTTPS: never counted as a positive MQTT route
        uploads = [r for r in produced["rows"] if r["CANONICAL_STREAM"] == "image_upload"]
        assert len(uploads) == 5, len(uploads)
        assert not any(r["POSITIVE_SELECTED_ROUTE_APPLICABILITY"] for r in uploads)

        corpus = rc.corpus_identity(f01)
        assert corpus["matches_expected"], corpus
        pop = rc.population(f01)
        assert pop["total_canonical_vectors"] == 54
        assert pop["selected_v3_vectors"] == 51

        ctl.observe(
            completeness=completeness, summary=summary, corpus=corpus, population=pop,
            controls_path=str(controls_path),
            emitted_files=produced["files"],
            candidate=CORRECTIVE_CANDIDATE)
        ctl.note("The previous PREDICTED matrix is preserved unchanged and remains attributed to "
                 "candidate a5e26bba. Rows here never present a reused observation as evidence "
                 "for the corrective candidate.")
        ctl.finish("PASS")


def test_r2r1_g04c_temporal_inventory_complete(f01, registry, recorder, run_root):
    rows = tp.temporal_inventory(f01, registry)
    summary = tp.summary(rows)
    recon = tp.admitted_sent_at_reconciliation(f01, registry)
    with recorder.control(
        "A7-R2R1-G04c", family="temporal_analysis",
        title="complete temporal-policy inventory and reconciliation of the earlier annotation",
        expected=("all 54 vectors classified; every timestamp-bearing vector is recorded as "
                  "validated-but-not-adjudicated; the earlier six-vector annotation is shown to "
                  "be a subset of the admitted timestamp-bearing population; no freshness "
                  "authority is invented"),
        causal_stage="temporal_inventory",
    ) as ctl:
        assert len(rows) == 54
        assert summary["freshness_adjudicated_rows"] == 0
        assert summary["A7_PRODUCTION_FRESHNESS_AUTHORITY"] == "NOT_ESTABLISHED"
        assert recon["source_vectors_carrying_sent_at"] == 51, recon
        assert recon["source_vectors_carrying_sent_at"] > recon["earlier_r2_annotated_count"]
        assert recon["source_vectors_carrying_sent_at_up"] == 39, recon
        ctl.observe(rows=len(rows), summary=summary, reconciliation=recon)
        ctl.note("Production freshness remains a mandatory downstream requirement owned by F02-C; "
                 "A7 implements no freshness, replay window or clock authority.")
        ctl.finish("PASS")
