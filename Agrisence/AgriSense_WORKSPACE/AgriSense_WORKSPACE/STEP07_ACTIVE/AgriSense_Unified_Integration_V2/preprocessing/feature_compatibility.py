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

# This tracked matrix describes bounded diagnostic contracts, not authority.
# It is intentionally marked partial; absent fields fail closed.
from functools import lru_cache
from pathlib import Path
import json
import re


@lru_cache(maxsize=1)
def _feature_matrix() -> dict:
    path = Path(__file__).resolve().parents[1] / 'config' / 'f02_b3_2_feature_contracts.json'
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ValueError('feature compatibility matrix unavailable or invalid') from exc
    if data.get('schema') != 'f02-b3-2-feature-contracts/1' or not isinstance(data.get('contracts'), dict) or not isinstance(data.get('path_aliases'), list):
        raise ValueError('unsupported feature compatibility matrix')
    for alias in data['path_aliases']:
        if alias.get('feature') not in data['contracts']:
            raise ValueError('matrix alias references unknown contract')
        try:
            re.compile(alias['pattern'])
        except (KeyError, TypeError, re.error) as exc:
            raise ValueError('invalid compatibility path pattern') from exc
    grammar = data.get('dynamic_profile_grammar', [])
    if not isinstance(grammar, list):
        raise ValueError('invalid dynamic profile grammar')
    for entry in grammar:
        if (not isinstance(entry, dict) or entry.get('boundary') not in ('rule2', 'ventilation')
                or entry.get('feature') not in data['contracts']
                or not isinstance(entry.get('segments'), list)
                or not all(isinstance(token, str) and token for token in entry['segments'])):
            raise ValueError('invalid dynamic profile grammar entry')
    return data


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
    # Independent questions, not caller-granted execution authority.
    dimensional_status: str = 'not_established'
    method_status: str = 'not_established'
    provenance_status: str = 'not_established'
    quality_status: str = 'not_established'
    scope_status: str = 'not_established'
    time_status: str = 'not_established'
    source_classification: str = 'unverified'
    execution_status: str = 'not_authorized'


