# CP03 — calibration/profile versions, binding revisions, sessions (MOD-05, MOD-06, MOD-07)

`services/g05/sensors.py::run_cp03()` · 17 controls · 0 failed ·
`evidence_scope: {field_calibration_claimed: false, physical_commissioning_claimed: false}`.

## Packaged authority (real reviewed configuration)

| document | sha256 |
| --- | --- |
| `f02-b3-1-r2a-authority-v1.json` | `747f19c30e75f53481e0c392797bb9ed0cf6ce2f217c611ea089889390d93ebf` |
| `f02-b3-1-r2a-authority-v2.json` | `1ae7a7ef0df5d7f791473e40e996ba130a55d11ae6499e15623b91ed75a00b82` |

Chain loads revision 2 with profile version 1 `retired` (digest `a99c3c29…f889ce`) and version 2
`active` (digest `7082c45d…10b1f`). Refused: wrong pin (`authority document digest mismatch`),
missing document (`missing authority document`), chain with only v2 (`invalid authority history
chain`).

## Ingestion across a binding revision change (MOD-06, real B2/B3.1 machinery, synthetic allocation)

| step | value | unit | profile version | binding revision |
| --- | --- | --- | --- | --- |
| initial | 20.0 | °C | 1 | 1 |
| after binding revision change + new session | 20.0 | °C | 2 | 2 |

Same conversion, **new profile identity** (`identical_conversion_but_new_identity: true`); the
historical v1 digest is still resolvable and its state is `retired`; both binding revisions are
recorded in the observation history.

Refusals: stale session → `ProvisioningError: session unavailable`; superseded binding revision →
`ProvisioningError: current binding unavailable`; a channel bound to a different measurement type is
accepted by the B2 registry and then **refused by the accepted profile authority** (`boundary:
profile authority`, `registry_accepted: true`) — i.e. the fail-closed boundary is the authority, not
the registry.

Note on method: a refused resolution inside a managed lease leaves the documented "uncertain"
ownership marker, so each refusal runs on its own clean store. That is recorded rather than papered
over.

## Calibration replacement (MOD-05, synthetic coefficients)

raw 1000 → v1 coefficients `52.0`; v2 coefficients `61.0`; replay of v1 `52.0` (stable); out-of-range
input refused (`outside profile range`). `scope_note: "reference-level coefficient application only;
not a field calibration"` — no physical calibration evidence is invented.

## Dependent/optional sensor gate (MOD-07)

| control | result |
| --- | --- |
| required input absent | `assess_candidate('Tair', None)` → `outcome: unavailable`, `reasons: (missing_input,)` |
| legacy scalar dict | `untrusted_or_legacy_input` |
| typed `Quantity` without authority | refused: `physical_model_eligible: false`, `actuator_authorized: false` |
| optional sensor removed | nitrogen sentinel removed while `ph`/`ec` retained; consumer isolated |
