# CP03 — final evidence semantics correction: recorded path allowlist

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

**Entry** `d732b27e42819315a2185c88aaca8580555cede6` / tree `ab936a0f7e22508a51cc64367651c2754bd7532e` / parent `2abf60daccb942f765fe12f17105df9d45a9a742`

Recorded **before** editing, per §6.

## Authorized for modification

| Path | Why |
|---|---|
| `iot/f04_domain_reconciliation.py` | S01, S02, S03 — the three evidence substitutions live here |
| `iot/f04_gateway.py` | S03 — the live call site forwards a caller summary instead of durable evidence |
| `iot/f04_runtime.py` | S04 — receipt counters |
| `tests/test_f04_domain_reconciliation.py` | affected F04-specific controls |
| `tests/test_f04_runtime.py`, `tests/test_f04_a5_a6_discharge.py`, `tests/test_f04_trust_*` | only where a control asserts the corrected semantics |

## Explicitly NOT modified

`iot/f01_contracts.py`, `iot/f02_*`, `iot/f03_*`, scientific models, profiles, accepted domain service
contracts, schemas. F03's `ResultEvidenceIdentity` / `_result_payload` is **protected** — see the
dependency finding in `34_`.

## Additive evidence

`docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/`