def _evidence_classes():
    # Lazy imports avoid loading F02 registry dependencies for legacy scalars.
    from iot.sensor_math_reference import MeasurementResult, Quantity, SourceEvidence, DailyIntegral
    from iot.f02_measurement_context import SimulationEvidence
    return MeasurementResult, Quantity, SourceEvidence, SimulationEvidence, DailyIntegral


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
    contracts = _feature_matrix()['contracts']
    if feature not in contracts:
        return CompatibilityDecision(feature, 'unavailable', ('unknown_consumer_feature',), evidence, None, dimensional_status='unavailable_consumer')
    if evidence is None:
        return CompatibilityDecision(feature, 'unavailable', ('missing_input',), evidence, None, dimensional_status='missing_input', source_classification='missing')
    MeasurementResult, Quantity, SourceEvidence, SimulationEvidence, DailyIntegral = _evidence_classes()
    if not isinstance(evidence, (MeasurementResult, Quantity, SourceEvidence, SimulationEvidence, DailyIntegral)):
        return CompatibilityDecision(feature, 'unavailable', ('untrusted_or_legacy_input',), evidence, None, dimensional_status='unverified_input', source_classification='legacy_or_foreign')
    expected_kind, expected_unit = contracts[feature]['quantity'], contracts[feature]['unit']
    # Configuration and metadata are not sensor/model features. Still reject
    # typed evidence at the boundary, without claiming training semantics.
    if contracts[feature].get('compatibility_role') == 'non_measurement':
        return CompatibilityDecision(feature, 'unavailable',
            ('typed_evidence_at_non_measurement_field', 'b31_simulation_or_untrusted_evidence'),
            evidence, None, scientific_compatibility='non_measurement',
            dimensional_status='non_measurement', source_classification='unverified')
    reasons = ['b31_simulation_or_untrusted_evidence', 'commissioning_not_established']
    sources = ()
    subject = evidence
    if isinstance(evidence, SimulationEvidence):
        subject = evidence.calculation
    if isinstance(subject, DailyIntegral):
        # These public fields can be forged; classification is diagnostic only.
        if not subject.complete:
            reasons.append('daily_coverage_incomplete')
        reasons.append('daily_coverage_not_authoritative')
        subject = subject.result
    if isinstance(evidence, SimulationEvidence) and not isinstance(subject, MeasurementResult):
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
        reasons.append('unknown_quantity_semantics' if feature.startswith(('rule1.', 'rule2.', 'nutrition.', 'texture.')) else 'unknown_training_semantics')
    else:
        # Diagnostic only: B3.1's exact-unit implementation supports both EC
        # directions. Never convert or extract the rejected value here.
        exact_ec_conversion = (feature in ('rule1.ec', 'rule2.ec') and
                               kind == 'soil_ec' and unit == 'dS/m' and expected_unit == 'µS/cm')
        dimensional = kind == expected_kind and (unit == expected_unit or exact_ec_conversion)
        if kind != expected_kind:
            reasons.append('incompatible_quantity')
        if unit != expected_unit:
            reasons.append('exact_ec_unit_conversion_required' if exact_ec_conversion else 'incompatible_unit')
    # B3.1 transformation and profile identities are caller-constructible
    # diagnostic history, not a verified chain, signature or commissioning.
    if isinstance(subject, MeasurementResult):
        reasons.append('transformation_history_claimed_unverified' if subject.transformations
                       else 'transformation_history_not_established')
        if any(step.profile is None for step in subject.transformations):
            reasons.append('transformation_profile_not_established')
    elif isinstance(subject, Quantity):
        reasons.append('transformation_history_claimed_unverified' if subject.transformations
                       else 'transformation_history_not_established')
    if stage == 'estimated' or (isinstance(subject, MeasurementResult) and any(
            step.identity in ('lux_ppfd_estimate', 'lux_irradiance_estimate', 'mq135_gas_log_fit')
            for step in subject.transformations)):
        reasons.append('experimental_estimate')
    if feature == 'rule3.dli':
        reasons.append('daily_coverage_not_established')
    if feature in ('rule4.soil_moisture', 'rule2.soil_moisture', 'rule1.nitrogen', 'rule1.phosphorus', 'rule1.potassium', 'rule2.nitrogen', 'rule2.phosphorus', 'rule2.potassium'):
        reasons.append('method_applicability_not_established')
    if feature == 'rule2.soil_moisture':
        # Reuse the pinned engine's comparability table against this matrix's
        # VWC criterion. Typed objects carry no bulk-density/conversion record;
        # no numeric evidence is extracted and no calibration is assumed.
        from rules.rule2_comprehensive import _moisture_method_compatibility
        claims = sources or ((subject,) if isinstance(subject, Quantity) else ())
        for claim in claims:
            status, reason = _moisture_method_compatibility(
                claim.method, {'unit': expected_unit}, {'unit': claim.unit})
            if reason:
                reasons.append('moisture_' + reason)
            if status == 'verified_comparable':
                reasons.append('moisture_method_claimed_comparable_unverified')
            elif status == 'provisional_non_comparable':
                reasons.append('moisture_method_provisional')
            elif status == 'not_comparable':
                reasons.append('moisture_method_not_comparable')
    if feature == 'rule2.ec' and sources:
        from rules.rule2_comprehensive import EC_METHOD_COMPATIBILITY
        ec_methods = {EC_METHOD_COMPATIBILITY.get(x.method, 'not_comparable') for x in sources}
        if 'not_comparable' in ec_methods:
            reasons.append('ec_method_not_comparable')
        elif 'provisional_non_comparable' in ec_methods:
            reasons.append('ec_method_provisional')
        else:
            reasons.append('ec_method_claimed_comparable_unverified')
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
        if now is not None:
            if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
                reasons.append('invalid_comparison_time')
            elif subject.observed_at is not None and subject.observed_at.astimezone(timezone.utc) > now.astimezone(timezone.utc):
                reasons.append('future_observation')
        reasons.append('freshness_not_established')
    reasons = tuple(dict.fromkeys(reasons))
    dim_status = (('unknown_quantity_semantics' if feature.startswith(('rule1.', 'rule2.', 'nutrition.', 'texture.')) else 'unknown_training_semantics') if expected_kind is None else
                  'dimensionally_compatible_exact_conversion_required' if 'exact_ec_unit_conversion_required' in reasons else
                  'dimensionally_compatible' if dimensional else 'incompatible_quantity_or_unit')
    method_status = ('incompatible' if 'incompatible_measurement_method' in reasons or 'ec_method_not_comparable' in reasons or 'moisture_method_not_comparable' in reasons else
                     'provisional_non_comparable' if 'ec_method_provisional' in reasons or 'moisture_method_provisional' in reasons else
                     'reported_comparable_unverified' if 'ec_method_claimed_comparable_unverified' in reasons or 'moisture_method_claimed_comparable_unverified' in reasons else
                     'experimental' if 'experimental_estimate' in reasons else
                     'reported_driver_compensated_unverified' if sources and feature in ('Tair', 'Rhair', 'Tout', 'Rhout') and all(x.sensor == 'BME280' and x.method == 'driver_compensated' for x in sources) else
                     'unknown')
    quality_status = ('invalid' if 'invalid_quality' in reasons else
                      'reported_admissible_unverified' if sources or isinstance(subject, Quantity) else 'unknown')
    scope_status = ('mismatch' if 'scope_mismatch' in reasons else
                    'invalid' if 'invalid_scope' in reasons or 'incomplete_scope' in reasons else
                    'reported_match_unverified' if sources and farm is not None else 'unknown')
    time_status = ('invalid' if 'future_observation' in reasons or 'invalid_comparison_time' in reasons
                   else 'freshness_not_established')
    provenance_status = ('missing_profile' if 'missing_profile_identity' in reasons else
                         'identity_claimed_unverified' if sources else 'unstructured')
    # Even a forged wrapper claiming physical status can never establish it.
    classification = ('experimental_estimate' if 'experimental_estimate' in reasons else
                      'claimed_simulation_unverified' if isinstance(evidence, SimulationEvidence) and evidence.deployment_mode == 'simulation' else 'unverified')
    scientific = ('incompatible' if dimensional is False or method_status == 'incompatible' else
                  ('unknown_quantity_semantics' if feature.startswith(('rule1.', 'rule2.', 'nutrition.', 'texture.')) else 'unknown_training_semantics') if expected_kind is None else 'not_established')
    return CompatibilityDecision(feature, 'unavailable', reasons, evidence, dimensional,
                                 scientific_compatibility=scientific,
                                 dimensional_status=dim_status, method_status=method_status,
                                 provenance_status=provenance_status, quality_status=quality_status,
                                 scope_status=scope_status, time_status=time_status,
                                 source_classification=classification)


