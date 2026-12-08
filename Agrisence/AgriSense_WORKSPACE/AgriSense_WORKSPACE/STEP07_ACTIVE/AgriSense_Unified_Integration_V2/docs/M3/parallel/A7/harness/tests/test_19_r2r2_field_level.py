"""A7-CP01-R2-R2 — field-level assertions over the actual exported artifacts.

Central's instruction is explicit: do not mark G02 complete because a classification count is
correct. These controls re-read the emitted JSON *and* CSV from disk and assert the actual field
values, including the five camera HTTPS fields, the three structural rows' absent canonical
transport, expected-versus-actual context separation, observation attribution, and the preservation
of all 51 original wire identities.

They also re-read the emitted temporal inventory and assert timestamp presence is not reported as
timestamp validity.
"""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path

from a7h import r2r2_matrix as m2

CAMERA_VECTORS = (
    "image_upload", "image_upload_0", "image_upload_1",
    "image_upload_15728640", "image_upload_15728641",
)
STRUCTURAL = ("duplicate_keys", "underflow", "malformed")
CAMERA_DENIED = (
    "capture_request", "image_receipt", "image_receipt_0", "image_receipt_1",
    "image_receipt_15728640", "image_receipt_15728641",
)


# the previous checkpoint published its evidence records directly under corrective_execution/
_PRESERVED_EVIDENCE_REL = Path(
    "development/r2_r1_bounded_residual_correction/corrective_execution")


def _a7_root() -> Path:
    """Locate the A7 write root by walking up until the preserved evidence tree is found.

    Hard-coding a parent index is brittle: the harness lives at a fixed depth inside the A7 root but
    the checkout location varies. Walking up is stable across checkouts.
    """
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / _PRESERVED_EVIDENCE_REL).exists():
            return parent
    raise AssertionError(f"could not locate the A7 root from {here}")


def _previous_controls() -> Path | None:
    path = os.environ.get("A7_PREVIOUS_CONTROLS_JSON")
    return Path(path) if path else None


