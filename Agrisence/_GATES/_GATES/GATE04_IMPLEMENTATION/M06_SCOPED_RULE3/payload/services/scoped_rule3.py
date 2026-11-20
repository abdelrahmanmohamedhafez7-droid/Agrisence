"""Gate04 M06: non-actuating Rule 3 review of ONE scoped climate snapshot.

This is deliberately a separate development endpoint, not an automatic green-
house controller and not the legacy global-buffer workflow. Do not interpret
its read-only environmental review as an irrigation authorization.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite

from config.settings import BASE_DIR
from rules.common import Reading, RESULT_STATUSES
from rules.rule3_dynamic import assess_greenhouse
from services.scoped_climate import (
    ScopedClimateError,
    infer_scoped_climate_with_snapshot,
)
from services.scoped_readings import ScopeKey, ScopedReadingStore


def _finite_prediction(prediction: dict, key: str, lower: float, upper: float) -> float:
    value = prediction.get(key)
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not isfinite(float(value)) or not lower <= float(value) <= upper):
        raise ScopedClimateError(422, 'invalid_climate_prediction',
                                 'Scoped climate prediction has an unavailable or invalid output')
    return float(value)


def _as_reading(raw: dict, feature: str, unit: str, when: datetime) -> Reading:
    # Model feature values are readings from the same scoped window; metadata
    # is explicit. Never claim that outside model inputs came from Weather API.
    return Reading(value=raw[feature], unit=unit, timestamp=when,
                   quality='ok', source='scoped_model_input_not_verified_weather')


def review_scoped_environment(
    store: ScopedReadingStore, scope: ScopeKey, *,
    stage: str, local_datetime: datetime,
) -> dict:
    if local_datetime.tzinfo is None or local_datetime.utcoffset() is None:
        raise ScopedClimateError(422, 'invalid_local_datetime', 'Timezone offset is required')
    # The local clock is supplied by the caller; we cannot infer the farm's
    # time zone. Limit skew so day/night profile is not evaluated at a random time.
    now = datetime.now(timezone.utc)
    if abs((now - local_datetime.astimezone(timezone.utc)).total_seconds()) > 900:
        raise ScopedClimateError(422, 'local_datetime_out_of_window',
                                 'Local datetime must represent the current review window')

    climate, window = infer_scoped_climate_with_snapshot(store, scope)
    last = window[-1]
    ts = last['timestamp']
    if abs((local_datetime.astimezone(timezone.utc) - ts.astimezone(timezone.utc)).total_seconds()) > 900:
        raise ScopedClimateError(422, 'local_datetime_mismatches_readings',
                                 'Local datetime is inconsistent with the scoped readings')
    prediction = climate.get('prediction')
    if not isinstance(prediction, dict):
        raise ScopedClimateError(422, 'invalid_climate_prediction', 'Climate prediction missing')
    pred_t = _finite_prediction(prediction, 'Predicted_Tair', -10, 60)
    pred_rh = _finite_prediction(prediction, 'Predicted_Rhair', 0, 100)
    try:
        observed = {
            'temperature': _as_reading(last, 'Tair', '°C', ts),
            'humidity': _as_reading(last, 'Rhair', '%RH', ts),
            'co2': _as_reading(last, 'CO2air', 'ppm', ts),
            'outside_t': _as_reading(last, 'Tout', '°C', ts),
            'outside_rh': _as_reading(last, 'Rhout', '%RH', ts),
        }
        assessed = assess_greenhouse(
            crop=scope.crop_id,
            stage=stage,
            local_dt=local_datetime,
            air_t=observed['temperature'],
            air_rh=observed['humidity'],
            co2=observed['co2'],
            outside_t=observed['outside_t'],
            outside_rh=observed['outside_rh'],
            ppfd_series=None,  # Iglob is NOT a PPFD time-series.
            soil_result=None,
            forecast={'temp_10m': pred_t, 'rh_10m': pred_rh},
            profile_file=BASE_DIR / 'config' / 'profiles_dynamic_draft.json',
            devices=None,       # No physical device information or authorization.
            now=now,
        )
    except ScopedClimateError:
        raise
    except Exception as exc:
        raise ScopedClimateError(503, 'rule3_review_unavailable',
                                 'Read-only environmental review could not be completed') from exc

    raw = assessed.to_dict()
    if raw.get('status') not in RESULT_STATUSES:
        raise ScopedClimateError(503, 'invalid_rule3_result', 'Rule 3 returned an unknown status')
    # Fail closed even if a future profile or Rule 3 version tries to publish
    # executable device instructions. There is *no* command dispatch here.
    details = raw.get('details', {})
    commands = details.get('commands', []) if isinstance(details, dict) else []
    if any(isinstance(cmd, dict) and cmd.get('executable') is True for cmd in commands):
        raise ScopedClimateError(503, 'unsafe_rule3_output',
                                 'Rule 3 produced executable control content; review blocked')
    clean_details = {key: value for key, value in details.items()
                     if key not in {'commands', 'automatic_control_enabled', 'requires_safety_check'}}
    clean_rule3 = {
        'rule': raw['rule'], 'status': raw['status'],
        'reasons': raw.get('reasons', []), 'missing': raw.get('missing', []),
        'references': raw.get('references', []),
        'details': clean_details, 'data_sources': raw.get('data_sources', []),
        'mode': 'read_only_advisory',
    }
    status = ('completed_with_limits' if clean_rule3['status'] in
              {'insufficient_data', 'needs_adjustment'} else 'completed')
    return {
        'status': status,
        'interface': 'development_scoped_rule3_review_v2',
        'scope': scope.as_dict(),
        'growth_stage': stage,
        'local_datetime': local_datetime.isoformat(),
        'scope_snapshot_sequence': climate['last_sequence'],
        'readings_used': climate['readings_used'],
        'climate': climate,
        'rule3': clean_rule3,
        'decision_summary': {
            'engine': 'm06_scoped_read_only_environment_trace',
            'summary_status': status,
            'component_trace': [
                {'component': 'climate_model', 'status': 'completed'},
                {'component': 'rule3', 'status': clean_rule3['status']},
                {'component': 'rule4', 'status': 'not_requested'},
                {'component': 'rule5', 'status': 'not_requested'},
            ],
            'missing': clean_rule3['missing'],
            'conflicts': [],
            'conflict_detection_status': 'not_implemented',
            'physical_command_authorized': False,
            'automatic_actuation': False,
            'decision_persisted': False,
        },
        'source_notes': [
            'Same six-row scoped snapshot supplied climate prediction and Rule3 observed readings',
            'Outside T/RH are model-input measurements, not Open-Meteo telemetry',
            'Iglob is not converted into PPFD or DLI',
            'Caller-supplied local clock is not independently geolocated or time-zone verified',
        ],
        'rule3_evaluated': True,
        'rule4_evaluated': False,
        'legacy_v1_cycle_used': False,
        'simulation_command_sent': False,
        'physical_command_sent': False,
        'persistent_storage': False,
    }
