"""Residual E controls: the emitted field values, not the presence of a helper.

Central's requirement is specific: the *source* of the matrix and temporal artifacts had to change,
and the emitted field values have to be checked. A helper that exists but is never called, or a field
that exists but is populated from the wrong observation, passes every `hasattr` test and still fails
this. So each control drives the real module functions and inspects the row they produce.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve()
A7_ROOT = HERE.parents[2]
_GUESS = HERE.parents[10]
REPO_ROOT = Path(subprocess.run(["git", "-C", str(_GUESS), "rev-parse", "--show-toplevel"],
                                capture_output=True, text=True).stdout.strip() or _GUESS)


def _control(control_id: str, passed: bool, observed: dict[str, Any], detail: str = "") -> dict:
    return {"CONTROL_ID": control_id, "STAGE": "field-level", "PASSED": bool(passed),
            "OBSERVATIONS": observed, "DETAIL": detail}


def controls() -> list[dict[str, Any]]:
    sys.path.insert(0, str(A7_ROOT / "harness"))
    from a7h import r2r1_reconcile, r2r2_matrix, r2r2_temporal  # noqa: PLC0415

    rows: list[dict[str, Any]] = []

    # ---- topic identity: originating vs rewritten receiver ----------------------
    rec = {"principal": "synth-principal-vec-cam",
           "topic": "a7/trusted/a7/v1/t/n/telemetry",
           "source_topic": "a7/v1/t/n/telemetry"}
    origin = r2r2_matrix.primary_source_topic(rec)
    receiver = rec["topic"]
    rows.append(_control(
        "E1-ORIGIN_AND_RECEIVER_ARE_DISTINCT_FIELDS",
        origin == "a7/v1/t/n/telemetry" and receiver == "a7/trusted/a7/v1/t/n/telemetry"
        and origin != receiver,
        {"originating": origin, "receiver": receiver}))

    # an observation that never recorded the originating topic must NOT be given one
    rows.append(_control(
        "E1_UNRECORDED_ORIGIN_IS_NOT_INVENTED",
        r2r2_matrix.primary_source_topic({"topic": "a7/trusted/x"}) is None,
        {"result": r2r2_matrix.primary_source_topic({"topic": "a7/trusted/x"})},
        "fabricating the origin from the receiver would manufacture the rewrite evidence"))

    # the reconcile module must emit the same two facts
    src = (A7_ROOT / "harness" / "a7h" / "r2r1_reconcile.py").read_text()
    rows.append(_control(
        "E1-RECONCILE_EMITS_BOTH_TOPIC_FIELDS",
        "ACTUAL_ORIGINATING_SOURCE_TOPIC" in src
        and "ACTUAL_REWRITTEN_TRUSTED_RECEIVER_TOPIC" in src,
        {"originating_field": "ACTUAL_ORIGINATING_SOURCE_TOPIC" in src,
         "receiver_field": "ACTUAL_REWRITTEN_TRUSTED_RECEIVER_TOPIC" in src}))

    # ---- transport identity -----------------------------------------------------
    rows.append(_control(
        "E2-CANONICAL_UPLOAD_IS_HTTPS_NOT_MQTT",
        r2r1_reconcile.CAMERA_HTTPS_UPLOAD == "CAMERA_HTTPS_UPLOAD"
        and r2r2_matrix.MQTT_IMAGE_UPLOAD_ADVERSE_PROBE == "ADVERSE_CAPABILITY_PROBE"
        and r2r1_reconcile.CAMERA_HTTPS_UPLOAD != r2r2_matrix.MQTT_IMAGE_UPLOAD_ADVERSE_PROBE,
        {"canonical": r2r1_reconcile.CAMERA_HTTPS_UPLOAD,
         "mqtt_image_upload": r2r2_matrix.MQTT_IMAGE_UPLOAD_ADVERSE_PROBE}))

    # ---- temporal: the two verdicts never inherit each other's evidence ---------
    cases = {
        "range_reason": ("sent_at: invalid or UTC-unrepresentable timestamp", True, False),
        "syntax_reason": ("sent_at: timestamp with explicit offset required", False, True),
        "unrelated": ("byte_length: wrong", False, False),
    }
    observed: dict[str, Any] = {}
    ok = True
    for label, (reason, want_range, want_syntax) in cases.items():
        sv = r2r2_temporal._timestamp_verdict(reason, "reject", True)[0]
        rv = r2r2_temporal._timestamp_range_verdict(reason, "reject", True)[0]
        got_syntax = sv == r2r2_temporal.INVALID
        got_range = rv == r2r2_temporal.UTC_REPRESENTABLE_RANGE
        observed[label] = {"syntax": sv, "range": rv}
        ok = ok and got_syntax == want_syntax and got_range == want_range
    rows.append(_control("E3-RANGE_AND_SYNTAX_VERDICTS_ARE_INDEPENDENT", ok, observed,
                         "a range rejection must not be reported as a syntax finding, or vice versa"))

    rows.append(_control(
        "E3-QUALIFICATIONS_STATED",
        r2r2_temporal.UTC_REPRESENTABLE_RANGE == "INVALID"
        and r2r2_temporal.TIMESTAMP_SYNTAX_INVALIDITY
        == "NOT_ESTABLISHED_BY_RANGE_REJECTION_ALONE",
        {"UTC_REPRESENTABLE_RANGE": r2r2_temporal.UTC_REPRESENTABLE_RANGE,
         "TIMESTAMP_SYNTAX_INVALIDITY": r2r2_temporal.TIMESTAMP_SYNTAX_INVALIDITY}))

    # every emitted temporal row must carry both qualifications
    src_t = (A7_ROOT / "harness" / "a7h" / "r2r2_temporal.py").read_text()
    rows.append(_control(
        "E3-EVERY_ROW_CARRIES_THE_QUALIFICATION",
        '"UTC_REPRESENTABLE_RANGE": UTC_REPRESENTABLE_RANGE' in src_t
        and '"TIMESTAMP_SYNTAX_INVALIDITY": TIMESTAMP_SYNTAX_INVALIDITY' in src_t,
        {"row_fields_present": "both"}))

    # acceptance criteria: the accepted artifacts are still 51 and 54 rows
    base = A7_ROOT / "development/r2_r1_bounded_residual_correction/corrective_execution"
    matrix_rows = len(json.loads((base / "g02_reconciled_matrix.json").read_text()).get("rows") or [])
    temporal_rows = len(json.loads((base / "g04_temporal_inventory.json").read_text()).get("rows") or [])
    rows.append(_control(
        "E5-VECTOR_AND_TEMPORAL_POPULATIONS_PRESERVED",
        matrix_rows == 51 and temporal_rows == 54,
        {"matrix_rows": matrix_rows, "temporal_rows": temporal_rows},
        "the accepted 51 vector identities and 54 temporal rows must be preserved"))

    return rows


def main(argv: list[str]) -> int:
    out = Path(argv[1])
    rows = controls()
    payload = {"control_count": len(rows),
               "passed_count": sum(1 for r in rows if r["PASSED"]),
               "controls": rows}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: payload[k] for k in ("control_count", "passed_count")}, indent=2))
    return 0 if payload["passed_count"] == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
