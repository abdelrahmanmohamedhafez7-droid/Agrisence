# CP03 Shared Contract Closure — recorded edit allowlist

Recorded BEFORE any edit, per packet §9.

| Area | Path | Reason |
|---|---|---|
| F04 | `iot/f04_gateway.py` | SC01 outbound wrapper reconstruction, SC02 operation version |
| F04 | `iot/f04_transport.py` | OutboundFrame construction / directional kind sets |
| F04 | `iot/f04_runtime.py` | SC05 inbound direction enforcement at the runtime entry |
| F04 | `iot/f04_domain_reconciliation.py` | SC03 outcome/quality correspondence |
| F04 | `iot/f04_main_node.py` | only if the connected lifecycle requires it |
| F04 | `scripts/f04_broker/*` (simulator support) | device model that parses received bytes via the validator |
| F03 (bounded) | `iot/f03_connected.py` | SC01 durable issuance snapshot |
| F03 (bounded) | `iot/f03_contracts.py` | only if a contract-level projection is required |
| F03 (bounded) | `iot/f03_inbox.py` | only if receipt identity requires it |
| F03 (bounded) | `iot/f03_wire.py` | only to preserve the frozen F01 stop parameter contract |
| Tests | affected focused `tests/test_f04_*.py`, `tests/test_f03_cp03_*.py` | controls for the above |
| Evidence | `docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/` | additive only |

## Forbidden (unchanged)
`iot/f01_contracts.py`, F02, F03 database schemas, scientific models/thresholds,
A7 artifacts, parallel-owned files.

## Flags
F01_MODIFICATION=false, F02_MODIFICATION=false, DATABASE_SCHEMA_MIGRATION=false,
CANONICAL_RUNTIME_REBUILD=false, GENERAL_F03_REOPENING=false.
