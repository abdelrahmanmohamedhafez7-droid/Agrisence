"""Deterministic calendar/accounting reference controls; no app or SQLite imported."""
from __future__ import annotations

from datetime import datetime, timezone
from fractions import Fraction
from zoneinfo import ZoneInfo
import json


def local_day(instant: datetime, zone) -> str:
    return instant.astimezone(zone).date().isoformat()


def usage(confirmations: list[tuple[datetime, float]], evaluation: datetime, zone) -> Fraction:
    day = local_day(evaluation, zone)
    return sum((Fraction(value) for when, value in confirmations if local_day(when, zone) == day), Fraction(0))


def main() -> int:
    utc = timezone.utc
    same_eval = datetime(2026, 6, 2, 12, 0, tzinfo=utc)
    same = [(datetime(2026, 6, 2, 11, 34, 47, tzinfo=utc), 148.0),
            (datetime(2026, 6, 2, 11, 41, 49, tzinfo=utc), 0.1)]
    boundary_eval = datetime(2026, 12, 3, 0, 19, 54, tzinfo=utc)
    boundary = [(datetime(2026, 12, 2, 23, 54, 41, tzinfo=utc), 148.0),
                (datetime(2026, 12, 3, 0, 1, 43, tzinfo=utc), 0.1)]
    same_total = usage(same, same_eval, utc)
    utc_boundary_total = usage(boundary, boundary_eval, utc)
    cairo_boundary_total = usage(boundary, boundary_eval, ZoneInfo("Africa/Cairo"))
    assert same_total == Fraction(148.0) + Fraction(0.1)
    assert utc_boundary_total == Fraction(0.1)
    assert cairo_boundary_total == Fraction(148.0) + Fraction(0.1)
    # Exact binary-float accounting: at a 149 mL cap, 148.0 + 0.1 + 0.9
    # exceeds 149 by binary64 representation, while 0.1 + 0.9 remains below.
    assert Fraction(148.0) + Fraction(0.1) + Fraction(0.9) > Fraction(149)
    assert Fraction(0.1) + Fraction(0.9) < Fraction(149)
    report = {
        "schema": "central-cp01-b-r4-calendar-reference-controls-v1",
        "scope": "STANDARD_LIBRARY_REFERENCE_ONLY_NOT_APPLICATION_OR_DATABASE_REPRODUCTION",
        "application_code_imported": False,
        "synthetic_database_used": False,
        "same_day": {"evaluation_utc": same_eval.isoformat(), "daily_exact_ml": str(same_total),
                     "expected_ml": str(Fraction(148.0) + Fraction(0.1)), "result": "PASS"},
        "utc_midnight_crossing": {"evaluation_utc": boundary_eval.isoformat(),
                                   "first_confirmation_utc": boundary[0][0].isoformat(),
                                   "second_confirmation_utc": boundary[1][0].isoformat(),
                                   "daily_exact_ml": str(utc_boundary_total),
                                   "previous_day_confirmation_excluded": True, "result": "PASS"},
        "timezone_control": {"zone": "Africa/Cairo", "evaluation_local_day": local_day(boundary_eval, ZoneInfo("Africa/Cairo")),
                              "daily_exact_ml": str(cairo_boundary_total),
                              "both_confirmations_same_local_day": True, "result": "PASS"},
        "dose_arithmetic": {"same_day_149_cap_0_9_dose_rejected": True,
                            "boundary_day_0_9_dose_fits_after_0_1_usage": True, "result": "PASS"},
        "limitation": "These controls establish the date-partition arithmetic only. They do not reproduce application persistence, trusted-farm configuration, SQL membership, or the historical S3 run.",
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
