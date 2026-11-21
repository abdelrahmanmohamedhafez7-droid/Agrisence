"""Reviewed local Rule 2 plugin v3: comprehensive multi-crop suitability engine.

Registers the comprehensive, data-driven crop assessment and, unlike v2,
forwards the trusted season/region context (month / farm_region) through the
ACTIVE registry-selected Rule 2 path. The artifact is review-trusted only by
being locally reviewed and pinned; it is not an agronomic certification, a
planting clearance, or a probability of success.
"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from rules.rule2_comprehensive import evaluate_crops as _evaluate_crops


def evaluate(profile_data, *, environment, soil_result, target_crop=None,
             measurement_methods=None, environmental_observations=None,
             weather=None, stage=None, period=None, context=None):
    return _evaluate_crops(
        profile_data, environment=environment, soil_result=soil_result,
        target_crop=target_crop, measurement_methods=measurement_methods,
        environmental_observations=environmental_observations,
        weather=weather, stage=stage, period=period, context=context)