def _sources(evidence: Any) -> tuple:
    """Read immutable source claims consistently; never validate authority."""
    MeasurementResult, _, SourceEvidence, SimulationEvidence, DailyIntegral = _evidence_classes()
    if isinstance(evidence, SimulationEvidence):
        evidence = evidence.calculation
    if isinstance(evidence, DailyIntegral):
        evidence = evidence.result
    if isinstance(evidence, MeasurementResult):
        return evidence.inputs
    if isinstance(evidence, SourceEvidence):
        return (evidence,)
    return ()


def reject_b31_evidence(feature: str, value: Any) -> None:
    """Guard existing scalar consumers against accidentally promoting evidence."""
    if is_b31_evidence(value):
        decision = assess_candidate(feature, value)
        raise EvidenceNotEligible('climate_scalar', feature, decision)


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
    rows, reasons, times, profiles, source_identities = [], [], [], {}, {}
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
                _, Quantity, _, SimulationEvidence, _ = _evidence_classes()
                value = decision.evidence
                if isinstance(value, SimulationEvidence):
                    value = value.calculation
                if isinstance(value, Quantity) and value.observed_at is not None:
                    if abs((value.observed_at.astimezone(timezone.utc) - ts).total_seconds()) > MAX_EXTERNAL_SOURCE_SKEW_SECONDS:
                        reasons.append('evidence_time_not_aligned')
                sources = _sources(decision.evidence)
                if sources:
                    identity = frozenset((src.deployment, src.node, src.channel, src.location, src.sensor, src.method)
                                         for src in sources)
                    previous_identity = source_identities.get(decision.consumer_feature)
                    if previous_identity is not None and previous_identity != identity:
                        reasons.append('source_discontinuity')
                    source_identities[decision.consumer_feature] = identity
                for src in sources:
                    if abs((src.observed_at.astimezone(timezone.utc) - ts).total_seconds()) > MAX_EXTERNAL_SOURCE_SKEW_SECONDS:
                        reasons.append('evidence_time_not_aligned')
                    key = (decision.consumer_feature, src.deployment, src.node, src.channel)
                    if key in profiles and profiles[key] != src.profile:
                        reasons.append('profile_discontinuity')
                    profiles[key] = src.profile
            # Wrapper identity does not change the underlying physical device.
            ids_in = {(x.deployment, x.node, x.sensor) for name in ('Tair', 'Rhair') for x in _sources(row.get(name)) if x.sensor == 'BME280'}
            ids_out = {(x.deployment, x.node, x.sensor) for name in ('Tout', 'Rhout') for x in _sources(row.get(name)) if x.sensor == 'BME280'}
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


class EvidenceNotEligible(ValueError):
    """A typed measurement reached a scalar-only consumer boundary.

    The decision retains the exact original object for the in-process caller;
    it is neither an authentication result nor a public serialization format.
    """
    def __init__(self, consumer: str, path: str, decision: CompatibilityDecision):
        self.consumer, self.path, self.decision = consumer, path, decision
        if consumer == 'climate_scalar':
            # Preserve the established scalar-boundary error text as well as
            # retaining the decision and original evidence for in-process use.
            message = f'{path}: B3.1 evidence is not eligible for this scalar consumer ({", ".join(decision.reasons)}).'
        else:
            message = f'{consumer}: B3.1 evidence at {path} is unavailable for scalar execution ({", ".join(decision.reasons)})'
        super().__init__(message)


@lru_cache(maxsize=8192)
def _compiled_path_pattern(pattern: str):
    # Matrix families can exceed re's small global cache. Cache by pattern,
    # not by matrix identity, so changed aliases are still evaluated.
    return re.compile(pattern)


