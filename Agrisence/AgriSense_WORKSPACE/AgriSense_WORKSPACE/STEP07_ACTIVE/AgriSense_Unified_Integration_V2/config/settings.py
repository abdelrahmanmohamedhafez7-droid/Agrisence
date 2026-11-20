"""Runtime settings loaded from the model contract configuration.

The current released model contract is six chronological readings, ten ordered
features and two targets. The values are config-driven so a retrained model can
adopt a different feature count/sequence length after all artifacts and schemas
are updated together; existing artifacts are never silently reshaped.
"""
from __future__ import annotations

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_NAME = "AgriSense AI"
PROJECT_VERSION = "1.2.3"

_MODEL_CONFIG_PATH = BASE_DIR / "config" / "model_config.json"
try:
    _MODEL_CONFIG = json.loads(_MODEL_CONFIG_PATH.read_text(encoding="utf-8"))
    _INPUT_CONFIG = _MODEL_CONFIG["input"]
    _METADATA_NAME = _MODEL_CONFIG.get("preprocessing", {}).get("metadata", "metadata.json")
    _METADATA_PATH = BASE_DIR / "artifacts" / _METADATA_NAME
    _METADATA = json.loads(_METADATA_PATH.read_text(encoding="utf-8"))
except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
    raise RuntimeError(f"Unable to load runtime model contract: {exc}") from exc

SELECTED_FEATURES = list(_INPUT_CONFIG.get("features", []))
TARGET_COLUMNS = list(_METADATA.get("target_columns", []))
REQUIRED_READINGS = int(_INPUT_CONFIG.get("number_of_readings", 0))
READING_INTERVAL_MINUTES = int(_INPUT_CONFIG.get("reading_interval_minutes", 0))
FORECAST_HORIZON_MINUTES = int(_INPUT_CONFIG.get("forecast_horizon_minutes", 0))
if not SELECTED_FEATURES or len(set(SELECTED_FEATURES)) != len(SELECTED_FEATURES):
    raise RuntimeError("model_config.input.features must be a non-empty unique ordered list")
if REQUIRED_READINGS < 2 or READING_INTERVAL_MINUTES <= 0 or FORECAST_HORIZON_MINUTES <= 0:
    raise RuntimeError("Model sequence length, reading interval and forecast horizon must be positive")
if not TARGET_COLUMNS or len(set(TARGET_COLUMNS)) != len(TARGET_COLUMNS):
    raise RuntimeError("Model metadata target_columns must be a non-empty unique list")

# Existing API v1 exposes temperature and humidity forecasts. Changing target
# names/count requires an API output-contract version change, not just a model file.
if TARGET_COLUMNS != ["Tair", "Rhair"]:
    raise RuntimeError("API v1 currently requires model targets ['Tair', 'Rhair']; use a new API contract for other targets")

MODEL_DIR = BASE_DIR / "artifacts"
_MODELS = _MODEL_CONFIG.get("models", {})
TEMPERATURE_MODEL = _MODELS.get("temperature", {}).get("file", "catboost_tair.cbm")
HUMIDITY_MODEL = _MODELS.get("humidity", {}).get("file", "gru_model.keras")
_PREPROCESSING = _MODEL_CONFIG.get("preprocessing", {})
FEATURE_SCALER = _PREPROCESSING.get("feature_scaler", "feature_scaler.json")
TARGET_SCALER = _PREPROCESSING.get("target_scaler", "target_scaler.json")
METADATA_FILE = _PREPROCESSING.get("metadata", "metadata.json")

READING_INTERVAL_TOLERANCE_SECONDS = 6
MAX_EXTERNAL_SOURCE_SKEW_SECONDS = 120
MAX_INPUT_AGE_SECONDS = 600
API_HOST = "127.0.0.1"
API_PORT = 8000
LOG_DIR = BASE_DIR / "logs"
LOG_LEVEL = "INFO"
DEFAULT_MODE = "AUTOMATIC"
AVAILABLE_MODES = ["AUTOMATIC", "MANUAL"]
