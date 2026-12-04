"""A7-CP01-R3-R4 S06: temporal field values, checked per vector rather than per summary.

Two field-level defects are corrected here, and both were value errors rather than missing code:

1. ``CANONICAL_STREAM_IS_VALID_SELECTED_MQTT_ROUTE`` was computed as ``stream != "image_upload"``.
   That asks an MQTT question of a vector whose canonical transport is HTTPS, and answers "false",
   so all five camera-upload vectors - three of which the accepted validator *accepts* - were
   reported as invalid traffic. The question is now split: which transport the stream canonically
   uses, whether the vector is on the selected MQTT route, and whether the MQTT observation of it is
   an adverse probe.

2. ``image_receipt`` declared its command deadline as "owned by the downstream upload authority".
   A receipt is the outcome of an upload; it has no deadline to delegate. The deadline belongs to
   the command or capture request that started the work.

Every control reads the actual field values from the real inventory over the real 54-row matrix
(51 canonical vectors plus 3 that the accepted F01 authorities expose), built from the accepted
``F01Authorities`` and the accepted validator. None of them searches source text: a source search
would have passed before the correction as easily as after it.

The HTTPS canonical route and the adverse MQTT probe are both preserved: an ``image_upload`` vector
is still declared non-MQTT, and the matrix still records that an MQTT observation of it is a probe.
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from typing import Any

HARNESS = Path(__file__).resolve().parent.parent
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))

from a7h import r2r2_temporal as temporal  # noqa: E402
from a7h.f01reuse import F01Authorities  # noqa: E402
from a7h.synthetic import load_registry  # noqa: E402


def _inventory() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The real matrix: every vector the accepted authorities expose, with its recorded outcomes."""
    f01 = F01Authorities()
    registry = load_registry(f01.directions)
    rows = temporal.timestamp_inventory(f01, registry)
    return rows, temporal.summary(rows)


