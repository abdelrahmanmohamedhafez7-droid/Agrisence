# AgriSense AI — System Orchestrator (V1)

## What was added
- `system_orchestrator.py`: coordinates Sensors Manager, API Manager, Data Merger, Data Buffer, Prediction Pipeline, and the existing Rules Backend Adapter.
- `tests/test_system_orchestrator.py`: automated tests for collection, six-reading readiness, forecast handoff, and decision-only safety.

## Important data contract
Each registered API provider must return the model feature keys it owns, using the exact names configured in `config/settings.py`. For the current model, the five external features are `Tout`, `Rhout`, `Windsp`, `Rain`, and `Iglob`; the indoor sensor input provides `Tair`, `Rhair`, `CO2air`, `VentLee`, and `Ventwind`.

The orchestrator uses the Sensor Registry and Feature Mapping to accept direct legacy features or nested `sensors` payloads. The orchestrator waits for six readings at the configured five-minute interval (4.9–5.1 minutes). Then call `run_cycle(context=...)` with at least `crop` and `stage`. Optional `irrigation` is passed to Rule 4 using the existing backend adapter contract. Prediction values are forwarded to Rule 3 as `forecast.temp_10m` and `forecast.rh_10m`.

## Basic usage
```python
from system_orchestrator import SystemOrchestrator

system = SystemOrchestrator()
# Register real API providers on system.apis before collecting readings.

system.add_reading({
    "Tair": 25.0,
    "Rhair": 60.0,
    "CO2air": 500.0,
    "VentLee": 20.0,
    "Ventwind": 30.0,
    # Optional: timezone-aware datetime or ISO-8601 timestamp.\n    # You can also supply `external` or `features` objects.
    # "timestamp": "2026-11-14T10:00:00+02:00",
})
# Repeat once every five minutes until six readings are buffered.

result = system.run_cycle(context={
    "crop": "tomato",
    "stage": "vegetative",
    "environment": "greenhouse",
})
print(result)
```

## Safety
This module does not operate a pump, ventilation motor, or ESP32. Rule outputs remain recommendations. Rule 4 irrigation inputs (`soil_moisture`, `water_level`) and the irrigation configuration must be supplied using the existing adapter's expected schema. Do not enable automatic actuation until sensor units, calibration, freshness, interlocks, and hardware feedback are verified.

## Tests
Run from the project root:
```powershell
python -m pytest -q tests/test_system_orchestrator.py
```
