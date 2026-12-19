# CP04 — versioned consumer contracts through a compatible adapter replacement (MOD-08, MOD-12)

`services/g05/transport.py::run_cp04()` · 30 controls · 0 failed.

## What was replaced

Two **client adapters written into the allocation**, both handing bytes to the shipped
`iot.contracts.validate_telemetry` (schema `1.0`). v2 adds one wire-only field (`transport_hop`) and
drops it before validation. No production gateway was replaced, no database engine migrated, and
nothing is recalculated on the client.

| control | result |
| --- | --- |
| `domain_result_identical` | `true` — v1 and v2 produce the same `TelemetryEnvelope` facts |
| `no_rescaling` | `true` — 25.0 stays `25.0 °C` (no unit or scale change on the client) |
| `v1_rejects_unknown_version` / `v2_rejects_unknown_version` | both refuse schema `3.1` → **no hidden downgrade** |

## Contract refusals (9)

`unknown_schema_version` · `downgrade_attempt` (0.9) · `missing_unit` · `non_finite_value` ·
`stale_frame` (> 600 s) · `future_frame` (> 30 s ahead) · `unknown_quality` · `missing_device` ·
`boolean_sequence`.

## External API stability (authenticated with an allocation-local operator session)

`/api/v1/health`, `/api/v1/iot/contracts`, `/api/v1/models/registry`, `/api/v1/profiles/crops` —
status codes, key sets and payload digests are **identical before and after** the adapter selection
changes (`api_contract_after_adapter_swap.unchanged: true`). `telemetry_schema_version: "1.0"` is
served from the shipped contract, not from the adapter.

## Authorization and audit preserved (G01 boundary)

| control | status | meaning |
| --- | --- | --- |
| anonymous read of `/api/v1/models/registry` | 401 | `a bearer session token is required` |
| operator session | 200 | admitted |
| viewer session reading registry metadata | 200 | route is classified `HUMAN_AUTHENTICATED` (session only) — recorded as the accepted classification, not a bypass |
| `DELETE /api/v1/models/crops/{id}` as viewer / operator | 403 / 403 | `assets:write` demanded by policy, membership needed for `farm='*'` |
| `GET /api/v1/vent-simulation/state?farm=greenhouse-b…` (owner-b) | 200 | own scope admitted |
| same read for `greenhouse-a` by owner-b | 403 | `actor has no membership covering farm='greenhouse-a' plot='plot-1'` |
| same read with no `farm` | 422 | `this route requires an explicit farm scope` |

`authorization_history_preserved.unchanged: true` — every decision above is identical after the
adapter swap.

## Physical boundary unchanged

`DisabledESP32Adapter` refuses ingest and command (`HardwareNotCommissioned`); simulated status
reports `actuation_enabled: false`; `PHYSICAL_ENABLEMENT` remains `False`.