def run(out_path: Path) -> dict[str, Any]:
    controls: list[dict[str, Any]] = []

    def control(name: str, fn) -> None:
        try:
            controls.append({"control": name, "ok": True, "observed": fn()})
        except Exception as exc:  # noqa: BLE001
            controls.append({"control": name, "ok": False,
                             "observed": {"error": f"{type(exc).__name__}: {exc}",
                                          "assertion": str(exc)[:2000],
                                          "traceback": traceback.format_exc()[-2500:]}})

    # ------------------------------------------------------------------ 1. the HTTPS route is HTTPS
    def c1_camera_upload_is_https_not_a_broken_mqtt_route() -> dict[str, Any]:
        """Every ``image_upload`` vector is canonically HTTPS and is not on the MQTT route.

        The correction is not "stop flagging camera upload". It is that the flag now answers the
        question it names: these vectors are not on the MQTT route because they are not MQTT.
        """
        rows, _ = _inventory()
        upload = [r for r in rows if r["CANONICAL_STREAM"] == "image_upload"]
        assert len(upload) == 5, [r["VECTOR_ID"] for r in upload]
        wrong_transport = [r["VECTOR_ID"] for r in upload
                           if r["CANONICAL_TRANSPORT"] != "HTTPS"]
        assert wrong_transport == [], wrong_transport
        on_mqtt = [r["VECTOR_ID"] for r in upload if r["IS_ON_SELECTED_MQTT_ROUTE"] is not False]
        assert on_mqtt == [], on_mqtt
        not_probe = [r["VECTOR_ID"] for r in upload
                     if r["MQTT_OBSERVATION_IS_ADVERSE_PROBE"] is not True]
        assert not_probe == [], not_probe
        return {"camera_upload_vectors": [r["VECTOR_ID"] for r in upload],
                "transport": "HTTPS", "on_mqtt_route": False, "mqtt_observation": "adverse probe",
                "accepted_by_validator": [r["VECTOR_ID"] for r in upload
                                          if r["ACTUAL_F01_OUTCOME"] == "accept"]}

    # ------------------------------------------- 2. no vector's canonical route is called invalid
    def c2_no_canonical_route_is_reported_as_invalid() -> dict[str, Any]:
        """The defect stated as a property across the whole matrix, not only the camera rows.

        A stream whose transport is declared canonical cannot simultaneously be reported as an
        invalid route. Before the correction five rows violated this; the count is reported so the
        size of the previous error stays visible.
        """
        rows, summary = _inventory()
        # Rows with no canonical stream are unparseable vectors: they carry no route question, and
        # their absence of a stream is reported by control 7 rather than counted as a route defect.
        offenders = [r["VECTOR_ID"] for r in rows
                     if r["CANONICAL_STREAM"] and r["CANONICAL_TRANSPORT_DECLARED"] is not True]
        assert offenders == [], offenders
        old_style = [r["VECTOR_ID"] for r in rows
                     if r.get("CANONICAL_STREAM_IS_VALID_SELECTED_MQTT_ROUTE") is False]
        assert old_style == [], old_style
        return {"rows": len(rows),
                "rows_with_invalid_canonical_route": 0,
                "previously_flagged_by_the_old_predicate": summary[
                    "https_rows_misreported_as_invalid_mqtt_routes"],
                "note": ("the previous predicate was stream != 'image_upload'; it flagged the five "
                         "HTTPS vectors and nothing else, so its only effect was this error")}

    # ------------------------------------------------------- 3. an image receipt has no deadline
    def c3_image_receipt_has_no_command_deadline() -> dict[str, Any]:
        """A receipt carries no command deadline to delegate, and says so."""
        rows, _ = _inventory()
        receipts = [r for r in rows if r["CANONICAL_STREAM"] == "image_receipt"]
        assert receipts, "the matrix holds no image_receipt vector"
        authorities = {r["COMMAND_DEADLINE_AUTHORITY"] for r in receipts}
        assert authorities == {temporal.NOT_APPLICABLE}, authorities
        delegating = [r["VECTOR_ID"] for r in receipts
                      if "upload authority" in str(r["COMMAND_DEADLINE_AUTHORITY"])]
        assert delegating == [], delegating
        return {"receipt_vectors": [r["VECTOR_ID"] for r in receipts],
                "command_deadline_authority": sorted(authorities),
                "previously_asserted": "owned by the downstream upload authority",
                "why_that_was_wrong": ("a receipt is the outcome of an upload, not an instruction "
                                       "with a lifetime; a late receipt is a correlation fact")}

    # --------------------------------------------- 4. the streams that do own a deadline still say so
    def c4_commands_keep_their_deadline() -> dict[str, Any]:
        """The correction must not have erased the streams that genuinely delegate a deadline.

        A fix that made everything NOT_APPLICABLE would satisfy control 3 and be wrong: ``command``
        and ``capture_request`` do have an execution window owned downstream.
        """
        rows, _ = _inventory()
        owners = {}
        for stream in ("command", "capture_request"):
            values = {r["COMMAND_DEADLINE_AUTHORITY"] for r in rows
                      if r["CANONICAL_STREAM"] == stream}
            owners[stream] = sorted(values)
            assert values and values != {temporal.NOT_APPLICABLE}, (stream, values)
            assert all("downstream" in v for v in values), (stream, values)
        return {"command_deadline_owners": owners,
                "note": "a deadline belongs to the instruction that started the work"}

    # ---------------------------------------------- 5. the matrix and its artifacts are preserved
    def c5_matrix_shape_is_unchanged() -> dict[str, Any]:
        """54 rows, 20 admitted observations, freshness never adjudicated.

        These are the accepted properties of this artifact. A correction to two fields must not
        move them, and if it had, the correction would have been a redesign rather than a fix.
        """
        rows, summary = _inventory()
        assert summary["total_rows"] == 54, summary["total_rows"]
        assert len({r["VECTOR_ID"] for r in rows}) == 54, "vector ids are not unique"
        assert summary["freshness_adjudicated_rows"] == 0, summary["freshness_adjudicated_rows"]
        assert summary["A7_PRODUCTION_FRESHNESS_AUTHORITY"] == "NOT_ESTABLISHED"
        reconciliation = temporal.admitted_reconciliation(F01Authorities(), rows)
        # The admitted count comes from the accepted run's own controls record. With no such path
        # supplied this invocation reconciles zero observations, and *says* zero: asserting a
        # remembered total of 20 here would be asserting a number this call never measured.
        admitted = reconciliation["previously_admitted_timestamp_bearing_observations"]
        if admitted:
            assert admitted == 20, admitted
        return {"total_rows": summary["total_rows"],
                "unique_vector_ids": 54,
                "admitted_observations": admitted,
                "admitted_source": ("no controls record supplied to this invocation; the count is "
                                    "not evidence either way"),
                "freshness_adjudicated_rows": 0,
                "production_freshness_authority": summary["A7_PRODUCTION_FRESHNESS_AUTHORITY"]}

    # ------------------------------------- 6. syntax validity is not inferred from a range rejection
    def c6_range_rejection_is_not_a_syntax_finding() -> dict[str, Any]:
        """The qualification this artifact exists to preserve, checked by value.

        A vector rejected by the range rule must not be reported as syntactically invalid, and the
        validator's reason must be the one that produced the verdict.
        """
        rows, _ = _inventory()
        range_rejected = [r for r in rows if r["TIMESTAMP_RANGE_VALIDITY"] == temporal.UTC_REPRESENTABLE_RANGE]
        assert range_rejected, "no vector is rejected by the range rule; the matrix changed"
        misread = [r["VECTOR_ID"] for r in range_rejected
                   if r["TIMESTAMP_SYNTAX_VALIDITY"] == temporal.INVALID]
        assert misread == [], misread
        unattributed = [r["VECTOR_ID"] for r in range_rejected
                        if "sent_at" not in str(r["TIMESTAMP_RANGE_BASIS"])]
        assert unattributed == [], unattributed
        return {"range_rejected_vectors": [r["VECTOR_ID"] for r in range_rejected],
                "syntax_verdict_for_them": sorted({r["TIMESTAMP_SYNTAX_VALIDITY"]
                                                   for r in range_rejected}),
                "syntax_invalidity_qualification": temporal.TIMESTAMP_SYNTAX_INVALIDITY}

    # ---------------------------------------- 7. the transport map covers every vector that has one
    def c7_every_stream_has_a_declared_transport() -> dict[str, Any]:
        """A stream with no declared transport would fall back to NOT_APPLICABLE and read as a pass.

        Absence read as a negative is the same defect class as S04's missing ``authorized`` key, so
        it is checked rather than assumed: every stream in the matrix must be in the map.
        """
        rows, _ = _inventory()
        streams = sorted({r["CANONICAL_STREAM"] for r in rows if r["CANONICAL_STREAM"]})
        undeclared = [s for s in streams if s not in temporal.CANONICAL_TRANSPORT]
        assert undeclared == [], undeclared
        unknown = [r["VECTOR_ID"] for r in rows
                   if r["CANONICAL_STREAM"] and r["CANONICAL_TRANSPORT"] == temporal.NOT_APPLICABLE]
        assert unknown == [], unknown
        by_transport: dict[str, int] = {}
        for row in rows:
            if row["CANONICAL_STREAM"]:
                by_transport[row["CANONICAL_TRANSPORT"]] = (
                    by_transport.get(row["CANONICAL_TRANSPORT"], 0) + 1)
        return {"streams": streams, "undeclared": [],
                "vectors_per_transport": by_transport,
                "rows_without_a_stream": sum(1 for r in rows if not r["CANONICAL_STREAM"])}

    control("S06-1-CAMERA_UPLOAD_IS_HTTPS", c1_camera_upload_is_https_not_a_broken_mqtt_route)
    control("S06-2-NO_CANONICAL_ROUTE_CALLED_INVALID", c2_no_canonical_route_is_reported_as_invalid)
    control("S06-3-IMAGE_RECEIPT_HAS_NO_DEADLINE", c3_image_receipt_has_no_command_deadline)
    control("S06-4-COMMANDS_KEEP_THEIR_DEADLINE", c4_commands_keep_their_deadline)
    control("S06-5-MATRIX_SHAPE_PRESERVED", c5_matrix_shape_is_unchanged)
    control("S06-6-RANGE_IS_NOT_SYNTAX", c6_range_rejection_is_not_a_syntax_finding)
    control("S06-7-EVERY_STREAM_HAS_A_TRANSPORT", c7_every_stream_has_a_declared_transport)

    passed = sum(1 for c in controls if c["ok"])
    payload = {"suite": "r3_r4_s06_controls", "total": len(controls), "passed": passed,
               "failed": [c["control"] for c in controls if not c["ok"]], "controls": controls}
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"{passed}/{len(controls)} S06 controls OK")
    for c in controls:
        print(("OK   " if c["ok"] else "FAIL ") + c["control"])
    return payload


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    out = Path(argv[0]) if argv else Path("/tmp/s06.json")
    return 0 if not run(out)["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