def _vent_profile_context_status(profile: Any, context: dict | None, segments: tuple) -> str:
    """Assess only controller-consumed local context, never Rule2 approval.

    A mapped status is a diagnostic of the selected local crop/daypart and
    effective settings only; it says nothing about the separate Rule3 file,
    scientific approval or actuator authority. Never coerce typed evidence.
    """
    if context is None:
        return 'context_unassessed'
    from services.vent_controller import _validate_crop_stage, _profile_targets_for_daypart, _rule3_settings
    try:
        eligibility, error = _validate_crop_stage(profile, context.get('crop'), context.get('stage'), context.get('environment', 'greenhouse'))
        if eligibility is None or error:
            return 'invalid_profile'
        settings, error = _rule3_settings(profile)
        if settings is None or error:
            return 'invalid_profile'
        local_dt = context.get('local_dt')
        if isinstance(local_dt, str):
            local_dt = datetime.fromisoformat(local_dt.replace('Z', '+00:00'))
        if not isinstance(local_dt, datetime) or local_dt.tzinfo is None or local_dt.utcoffset() is None:
            return 'context_unassessed'
        period = 'day' if 6 <= local_dt.hour < 18 else 'night'
        # The guard visits the complete supplied mapping. A supported legacy
        # branch, another crop/stage, or the other daypart can exist but not be
        # selected by this invocation. Do not confuse that with ambiguity.
        if len(segments) >= 2 and segments[0] == 'crops':
            if segments[1] != eligibility['crop_key']:
                return 'not_selected'
            tail = segments[2:]
            crop_def = eligibility['crop_def']
            current_env = (crop_def.get('environments', {}) or {}).get('greenhouse')
            if tail[:1] == ('greenhouse',):
                if current_env is not None:
                    return 'not_selected'
                remaining = tail[1:]
            elif tail[:2] == ('environments', 'greenhouse'):
                if current_env is None:
                    return 'not_selected'
                remaining = tail[2:]
            else:
                remaining = ()
            env = eligibility['env_def']
            current_air = (env.get('environmental_requirements', {}) or {}).get('air')
            if remaining[:2] == ('environmental_requirements', 'air'):
                if current_air is None:
                    return 'not_selected'
                after_air = remaining[2:]
            elif remaining[:1] == ('air',):
                if current_air is not None:
                    return 'not_selected'
                after_air = remaining[1:]
            else:
                after_air = ()
            if after_air and after_air[0] != context.get('stage'):
                return 'not_selected'
            if len(after_air) > 1 and after_air[1] in ('day', 'night') and after_air[1] != period:
                return 'not_selected'
        stage_air = eligibility['stage_air']
        target = stage_air.get(period)
        if _typed_paths(target, 'selected_target'):
            return 'unassessed_typed_evidence'
        if _profile_targets_for_daypart(stage_air, local_dt) is None:
            return 'invalid_profile'
        return 'mapped'
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return 'invalid_profile'


def _resolve_dynamic_profile(profile: Any, segments: tuple, *, boundary: str = 'rule2',
                             profile_context: dict | None = None) -> dict:
    """Resolve a finite matrix grammar using actual, unambiguous key segments.

    This is classification only. Validation is structural, not profile
    approval or authority. A typed field can make the profile invalid; its
    original object is still rejected by the guard without substitution.
    """
    grammar = _feature_matrix().get('dynamic_profile_grammar', [])
    matches = []
    for entry in grammar:
        if entry['boundary'] != boundary:
            continue
        pattern = entry['segments']
        if len(pattern) != len(segments):
            continue
        if all((isinstance(value, int) and not isinstance(value, bool) and value >= 0)
               if token == '$index' else
               True if token == '$vent_stage' else
               (isinstance(value, str) and bool(value))
               if token in ('$crop', '$environment', '$stage', '$period', '$reference') else
               token == value for token, value in zip(pattern, segments)):
            matches.append(entry)
    if not matches:
        return {'status': 'unmapped', 'feature': None}
    features = {entry['feature'] for entry in matches}
    if len(features) != 1:
        return {'status': 'ambiguous', 'feature': None}
    feature = next(iter(features))
    if feature not in _feature_matrix()['contracts']:
        return {'status': 'invalid_context', 'feature': None}
    if not isinstance(profile, dict):
        return {'status': 'invalid_context', 'feature': None}
    if boundary == 'ventilation':
        validity = _vent_profile_context_status(profile, profile_context, segments)
    else:
        try:
            from rules.profile_validator import validate_profiles
            validation = validate_profiles(profile)
            validity = 'mapped' if isinstance(validation, dict) and validation.get('valid') is True else 'invalid_profile'
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            validity = 'invalid_profile'
    pattern = matches[0]['segments']
    node = profile
    crop = None
    for i, (token, key) in enumerate(zip(pattern, segments)):
        if token == '$environment':
            if not isinstance(crop, dict) or key not in ('open_field', 'greenhouse'):
                return {'status': 'invalid_context', 'feature': None}
            supported = crop.get('supported_environments')
            if not isinstance(supported, list) or key not in supported:
                return {'status': 'invalid_context', 'feature': None}
        if isinstance(node, dict):
            try:
                present = key in node
            except TypeError:  # fabricated unhashable segment cannot be a mapping key
                return {'status': 'invalid_context', 'feature': None}
            if not present:
                # Dynamic identities must really exist; an optional concrete
                # leaf may be absent without inventing a value.
                if (token.startswith('$') or
                        boundary == 'rule2' and i == len(segments)-1 and
                        _feature_matrix()['contracts'][feature].get('rule2_container_diagnostic') is True):
                    return {'status': 'missing_context', 'feature': None}
                if i == len(segments)-1:
                    return {'status': 'optional_absent' if validity == 'mapped' else validity, 'feature': feature}
                return {'status': 'missing_context', 'feature': None}
            node = node[key]
        elif isinstance(node, (list, tuple)) and isinstance(key, int) and not isinstance(key, bool):
            if key >= len(node):
                return {'status': 'missing_context', 'feature': None}
            node = node[key]
        else:
            return {'status': 'invalid_context', 'feature': None}
        # A supported Rule2 container may itself be typed evidence instead of
        # its required dictionary. Diagnose only the actual terminal value
        # reached by membership through real ancestors, never a caller-supplied
        # status or a fabricated path. This is still an invalid profile; it is
        # not scalar extraction, a validation success, or authority.
        if (boundary == 'rule2' and i == len(segments)-1
                and _feature_matrix()['contracts'][feature].get('rule2_container_diagnostic') is True):
            if is_b31_evidence(node):
                return {'status': 'invalid_profile', 'feature': feature}
            if not isinstance(node, dict):
                return {'status': 'invalid_context', 'feature': None}
        if token == '$crop':
            crop = node
            if not isinstance(crop, dict) and not (boundary == 'ventilation' and i == len(segments)-1):
                return {'status': 'invalid_context', 'feature': None}
        if (token in ('$environment', '$stage', '$vent_stage', '$period', '$reference')
                and not isinstance(node, dict)
                and not (boundary == 'ventilation' and i == len(segments)-1)):
            return {'status': 'invalid_context', 'feature': None}
    return {'status': validity, 'feature': feature}