def _load(out: Path):
    return json.loads((out / "g02_corrected_matrix.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# G02 — actual emitted field values
# ---------------------------------------------------------------------------
def test_r2r2_g02_emitted_fields(run_root, f01, registry, recorder):
    out = run_root.base / "evidence"
    candidate = os.environ.get("A7_CORRECTIVE_CANDIDATE", "UNSPECIFIED")
    previous = _previous_controls()
    controls = {}
    cpath = run_root.base / "controls.json"
    if cpath.exists():
        payload = json.loads(cpath.read_text(encoding="utf-8"))
        controls = {c["control_id"]: c for c in payload.get("controls", [])}

    # Finite negative discriminator: with no actual observation source, none
    # of the canonical predictions may masquerade as a reused observation.
    missing = m2.build_rows(f01, registry, candidate=candidate,
                            previous_controls_path=None, controls={}, previous_evidence_dir=None)
    assert len(missing) == 51
    assert all(row["RECONCILIATION_STATUS"] == "NOT_RUN"
               and row["OBSERVATION_RECORD_COUNT"] == 0
               and row["ACTUAL_EVIDENCE_REFERENCE"] is None for row in missing)
    assert m2.summary(missing)["reconciliation_status"]["NOT_RUN"] == 51
    preserved_evidence = _a7_root() / _PRESERVED_EVIDENCE_REL
    assert preserved_evidence.exists(), preserved_evidence
    m2.emit(out, f01, registry, candidate=candidate,
            previous_controls_path=previous, controls=controls,
            previous_evidence_dir=preserved_evidence)

    with recorder.control(
        "A7-R2R2-G02", family="reconciliation",
        title="corrected 51-vector matrix: actual emitted fields, not just counts",
        expected=("the emitted artifacts describe camera upload as HTTPS with adverse MQTT probes, "
                  "structurally invalid vectors as having no canonical transport, and keep expected "
                  "canonical context separate from actual experimental context for every row"),
        causal_stage="matrix_reconciliation",
    ) as ctl:
        doc = _load(out)
        rows = doc["rows"]
        by = {r["VECTOR_ID"]: r for r in rows}

        assert len(rows) == 51, len(rows)
        assert doc["completeness"]["complete_distinct_inventory"] is True
        assert not doc["completeness"]["missing_ids"]
        assert not doc["completeness"]["duplicate_ids"]
        assert not doc["completeness"]["unexpected_ids"]

        # ---- corpus identity and population ------------------------------------------
        corpus = doc["corpus"]
        assert corpus["immutable_source_sha256"] == (
            "2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848")
        assert corpus["matches_expected"] is True
        pop = doc["population"]
        assert pop["total_canonical_vectors"] == 54
        assert pop["selected_v3_vectors"] == 51
        assert pop["source_accept_expected"] == 32
        assert pop["source_reject_expected"] == 19

        # ---- five camera HTTPS fields ------------------------------------------------
        for vid in CAMERA_VECTORS:
            row = by[vid]
            assert row["CANONICAL_REQUIRED_TRANSPORT"] == m2.CAMERA_HTTPS_UPLOAD, (vid, row["CANONICAL_REQUIRED_TRANSPORT"])
            assert row["ACTUAL_EXPERIMENTAL_PROBE_TRANSPORT"] == m2.NEGATIVE_MQTT_PROBE, (vid, row["ACTUAL_EXPERIMENTAL_PROBE_TRANSPORT"])
            assert row["POSITIVE_SELECTED_ROUTE_APPLICABILITY"] is False, vid
            assert row["NEGATIVE_SELECTED_ROUTE_PROBE_APPLICABILITY"] is True, vid

        # ---- three structural rows: no invented canonical transport -------------------
        for vid in STRUCTURAL:
            row = by[vid]
            assert row["CANONICAL_REQUIRED_TRANSPORT"] == m2.NO_CANONICAL_STREAM, (vid, row["CANONICAL_REQUIRED_TRANSPORT"])
            assert row["CANONICAL_STREAM"] is None, vid
            assert row["CANONICAL_DIRECTION"] is None, vid
            assert row["EXPECTED_CANONICAL_PRINCIPAL"] is None, vid
            assert row["EXPECTED_CANONICAL_TOPIC"] is None, vid
            assert row["ACTUAL_EXPERIMENTAL_PROBE_TRANSPORT"] == m2.STRUCTURAL_PROBE, vid
            # the actual ingress attributes must still be the real ones
            assert row["ACTUAL_EXPERIMENTAL_TOPIC"], vid
            assert row["ACTUAL_EXPERIMENTAL_PRINCIPAL"], vid

        # ---- no contradictory route descriptions -------------------------------------
        for row in rows:
            assert not (row["CANONICAL_REQUIRED_TRANSPORT"] == m2.CAMERA_HTTPS_UPLOAD
                        and row["POSITIVE_SELECTED_ROUTE_APPLICABILITY"] is True), row["VECTOR_ID"]
            assert not (row["CANONICAL_STREAM"] == "image_upload"
                        and row["CANONICAL_DIRECTION"] is None), row["VECTOR_ID"]

        # ---- expected versus actual context separation -------------------------------
        separated = 0
        for row in rows:
            if row["EXPECTED_CANONICAL_PRINCIPAL"] is not None:
                separated += 1
                assert row["ACTUAL_EXPERIMENTAL_PRINCIPAL"] is not None, row["VECTOR_ID"]
                assert row["ACTUAL_EXPERIMENTAL_TOPIC"] is not None, row["VECTOR_ID"]
            assert row["ACTUAL_EXECUTION_CONTROL_ID"] is not None, row["VECTOR_ID"]
            assert row["ACTUAL_EXECUTION_CANDIDATE"] is not None, row["VECTOR_ID"]
            assert row["ACTUAL_EVIDENCE_REFERENCE"] is not None, row["VECTOR_ID"]
            assert row["ACTUAL_OBSERVED_OUTCOME"] is not None, row["VECTOR_ID"]
            assert row["RECONCILIATION_STATUS"] != "PREDICTED_ONLY", row["VECTOR_ID"]
            assert row["RECONCILIATION_STATUS"] != "NOT_RUN", row["VECTOR_ID"]
        assert separated == 48, separated  # 51 minus the 3 structurally unparsable rows

        # ---- attribution of historical vs new observations ---------------------------
        camera_denied_attributed = 0
        for vid in CAMERA_DENIED:
            row = by[vid]
            sources = row["OBSERVATION_SOURCES"]
            recs = row["OBSERVATION_RECORDS"]
            new = [r for r in recs if r["observation_source"] == "A7-R2R2-G06"
                   and r["candidate"] == candidate]
            historical = [r for r in recs if r["candidate"] != candidate]
            # Current G01/G01b can also occur in a full campaign. Do not classify
            # those as historical merely because their control ID is not G06.
            current_other = [r for r in recs if r["candidate"] == candidate
                             and r["observation_source"] != "A7-R2R2-G06"]
            assert all(r["observation_source"] in ("A7-R2R1-G01", "A7-R2R1-G01b")
                       for r in current_other), vid
            assert new, (vid, sources)
            assert new[0]["principal"] == m2.CAMERA_PRINCIPAL, (vid, new[0]["principal"])
            assert new[0]["principal_scope"] == "camera principal", vid
            assert new[0]["puback_reason_code"] == 135, (vid, new[0].get("puback_reason_code"))
            assert new[0]["admitted"] is False, vid
            # a prior observation for this vector must survive alongside the new one, under its own
            # original candidate attribution; it is never replaced by this candidate's record
            assert historical, (vid, "prior observation must be preserved, not replaced")
            for rec in historical:
                assert rec["candidate"] != candidate, (vid, "prior record misattributed to this candidate")
                assert rec["observation_source"] in ("A7-R2-B:live", "A7-R2R1-G01", "A7-R2R1-G01b"), vid
            camera_denied_attributed += 1
        assert camera_denied_attributed == 6

        # historical main-principal denials must NOT be relabelled as camera observations
        main_denied = [vid for vid in ("command_window_a", "command_window_b", "command_pump",
                                       "command_pump_stop", "null_scope", "noncanonical_scope")]
        for vid in main_denied:
            row = by[vid]
            for rec in row["OBSERVATION_RECORDS"]:
                assert rec["observation_source"] != "A7-R2R2-G06", (vid, "main-principal case cannot appear in the camera control")

        # ---- all 51 original wire identities preserved -------------------------------
        preserved = 0
        for row in rows:
            vec = f01.vector(row["VECTOR_ID"])
            import hashlib
            assert row["ORIGINAL_WIRE_SHA256"] == hashlib.sha256(vec.wire_bytes).hexdigest(), row["VECTOR_ID"]
            assert row["ORIGINAL_WIRE_LENGTH"] == len(vec.wire_bytes), row["VECTOR_ID"]
            preserved += 1
        assert preserved == 51

        # ---- CSV re-read: the exported table must carry the same values --------------
        with (out / "g02_corrected_matrix.csv").open(newline="", encoding="utf-8") as fh:
            csv_rows = list(csv.DictReader(fh))
        assert len(csv_rows) == 51, len(csv_rows)
        csv_by = {r["VECTOR_ID"]: r for r in csv_rows}
        for vid in CAMERA_VECTORS:
            assert csv_by[vid]["CANONICAL_REQUIRED_TRANSPORT"] == m2.CAMERA_HTTPS_UPLOAD, vid
            assert csv_by[vid]["ACTUAL_EXPERIMENTAL_PROBE_TRANSPORT"] == m2.NEGATIVE_MQTT_PROBE, vid
            assert csv_by[vid]["POSITIVE_SELECTED_ROUTE_APPLICABILITY"] == "False", vid
        for vid in STRUCTURAL:
            assert csv_by[vid]["CANONICAL_REQUIRED_TRANSPORT"] == m2.NO_CANONICAL_STREAM, vid
        # the CSV must carry the observation list, not a flattened single outcome
        assert json.loads(csv_by["capture_request"]["OBSERVATION_RECORDS"]), "csv loses records"

        ctl.observe(
            rows=len(rows),
            camera_rows_checked=list(CAMERA_VECTORS),
            structural_rows_checked=list(STRUCTURAL),
            camera_denied_attributed=camera_denied_attributed,
            expected_actual_separated=separated,
            wire_identities_preserved=preserved,
            csv_rows=len(csv_rows),
            summary=doc["summary"],
            files=["g02_corrected_matrix.json", "g02_corrected_matrix.csv",
                   "g02_corrected_summary.json"],
        )
        ctl.note("The earlier PREDICTED and RECONCILED matrices are preserved unchanged; this is a "
                 "new corrected artifact, not an edit of theirs.")
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# G04 — timestamp presence is not timestamp validity
# ---------------------------------------------------------------------------
def test_r2r2_g04_temporal_attribution(run_root, f01, registry, recorder):
    from a7h import r2r2_temporal as t2

    out = run_root.base / "evidence"
    rows = t2.timestamp_inventory(f01, registry)
    summary = t2.summary(rows)
    recon = t2.admitted_reconciliation(f01, rows, _previous_controls())
    (out / "g04_corrected_temporal.json").write_text(
        json.dumps({"rows": rows, "summary": summary, "reconciliation": recon},
                   indent=2, sort_keys=True) + "\n", encoding="utf-8")

    with recorder.control(
        "A7-R2R2-G04", family="temporal_analysis",
        title="attributable timestamp validation outcomes across all 54 canonical vectors",
        expected=("every vector separates timestamp presence from actual validation outcome; "
                  "utc_overflow is attributed to the sent_at range rule; a rejection on another "
                  "field is not read as a sent_at verdict; no freshness is adjudicated anywhere"),
        causal_stage="temporal_inventory",
    ) as ctl:
        assert len(rows) == 54, len(rows)
        by = {r["VECTOR_ID"]: r for r in rows}

        # the previously asserted, incorrect inference must be gone
        for row in rows:
            assert "TIMESTAMP_SYNTAX_VALIDATED_BY_F01" not in row, row["VECTOR_ID"]
            assert "TIMESTAMP_RANGE_VALIDATED_BY_F01" not in row, row["VECTOR_ID"]

        # ---- population reconciliation -----------------------------------------------
        assert summary["timestamp_present"] == 51, summary
        assert summary["timestamp_absent"] == 3, summary
        assert summary["timestamp_up_direction"] == 39, summary
        assert summary["timestamp_down_direction"] == 12, summary
        assert summary["unparseable_rows"] == 3, summary
        assert summary["freshness_adjudicated_rows"] == 0, summary
        assert summary["A7_PRODUCTION_FRESHNESS_AUTHORITY"] == "NOT_ESTABLISHED"
        assert summary["F02_C_PRODUCTION_FRESHNESS_CLOSURE"] == "MANDATORY_DOWNSTREAM_REQUIREMENT"
        assert summary["camera_https_rows"] == 5

        # ---- adverse timestamp example: utc_overflow --------------------------------
        overflow = by["utc_overflow"]
        assert overflow["TIMESTAMP_PRESENT"] is True
        assert overflow["ACTUAL_VALIDATION_INVOKED"] is True
        assert overflow["ACTUAL_F01_OUTCOME"] == "reject"
        assert overflow["TIMESTAMP_RANGE_VALIDITY"] == "INVALID", overflow
        assert "sent_at" in (overflow["TIMESTAMP_RANGE_BASIS"] or "")
        assert overflow["OTHER_TIMESTAMP_FIELDS"]["REJECTED_FIELD_IS_SENT_AT"] is True

        # ---- a rejection on a different timestamp field must not be misattributed ----
        evidence_ts = by["operation_bad_evidence_timestamp"]
        assert evidence_ts["TIMESTAMP_PRESENT"] is True
        assert evidence_ts["TIMESTAMP_SYNTAX_VALIDITY"] == "NOT_ESTABLISHED", evidence_ts
        assert evidence_ts["OTHER_TIMESTAMP_FIELDS"]["REJECTED_FIELD"] == "evidence_timestamp"
        assert evidence_ts["OTHER_TIMESTAMP_FIELDS"]["REJECTED_FIELD_IS_SENT_AT"] is False

        # ---- accepted vectors establish validity, rejected-on-other-field do not -----
        assert summary["timestamp_syntax_valid"] == summary["actual_f01_accept"] == 33
        # The accepted temporal correction expressly distinguishes range rejection
        # from syntax rejection. Actual immutable F01 evaluation yields two range
        # rejections, not a syntax finding. Retain the field-scoped boundary checks.
        assert overflow["TIMESTAMP_SYNTAX_VALIDITY"] == "NOT_ESTABLISHED", overflow
        assert summary["timestamp_syntax_invalid"] == 0
        assert summary["timestamp_syntax_not_established"] == 18
        assert summary["timestamp_range_utc_unrepresentable"] == 2
        assert summary["range_rejections_are_not_syntax_findings"] is True
        assert summary["timestamp_syntax_valid"] + summary["timestamp_syntax_invalid"] \
            + summary["timestamp_syntax_not_established"] == 51

        # ---- stream-specific authority ----------------------------------------------
        # The route question is per transport. The previous assertion here read
        # CANONICAL_STREAM_IS_VALID_SELECTED_MQTT_ROUTE is False for image_upload, which is true of a
        # field that should never have been computed that way: camera upload is canonically HTTPS, so
        # asking whether it is a valid *MQTT route* marks an accepted, correctly-routed stream as
        # invalid traffic. The test asserted the defect, so correcting the module alone would have
        # left the suite demanding the bug.
        assert by["image_upload"]["CANONICAL_TRANSPORT"] == "HTTPS"
        assert by["image_upload"]["IS_ON_SELECTED_MQTT_ROUTE"] is False
        assert by["image_upload"]["MQTT_OBSERVATION_IS_ADVERSE_PROBE"] is True
        assert by["image_upload"]["CANONICAL_TRANSPORT_DECLARED"] is True
        assert by["telemetry"]["CANONICAL_TRANSPORT"] == "MQTT_V3_OVER_TLS"
        assert by["telemetry"]["IS_ON_SELECTED_MQTT_ROUTE"] is True
        # stream-specific authority is asserted over the canonical 54-row population, which is
        # where downstream-only streams such as `command` legitimately appear; the matrix is the
        # 51 selected-v3 population and must not be conflated with it.
        assert len(rows) == 54
        inventory_ids = set(by)
        selected_ids = {v.vector_id for v in f01.v3_vectors()}
        # the three unselected legacy/protocol-probe vectors are the only members of the canonical
        # inventory that are not in the selected v3 population
        assert inventory_ids - selected_ids == {
            "legacy_v2_compatible", "legacy_v2_pump_result", "v3_requires_explicit_selection",
        }, inventory_ids - selected_ids
        for vid in ("capture_request", "image_receipt"):
            assert "downstream" in (by[vid]["APPLICATION_FRESHNESS_OWNER"] or ""), vid
        # A receipt is a correlation outcome, not a command with its own deadline.
        assert by["image_receipt"]["COMMAND_DEADLINE_AUTHORITY"] == "NOT_APPLICABLE"
        assert by["heartbeat"]["COMMAND_DEADLINE_AUTHORITY"] == "NOT_APPLICABLE"
        assert by["capture_request"]["COMMAND_DEADLINE_AUTHORITY"] != "NOT_APPLICABLE"
        for vid in STRUCTURAL:
            assert by[vid]["TIMESTAMP_VALIDATION_APPLICABLE"] is False, vid
            assert by[vid]["ACTUAL_F01_OUTCOME"] == "NOT_REACHED", vid

        # ---- admitted reconciliation uses recorded identities, not inference -------
        assert recon["previously_admitted_timestamp_bearing_observations"] == 20, recon
        assert len(recon["admitted_detail"]) == 20
        for entry in recon["admitted_detail"]:
            assert entry["candidate"] == "a5e26bbab77b85239baec0049af5759d0f5b05fa"
            assert entry["source_derived_from_admission"] == "NOT_INFERRED_FROM_TIMESTAMP_PRESENCE"
            assert entry["timestamp_present"] is True

        ctl.observe(summary=summary, reconciliation_counts={
            "admitted": recon["previously_admitted_timestamp_bearing_observations"],
            "earlier_annotation": recon["earlier_r2_annotated_count"],
        }, utc_overflow={
            "syntax": overflow["TIMESTAMP_SYNTAX_VALIDITY"],
            "range": overflow["TIMESTAMP_RANGE_VALIDITY"],
            "basis": overflow["TIMESTAMP_RANGE_BASIS"],
        }, evidence_timestamp_case={
            "syntax": evidence_ts["TIMESTAMP_SYNTAX_VALIDITY"],
            "rejected_field": evidence_ts["OTHER_TIMESTAMP_FIELDS"]["REJECTED_FIELD"],
        })
        ctl.finish("PASS")
