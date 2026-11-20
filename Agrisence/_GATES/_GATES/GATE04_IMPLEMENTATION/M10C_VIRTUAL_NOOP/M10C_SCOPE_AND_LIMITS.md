# M10C — Engineering boundary

**Added:** `api/scoped_virtual_fixture_m10c.py`, `services/virtual_fixture_m10c.py`, `tests/test_gate04_virtual_fixture_m10c.py`.

**Modified:** `api/app.py` for strictly optional loopback-only router registration. SHA256SUMS manifest updated.

**No modifications:** M10B's ACK backend or API, M10A history, Rules 1–5, crop catalogs / profiles, real model weights, weather integration, irrigation controller, ESP32 adapter, persistent DB.

**Execution semantics:** deterministic local metadata-only synthetic no-op step. Correlates prepare/ack against existing M10B token + snapshot contract. Execution digest represents provenance only. No simulator physics, irrigation authorization, pump action or environmental forecast.

**Flags:** off by default; `AGRISENSE_ENABLE_DEV_SCOPED_V2=1`, `AGRISENSE_ENABLE_M10B_SIM_ACK=1`, and `AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE=1`; 127.0.0.1/::1/testclient only.

**Testing:** Complete Windows regression and chained original real-model smoke required before acceptance. Local isolated contract tests cannot substitute for Windows with real model artifacts.