def _consumer_feature(consumer: str, path: str, *, profile: Any = None,
                      segments: tuple | None = None, rule3_signature=None, rule4_signature=None) -> str:
    """Resolve documented paths; structured dynamic identity is never authority.

    Rule3 positional roots are normalized using the verified active callable's
    actual signature. The original diagnostic path is never changed.
    """
    lookup_path = path
    match = re.match(r'^args\[(\d+)\](?=$|[.\[])', path) if consumer in ('rule3', 'rule4') else None
    # One pre-existing diagnostic-only request alias is retained for backwards
    # compatibility; it is not a supported Rule3 crop representation.
    if match and not (consumer == 'rule3' and path.startswith('args[0].readings.')):
        signature_for_consumer = rule3_signature if consumer == 'rule3' else rule4_signature
        if signature_for_consumer is None:
            from inspect import signature
            from services.core_component_registry import selected, _load_callable
            key, entry = selected(consumer)
            signature_for_consumer = signature(_load_callable(consumer, key, entry))
        from inspect import Parameter
        parameters = tuple(signature_for_consumer.parameters.values())
        index = int(match.group(1))
        positional = [p for p in parameters if p.kind in (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD)]
        if any(p.kind == Parameter.VAR_POSITIONAL for p in parameters) or index >= len(positional):
            return f'{consumer}.unmapped_input'
        lookup_path = positional[index].name + path[match.end():]
    matches = {item['feature'] for item in _feature_matrix()['path_aliases']
               if item['consumer'] == consumer and _compiled_path_pattern(item['pattern']).search(lookup_path)}
    if consumer == 'rule2' and profile is not None and segments is not None:
        possible_paths = []
        for root in ('args[0]', 'profile_data'):
            canonical = root
            for key in segments:
                canonical = (canonical + '[' + str(key) + ']' if isinstance(key, int) and not isinstance(key, bool)
                             else _path_child(canonical, key))
            possible_paths.append(canonical)
        if path not in possible_paths:
            raise ValueError('ambiguous structured profile path')
        dynamic = _resolve_dynamic_profile(profile, segments)
        if dynamic['status'] == 'ambiguous':
            raise ValueError(f'ambiguous compatibility mapping for {consumer}: {path}')
        # Never apply a textual static alias to a fabricated or malformed
        # structured profile path. Its apparent dots may be part of a key.
        if dynamic['status'] in ('unmapped', 'missing_context', 'invalid_context'):
            return 'rule2.unmapped_input'
        if dynamic['feature']:
            matches.add(dynamic['feature'])
    if consumer == 'ventilation' and profile is not None and segments is not None:
        canonical = 'profile_data'
        for key in segments:
            canonical = (canonical + '[' + str(key) + ']' if isinstance(key, int) and not isinstance(key, bool)
                         else _path_child(canonical, key))
        if path != canonical:
            raise ValueError('ambiguous structured ventilation profile path')
        dynamic = _resolve_dynamic_profile(profile, segments, boundary='ventilation')
        if dynamic['status'] == 'ambiguous':
            raise ValueError(f'ambiguous compatibility mapping for {consumer}: {path}')
        if dynamic['status'] in ('unmapped', 'missing_context', 'invalid_context'):
            return 'ventilation.unmapped_input'
        if dynamic['feature']:
            matches.add(dynamic['feature'])
    if consumer == 'rule4_simulation' and profile is not None and segments is not None:
        # Direct simulation selects actual dictionary entries without a key
        # type restriction. Keep the real structured key (including numeric,
        # tuple, None and delimiter-bearing strings); display text is not key
        # identity. JSON configuration loader IDs are a separate contract.
        canonical = 'simulation_profiles'
        for key in segments:
            canonical = _path_child(canonical, key)
        if path != canonical:
            raise ValueError('ambiguous structured simulation profile path')
        valid_root = False
        if isinstance(profile, dict) and segments:
            try:
                valid_root = segments[0] in profile
            except TypeError:  # fabricated unhashable key, not a dict entry
                valid_root = False
        feature = None
        if valid_root and len(segments) == 1:
            feature = 's3.sim_profile_entry'
        elif (valid_root and len(segments) == 2 and isinstance(profile[segments[0]], dict)
              and isinstance(segments[1], str) and segments[1] in profile[segments[0]]
              and segments[1] in _feature_matrix().get('s3_simulation_profile_fields', ())):
            feature = 's3.sim_profile_' + segments[1]
        if feature is None:
            return 'rule4_simulation.unmapped_input'
        matches.add(feature)
    if len(matches) > 1 and consumer in ('rule1', 'rule2', 'rule3', 'rule4', 'rule4_simulation', 'irrigation', 'water_source', 'pump_create', 'pump_transition', 'pump_policy', 'vent_lifecycle', 'ventilation', 'greenhouse_request', 'nutrition', 'texture', 'preplanting'):
        raise ValueError(f'ambiguous compatibility mapping for {consumer}: {path}')
    if matches:
        if consumer not in ('rule1', 'rule2', 'rule3', 'rule4', 'rule4_simulation', 'irrigation', 'water_source', 'pump_create', 'pump_transition', 'pump_policy', 'vent_lifecycle', 'ventilation', 'greenhouse_request', 'nutrition', 'texture', 'preplanting'):
            return next(item['feature'] for item in _feature_matrix()['path_aliases']
                        if item['consumer'] == consumer and _compiled_path_pattern(item['pattern']).search(lookup_path))
        return next(iter(matches))
    return f'{consumer}.unmapped_input'


