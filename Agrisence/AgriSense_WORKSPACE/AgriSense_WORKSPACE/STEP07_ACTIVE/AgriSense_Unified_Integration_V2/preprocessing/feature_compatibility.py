"""Fail-closed assessment of B3.1 evidence for existing consumers.

This is NOT an authentication or physical-ingress boundary. Public B3.1
objects can be constructed by callers. This module never grants model or
actuator authority, including when dimensions match. Legacy scalar APIs remain
unchanged for software regression and are not proof of physical eligibility.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

# Known canonical quantities only. None means the training definition is not
# documented, not that arbitrary units/methods are acceptable.
_CONTRACTS = {
    'Tair': ('air_temperature', '°C'),
    'Rhair': ('relative_humidity', '%RH'),
    'CO2air': ('co2_concentration', 'ppm'),
    'VentLee': (None, None), 'Ventwind': (None, None),
    'Tout': ('air_temperature', '°C'), 'Rhout': ('relative_humidity', '%RH'),
    'Windsp': (None, None), 'Rain': (None, None),
    'Iglob': ('irradiance', 'W/m²'),
    'rule3.ppfd': ('ppfd', 'µmol/m²/s'),
    'rule3.dli': ('dli', 'mol/m²'),
    'rule4.soil_moisture': ('soil_vwc', '%VWC'),
    'rule4.water_level': ('continuous_water_level', '%'),
    'rule4.actual_flow_ml': ('water_volume', 'mL'),
    'rule1.nitrogen': ('plant_available_nitrogen', 'mg/kg'),
    'rule1.phosphorus': ('plant_available_phosphorus', 'mg/kg'),
    'rule1.potassium': ('plant_available_potassium', 'mg/kg'),
}


@dataclass(frozen=True)
class CompatibilityDecision:
    consumer_feature: str
    outcome: str
    reasons: tuple[str, ...]
    evidence: Any
    # Dimensional match is not a scientific, commissioning or authority claim.
    dimensional_match: bool | None
    scientific_compatibility: str = 'not_established'
    physical_model_eligible: bool = False
    actuator_authorized: bool = False


def _evidence_classes():
    # Lazy imports avoid loading F02 registry dependencies for legacy scalars.
    from iot.sensor_math_reference import MeasurementResult, Quantity, SourceEvidence
    from iot.f02_measurement_context import SimulationEvidence
    return MeasurementResult, Quantity, SourceEvidence, SimulationEvidence


def is_b31_evidence(value: Any) -> bool:
    # No input-supplied boolean can change this test or grant eligibility.
    return isinstance(value, _evidence_classes())


def assess_candidate(feature: str, evidence: Any, *, farm: str | None = None,
                     plot: str | None = None, now: datetime | None = None) -> CompatibilityDecision:
    """Inspect a B3.1 evidence object without treating its claims as authority.

    Scope and time parameters are comparison context, not credentials. A
    matching profile, claimed quality, or matching dimensions cannot authorize
    ingestion or inference. Freshness policy is intentionally not invented.
    Original evidence is retained by identity for audit by the caller.
    """
    if feature not in _CONTRACTS:
        return CompatibilityDecision(feature, 'unavailable', ('unknown_consumer_feature',), evidence, None)
    if evidence is None:
        return CompatibilityDecision(feature, 'unavailable', ('missing_input',), evidence, None)
    MeasurementResult, Quantity, SourceEvidence, SimulationEvidence = _evidence_classes()
    if not isinstance(evidence, (MeasurementResult, Quantity, SourceEvidence, SimulationEvidence)):
        return CompatibilityDecision(feature, 'unavailable', ('untrusted_or_legacy_input',), evidence, None)
    expected_kind, expected_unit = _CONTRACTS[feature]
    reasons = ['b31_simulation_or_untrusted_evidence', 'commissioning_not_established']
    sources = ()
    subject = evidence
    if isinstance(evidence, SimulationEvidence):
        subject = evidence.calculation
        if not isinstance(subject, MeasurementResult):
            reasons.append('no_typed_measurement_result')
    if isinstance(subject, MeasurementResult):
        sources = subject.inputs
        kind, unit, stage = subject.kind, subject.unit, subject.stage
        if subject.status != 'supported':
            reasons.append('measurement_' + subject.status)
    elif isinstance(subject, Quantity):
        kind, unit, stage = subject.kind, subject.unit, subject.stage
        if subject.source_quality not in ('ok',):
            reasons.append('invalid_quality')
        if subject.profile_id is None:
            reasons.append('missing_profile_identity')
    elif isinstance(subject, SourceEvidence):
        sources = (subject,)
        kind, unit, stage = subject.kind, subject.unit, subject.stage
    else:
        kind = unit = stage = None
    if expected_kind is None:
        dimensional = None
        reasons.append('unknown_training_semantics')
    else:
        dimensional = kind == expected_kind and unit == expected_unit
        if kind != expected_kind:
            reasons.append('incompatible_quantity')
        if unit != expected_unit:
            reasons.append('incompatible_unit')
    if stage == 'estimated':
        reasons.append('experimental_estimate')
    if feature == 'rule3.dli':
        reasons.append('daily_coverage_not_established')
    if feature in ('rule4.soil_moisture', 'rule1.nitrogen', 'rule1.phosphorus', 'rule1.potassium'):
        reasons.append('method_applicability_not_established')
    if sources:
        if any(x.quality not in ('ok', 'good') for x in sources):
            reasons.append('invalid_quality')
        if any(x.profile is None for x in sources):
            reasons.append('missing_profile_identity')
        # The approved reference profile for BME280 T/RH starts from
        # driver-compensated input. This check does not establish calibration.
        if any(x.sensor == 'BME280' and x.kind in ('air_temperature', 'relative_humidity')
               and x.method != 'driver_compensated' for x in sources):
            reasons.append('incompatible_measurement_method')
        if (farm is None) != (plot is None):
            reasons.append('incomplete_scope')
        elif farm is not None:
            try:
                from iot.f02_registry import _scope_key
                scope = _scope_key(farm, plot)
            except (ValueError, TypeError, RuntimeError):
                reasons.append('invalid_scope')
            else:
                if any(x.location != scope for x in sources):
                    reasons.append('scope_mismatch')
        else:
            reasons.append('scope_not_checked')
        if now is None:
            reasons.append('freshness_not_established')
        elif not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            reasons.append('invalid_comparison_time')
        else:
            if any(x.observed_at.astimezone(timezone.utc) > now.astimezone(timezone.utc) for x in sources):
                reasons.append('future_observation')
            # A non-future timestamp alone does not establish freshness.
            reasons.append('freshness_not_established')
    elif isinstance(subject, Quantity):
        reasons.append('source_identity_not_structured')
        reasons.append('freshness_not_established')
    return CompatibilityDecision(feature, 'unavailable', tuple(dict.fromkeys(reasons)), evidence, dimensional)


def reject_b31_evidence(feature: str, value: Any) -> None:
    """Guard existing scalar consumers against accidentally promoting evidence."""
    if is_b31_evidence(value):
        decision = assess_candidate(feature, value)
        raise ValueError(f"{feature}: B3.1 evidence is not eligible for this scalar consumer ({', '.join(decision.reasons)}).")


def legacy_climate_disposition() -> dict:
    """Describe the existing scalar path honestly, without claiming provenance."""
    return {
        'input_classification': 'legacy_scalar_unverified',
        'scientific_compatibility': 'not_established',
        'physical_model_eligible': False,
        'actuator_authorized': False,
        'reason': 'Scalar inputs may be regression fixtures or unverified client data; they do not establish commissioned physical measurements.',
    }


@dataclass(frozen=True)
class ClimateWindowDecision:
    outcome: str
    reasons: tuple[str, ...]
    feature_decisions: tuple[tuple[CompatibilityDecision, ...], ...]
    evidence: Any
    physical_model_eligible: bool = False


def assess_climate_window(readings: Any, *, farm: str, plot: str,
                          now: datetime | None = None) -> ClimateWindowDecision:
    """Assess a six-row typed-evidence window; never produce model inputs.

    Uses the existing model cadence and provider skew tolerances, not a new
    physical freshness policy. Reading and evidence objects remain untouched.
    """
    from config.settings import (SELECTED_FEATURES, REQUIRED_READINGS,
                                 READING_INTERVAL_MINUTES,
                                 READING_INTERVAL_TOLERANCE_SECONDS,
                                 MAX_EXTERNAL_SOURCE_SKEW_SECONDS)
    from preprocessing.data_validator import DataValidator
    if not isinstance(readings, list) or len(readings) != REQUIRED_READINGS:
        return ClimateWindowDecision('unavailable', ('invalid_history_length',), (), readings)
    rows, reasons, times = [], [], []
    for index, row in enumerate(readings):
        if not isinstance(row, dict):
            reasons.append('invalid_reading')
            rows.append(())
            times.append(None)
            continue
        try:
            ts = DataValidator._timestamp(row.get('timestamp'), index)
        except (TypeError, ValueError):
            ts = None
            reasons.append('invalid_timestamp')
        times.append(ts)
        decisions = tuple(assess_candidate(name, row.get(name), farm=farm, plot=plot, now=now)
                          for name in SELECTED_FEATURES)
        rows.append(decisions)
        if any('missing_input' in d.reasons for d in decisions):
            reasons.append('missing_feature')
        if ts is not None:
            for decision in decisions:
                obj = decision.evidence
                if isinstance(obj, _evidence_classes()[0]):
                    if any(abs((src.observed_at.astimezone(timezone.utc) - ts).total_seconds()) > MAX_EXTERNAL_SOURCE_SKEW_SECONDS for src in obj.inputs):
                        reasons.append('evidence_time_not_aligned')
            # One device cannot measure the same sample at two distinct
            # locations simultaneously. Node identity is not proof of place.
            indoor, outdoor = row.get('Tair'), row.get('Tout')
            MeasurementResult = _evidence_classes()[0]
            if isinstance(indoor, MeasurementResult) and isinstance(outdoor, MeasurementResult):
                ids_in = {(x.deployment, x.node, x.sensor) for x in indoor.inputs if x.sensor == 'BME280'}
                ids_out = {(x.deployment, x.node, x.sensor) for x in outdoor.inputs if x.sensor == 'BME280'}
                if ids_in & ids_out:
                    reasons.append('same_bme_indoor_outdoor')
    for previous, current in zip(times, times[1:]):
        if previous is None or current is None:
            continue
        delta = (current - previous).total_seconds()
        if delta <= 0:
            reasons.append('non_increasing_timestamp')
        elif abs(delta - READING_INTERVAL_MINUTES * 60) > READING_INTERVAL_TOLERANCE_SECONDS:
            reasons.append('invalid_interval')
    reasons.append('physical_model_eligibility_not_established')
    return ClimateWindowDecision('unavailable', tuple(dict.fromkeys(reasons)), tuple(rows), readings)
