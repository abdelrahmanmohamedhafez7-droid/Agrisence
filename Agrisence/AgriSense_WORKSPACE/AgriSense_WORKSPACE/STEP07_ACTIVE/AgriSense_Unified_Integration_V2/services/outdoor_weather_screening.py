"""Conservative outdoor weather risk flags; NEVER a crop ranking/planting permit.

Opt-in qualitative screening from literature-cited *stress* temperatures, kept
separate from team Rule2's soil-ranked score. No claim of local verification.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

SCREENING_PATH = Path(__file__).resolve().parents[1] / 'config' / 'outdoor_weather_screening.json'


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    out = float(value)
    return out if math.isfinite(out) else None


def screen_outdoor_weather(weather: dict | None, crops: list[str]) -> dict:
    """Safely summarize known stress risks without pretending full weather scoring.

    Freshness/usability contract (M1-D): a payload that carries any eligibility
    marker (`fresh`, `status`, `usable_for_scoring`, `fetched_at` or `provenance`)
    is a resolved weather object, not a raw number. Such a payload must be fresh
    and marked usable before it is screened; anything else returns an honest
    insufficient_data. A plain `{"air_temperature_c": ...}` payload without any
    marker is screened as a qualitative qualitative-stress flag only.
    """
    if weather is None:
        return {'status': 'insufficient_data', 'received': False,
                'reason': 'Outdoor weather data was not supplied',
                'planting_clearance_authorized': False}
    if not isinstance(weather, dict):
        raise ValueError('weather must be an object')
    marker_fields = ('fresh', 'status', 'usable_for_scoring', 'fetched_at', 'provenance')
    has_marker = any(f in weather for f in marker_fields)
    if has_marker:
        fresh = weather.get('fresh')
        if fresh is None and weather.get('status') is not None:
            # resolved status field present; derive freshness honestly
            fresh = weather.get('status') == 'fresh'
        usable = weather.get('usable_for_scoring')
        if usable is None:
            usable = fresh is True
        if fresh is not True or usable is not True:
            return {'status': 'insufficient_data', 'received': True,
                    'reason': (f"Refusing to screen: weather status={weather.get('status') or 'unknown'}; "
                               "not fresh/usable for scoring"),
                    'weather_status': weather.get('status'),
                    'weather_usable_for_scoring': usable,
                    'planting_clearance_authorized': False}
    # Explicit units. Legacy team's weather context is not modified.
    temp = weather.get('air_temperature_c', weather.get('air_temperature'))
    if temp is None:
        return {'status': 'insufficient_data', 'received': True,
                'missing': ['air_temperature_c'],
                'reason': 'No outdoor air-temperature reading: cannot screen heat/cold',
                'planting_clearance_authorized': False}
    celsius = _number(temp)
    if celsius is None or not -50 <= celsius <= 65:
        raise ValueError('Outdoor air_temperature_c must be a finite Celsius value in [-50,65]')
    profile = json.loads(SCREENING_PATH.read_text(encoding='utf-8'))
    profiles = profile['crops']
    by_crop = {}
    for crop in crops:
        p = profiles.get(crop)
        if p is None:
            by_crop[crop] = {'status': 'not_configured', 'risks': [],
                             'note': 'New crop needs reviewed outdoor weather screening configuration'}
            continue
        risks = []
        if celsius >= p['high_air_temp_warning_c']:
            risks.append('potential_heat_stress')
        if celsius <= p['low_air_temp_warning_c']:
            risks.append('potential_cold_stress')
        by_crop[crop] = {'status': 'risk_flags_present' if risks else 'no_single_reading_stress_flag',
                         'risks': risks, 'references': p['source_urls'],
                         'caveat': p['caveat']}
    return {'status': 'qualitative_literature_screening_only',
            'received': True, 'air_temperature_c': celsius,
            'crop_screening': by_crop,
            'weather_suitability_score_calculated': False,
            'seasonal_forecast_evaluated': False,
            'planting_clearance_authorized': False,
            'reason': 'Single temperature screens obvious risks only; rain, humidity, frost risk and multi-day forecasts need crop-specific verified criteria and data',
            'approval_status': profile['approval_status']}


def provisional_combined_ranking(soil_ranked: list[dict], weather_screen: dict) -> dict:
    """Join soil and weather evidence without inventing a numerical weather score.

    For comparable crop candidates: obvious *screened* weather stress flags take
    provisional review priority, then keep the team's original soil rank.
    A forecast/seasonal integrated score is NOT computed or certified.
    """
    if weather_screen.get('status') != 'qualitative_literature_screening_only':
        return {'status':'not_ranked_weather_insufficient', 'candidate_crops':[],
                'no_final_crop_recommendation':True,
                'reason':'Both soil and weather evidence are required for combined advisory sorting'}
    look=weather_screen.get('crop_screening',{})
    items=[]
    for original_rank,entry in enumerate(soil_ranked):
        crop=entry['crop_id']
        w=look.get(crop,{'status':'not_configured','risks':[]})
        items.append({'crop':crop,'soil_score':entry.get('score'),
                      'soil_coverage_pct':entry.get('coverage_pct'),
                      'soil_status':entry.get('status'),
                      'weather_risk_status':w.get('status'),
                      'weather_risks':w.get('risks',[]),
                      'weather_reference_urls':w.get('references',[]),
                      '_soil_rank':original_rank})
    # Avoid pretending soil status is complete or weather has an independent
    # numerical accuracy. Rank using known qualitative evidence only.
    items.sort(key=lambda x:(x['weather_risk_status']=='not_configured',
                             bool(x['weather_risks']), x['_soil_rank']))
    for item in items:item.pop('_soil_rank')
    return {'status':'provisional_combined_advisory_only',
            'candidate_crops':items,
            'sort_policy':'screened_heat_cold_risks_first_then_existing_soil_rank; screening_not_scientifically_calibrated',
            'weather_suitability_scored':False,
            'full_multiday_weather_evaluation':False,
            'no_final_crop_recommendation':True,
            'note':'Provisional candidates combine available soil evidence and outdoor heat/cold stress flags; full weather suitability is unverified and must not authorize planting.'}