def _path_child(path: str, key: Any) -> str:
    """Keep plain-string paths and preserve identity for supported key cases.

    JSON-serializable scalar keys have distinct JSON encodings from strings.
    Non-JSON keys whose ``default=repr`` encoding becomes a JSON string (for
    example ``bytes``) need a type tag. Tuples are serialized by ``json`` as
    arrays, so a tuple containing a non-JSON value can collide with a tuple
    containing the value's repr as a string (for example ``(b'x',)`` versus
    ``("b'x'",)``). Direct simulation accepts tuple mapping keys; type-tag
    tuples containing non-JSON components while preserving ordinary tuple
    diagnostics. This is not a serializer for arbitrary custom key objects.
    """
    if isinstance(key, str) and key and not any(c in key for c in '.[]"\\'):
        return path + '.' + key

    def tuple_contains_non_json_component(value):
        if value is None or isinstance(value, (str, bool, int, float)):
            return False
        if type(value) is tuple:
            return any(tuple_contains_non_json_component(item) for item in value)
        # Tuple subclasses and all other non-JSON values are rendered through
        # repr (or may define custom JSON-facing behavior); retain a type tag.
        return True

    if type(key) is tuple and tuple_contains_non_json_component(key):
        type_name = f'{type(key).__module__}.{type(key).__qualname__}'
        return path + '[<' + type_name + ':' + repr(key) + '>]'
    if isinstance(key, tuple) and type(key) is not tuple:
        type_name = f'{type(key).__module__}.{type(key).__qualname__}'
        return path + '[<' + type_name + ':' + repr(key) + '>]'

    encoded = json.dumps(key, ensure_ascii=False, default=repr)
    if not isinstance(key, str) and encoded.startswith('"'):
        type_name = f'{type(key).__module__}.{type(key).__qualname__}'
        return path + '[<' + type_name + ':' + encoded + '>]'
    return path + '[' + encoded + ']'


def guard_consumer_evidence(consumer: str, *args: Any, _assessment_context: dict | None = None,
                            _rule3_signature=None, _rule4_signature=None, **kwargs: Any) -> None:
    """Reject typed evidence before existing scalar components run.

    Dynamic Rule2 profile keys are retained as structured segments for
    contextual resolution. Display strings do not define identity. No evidence
    value is converted, no structural claim is authentication, and the
    original object remains in the decision.
    """
    from rules.common import Reading, Result
    evidence_classes = _evidence_classes()
    if consumer == 'rule2' and args and 'profile_data' in kwargs:
        raise ValueError('ambiguous Rule2 profile_data: positional and keyword supplied')
    profile_root = (('args[0]' if args else 'profile_data') if consumer == 'rule2' else
                    ('profile_data' if consumer == 'ventilation' else None))
    profile = ((args[0] if args else kwargs.get('profile_data')) if consumer == 'rule2' else
               (kwargs.get('profile_data') if consumer == 'ventilation' else None))
    pending = [(f'args[{i}]', value, ()) for i, value in enumerate(args)]
    pending.extend((key, value, ()) for key, value in kwargs.items())
    seen = set()
    while pending:
        path, value, parts = pending.pop()
        root_is_profile = profile_root is not None and (path == profile_root or path.startswith(profile_root + '.') or path.startswith(profile_root + '['))
        if isinstance(value, evidence_classes):
            if root_is_profile and parts:
                resolved = _resolve_dynamic_profile(profile, parts, boundary=consumer,
                                                    profile_context=kwargs if consumer == 'ventilation' else None)
                feature = _consumer_feature(consumer, path, profile=profile, segments=parts)
                decision = assess_candidate(feature, value, **(_assessment_context or {}))
                if resolved['status'] not in ('mapped', 'optional_absent'):
                    from dataclasses import replace
                    decision = replace(decision, reasons=decision.reasons + ('profile_context_' + resolved['status'],))
            elif consumer == 'rule4_simulation' and (path.startswith('simulation_profiles.') or path.startswith('simulation_profiles[')):
                feature = _consumer_feature(consumer, path, profile=kwargs.get('simulation_profiles'), segments=parts)
                decision = assess_candidate(feature, value, **(_assessment_context or {}))
            else:
                feature = _consumer_feature(consumer, path, rule3_signature=_rule3_signature, rule4_signature=_rule4_signature)
                decision = assess_candidate(feature, value, **(_assessment_context or {}))
            raise EvidenceNotEligible(consumer, path, decision)
        if isinstance(value, (dict, list, tuple, Reading, Result)):
            identity = id(value)
            # Simulation profiles have stricter Result-metadata traversal than
            # other roots. A shared object first encountered under another
            # root must still be examined in the profile context; retaining a
            # context-specific visited set also prevents recursive cycles.
            visit_key = ((identity, path == 'simulation_profiles' or
                          path.startswith('simulation_profiles.') or
                          path.startswith('simulation_profiles['))
                         if consumer == 'rule4_simulation' else identity)
            if visit_key in seen:
                continue
            seen.add(visit_key)
            if isinstance(value, dict):
                pending.extend((_path_child(path, key), item, parts + (key,)) for key, item in value.items())
            elif isinstance(value, (list, tuple)):
                pending.extend((f'{path}[{i}]', item, parts + (i,)) for i, item in enumerate(value))
            elif isinstance(value, Reading):
                if consumer in ('rule3', 'rule4', 'rule4_simulation', 'irrigation', 'water_source', 'pump_create', 'pump_transition', 'pump_policy', 'vent_lifecycle', 'ventilation', 'greenhouse_request'):
                    for field in ('unit', 'timestamp', 'method', 'quality', 'source'):
                        pending.append((path + '.' + field, getattr(value, field), parts + (field,)))
                pending.append((path + '.value', value.value, parts + ('value',)))
            else:
                pending.append((path + '.details', value.details, parts + ('details',)))
                if consumer in ('rule3', 'ventilation'):
                    pending.append((path + '.status', value.status, parts + ('status',)))
                elif consumer == 'pump_policy':
                    pending.append((path + '.status', value.status, parts + ('status',)))
                elif consumer == 'water_source':
                    pending.append((path + '.status', value.status, parts + ('status',)))
                elif consumer == 'rule4_simulation' and (path == 'simulation_profiles' or path.startswith('simulation_profiles.') or path.startswith('simulation_profiles[')):
                    # Profile values can be returned in simulation provenance;
                    # do not let nested typed evidence bypass the guard there.
                    pending.append((path + '.status', value.status, parts + ('status',)))
                if (consumer in ('ventilation', 'pump_policy', 'water_source') or
                    consumer == 'rule4_simulation' and (path == 'simulation_profiles' or path.startswith('simulation_profiles.') or path.startswith('simulation_profiles['))):
                    pending.extend((path + '.' + field, getattr(value, field), parts + (field,)) for field in ('rule', 'missing', 'reasons', 'references', 'data_sources'))


def legacy_consumer_disposition() -> dict:
    """Label the preserved legacy scalar path; not proof of a physical source."""
    return {'input_classification': 'legacy_scalar_unverified',
            'scientific_compatibility': 'not_established',
            'physical_model_eligible': False, 'actuator_authorized': False}


def separate_optional_rule1_nutrients(soil: Any, *, farm: str | None = None, plot: str | None = None,
                                      now: datetime | None = None) -> tuple[Any, tuple[tuple[str, CompatibilityDecision], ...]]:
    """Keep unsupported optional device N/P/K out of legacy Rule 1 scalars.

    Only direct typed values in the three optional measurement slots are
    separable. Raw registers, other fields, nested forms, and arbitrary objects
    are deliberately not rewritten. The caller's dictionary is never mutated;
    decisions retain the original objects, which remain non-authoritative.
    """
    if not isinstance(soil, dict) or not isinstance(soil.get('measurements'), dict):
        return soil, ()
    measurements = soil['measurements']
    excluded = []
    raw = soil.get('raw_registers')
    for key, register in (('nitrogen', '0x0004'), ('phosphorus', '0x0005'), ('potassium', '0x0006')):
        value = measurements.get(key)
        # Rule 1 would otherwise repopulate this field from a raw register.
        # Do not silently substitute a different source for rejected evidence.
        if is_b31_evidence(value) and not (isinstance(raw, dict) and register in raw):
            excluded.append((key, assess_candidate('rule1.reported_' + key, value, farm=farm, plot=plot, now=now)))
    if not excluded:
        return soil, ()
    clean_measurements = dict(measurements)
    for key, _ in excluded:
        del clean_measurements[key]
    return {**soil, 'measurements': clean_measurements}, tuple(excluded)


def _typed_paths(value: Any, prefix: str) -> list[tuple[str, Any]]:
    """Collect typed evidence in supported carriers without reading its value."""
    from rules.common import Reading, Result
    result, pending, seen = [], [(prefix, value)], set()
    while pending:
        path, item = pending.pop()
        if is_b31_evidence(item):
            result.append((path, item))
        elif isinstance(item, (dict, list, tuple, Reading, Result)):
            if id(item) in seen:
                continue
            seen.add(id(item))
            if isinstance(item, dict):
                pending.extend((f'{path}.{key}', val) for key, val in item.items())
            elif isinstance(item, (list, tuple)):
                pending.extend((f'{path}[{idx}]', val) for idx, val in enumerate(item))
            elif isinstance(item, Reading):
                pending.append((path + '.value', item.value))
            else:
                pending.append((path + '.details', item.details))
    return result


def separate_optional_s1_evidence(soil: Any, *, farm: str | None = None,
                                  plot: str | None = None, now: datetime | None = None):
    """Isolate optional structured/nested evidence; never allow silent fallback.

    The invalid structured sentinel keeps the existing nutrition engine's
    structured-entry precedence, including when bare/register values coexist.
    The returned decisions retain the original evidence by identity. The input
    is not mutated and no typed numeric value is extracted. Other fields stay
    subject to the usual fail-closed guard.
    """
    if not isinstance(soil, dict):
        return soil, (), ()
    clean = dict(soil)
    excluded, texture = [], []
    measurements = soil.get('measurements')
    raw = soil.get('raw_registers')
    replacement = dict(measurements) if isinstance(measurements, dict) else None
    raw_copy = dict(raw) if isinstance(raw, dict) else None
    suppressed_register = False
    optional = (('nitrogen', '0x0004'), ('phosphorus', '0x0005'), ('potassium', '0x0006'),
                ('salinity', '0x0007'), ('tds', '0x0008'))
    for name, register in optional:
        val = measurements.get(name) if isinstance(measurements, dict) else None
        nested = isinstance(val, dict) and is_b31_evidence(val.get('value'))
        rejected_measurement = is_b31_evidence(val) or nested
        fallback = rejected_measurement and raw_copy is not None and register in raw_copy
        feature = 'rule1.reported_' + name if name in ('nitrogen', 'phosphorus', 'potassium') else 'rule1.' + name
        if rejected_measurement:
            for path, evidence in _typed_paths(val, 'soil.measurements.' + name):
                decision = assess_candidate(feature, evidence, farm=farm, plot=plot, now=now)
                if fallback:
                    from dataclasses import replace
                    decision = replace(decision, reasons=decision.reasons + ('raw_register_fallback_suppressed',))
                excluded.append((path, decision))
            del replacement[name]
        raw_paths = (_typed_paths(raw_copy[register], 'soil.raw_registers.' + register)
                     if raw_copy is not None and register in raw_copy else [])
        if fallback or raw_paths:
            for path, evidence in raw_paths:
                from dataclasses import replace
                decision = assess_candidate('rule1.raw_' + name, evidence, farm=farm, plot=plot, now=now)
                reason = 'raw_register_fallback_suppressed' if fallback else 'raw_register_evidence_unavailable'
                excluded.append((path, replace(decision, reasons=decision.reasons + (reason,))))
            del raw_copy[register]
            suppressed_register = True
    if replacement is not None:
        clean['measurements'] = replacement
    if suppressed_register:
        clean['raw_registers'] = raw_copy
        # Retain Rule 1's original mode even if suppression empties the map.
        if 'npk_mode' not in soil and raw and not raw_copy:
            clean['npk_mode'] = 'ec_derived_placeholder'
    nutrients = soil.get('nutrients')
    if isinstance(nutrients, dict):
        replacement = dict(nutrients)
        for name in ('nitrogen', 'phosphorus', 'potassium'):
            paths = _typed_paths(nutrients.get(name), 'soil.nutrients.' + name)
            if paths:
                for path, evidence in paths:
                    feature = _consumer_feature('rule1', path)
                    excluded.append((path, assess_candidate(feature, evidence,
                                                           farm=farm, plot=plot, now=now)))
                # Explicit invalid structured entry wins over any bare scalar.
                replacement[name] = {'value': None}
        clean['nutrients'] = replacement
    paths = _typed_paths(soil.get('particle_size'), 'soil.particle_size')
    if paths:
        for path, evidence in paths:
            feature = _consumer_feature('texture', path.replace('soil.particle_size', 'args[0].particle_size', 1))
            texture.append((path, assess_candidate(feature, evidence,
                                                 farm=farm, plot=plot, now=now)))
        clean['particle_size'] = None
    return clean, tuple(excluded), tuple(texture)


def s1_unavailable_summary(decisions) -> list[dict]:
    """Serialize diagnostics, not the original (potentially arbitrary) object."""
    return [{'path': path, 'status': 'unavailable_not_used', 'reasons': list(d.reasons),
             'feature': d.consumer_feature, 'dimensional_status': d.dimensional_status,
             'method_status': d.method_status, 'scope_status': d.scope_status,
             'time_status': d.time_status, 'quality_status': d.quality_status,
             'provenance_status': d.provenance_status, 'physical_model_eligible': False,
             'actuator_authorized': False} for path, d in decisions]


def annotate_s1_nutrition_unavailability(assessment: dict, decisions) -> None:
    """Make the internal sentinel visible as unavailable, not an input error.

    The real nutrition engine already excluded the sentinel from eligible
    records. This annotation does not recalculate eligibility or compare values.
    """
    block = assessment.get('nutrition_assessment') if isinstance(assessment, dict) else None
    if not isinstance(block, dict):
        return
    for name in ('nitrogen', 'phosphorus', 'potassium'):
        prefix = 'soil.nutrients.' + name
        selected = [(path, d) for path, d in decisions if path == prefix or path.startswith(prefix + '.') or path.startswith(prefix + '[')]
        if not selected:
            continue
        for record in block.get('ineligible', []):
            if record.get('nutrient') == name:
                record['eligibility'] = 'input_evidence_unavailable'
                record['errors'] = ['Structured typed evidence was not used; no numeric value was extracted.']
                record['conflict_status'] = 'not_assessable_rejected_evidence'
                record['input_compatibility'] = s1_unavailable_summary(selected)
