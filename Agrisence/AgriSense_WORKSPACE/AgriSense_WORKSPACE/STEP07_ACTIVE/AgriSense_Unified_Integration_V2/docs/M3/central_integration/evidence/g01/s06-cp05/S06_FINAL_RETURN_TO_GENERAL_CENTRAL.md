# GC-S06 — final return to General Central

Branch `arena/92fe256e-agrisence`. Non-force. No merge, no deployment, no
physical actuation, no authority activation.

| identity | value |
|---|---|
| entry head | `9b564a64395422b20861eb65f9709e148c73f494` |
| tested executable head | `f26ac9bdbc4240f24f1250f1e69ce38d13aef5d5` |
| tested executable tree | `a84a9dcf270d515c1bfa8f94ca1264e652d28bba` |
| tested executable parent | `e45ada7205d303f101d705b8ebd94fd7ac3b61f6` |
| final published head | fixed by the push readback |

## §8 identifier ledger

| identifier | actual result |
|---|---|
| `RECOVERY_TARGET_SURVIVAL` | **SURVIVED** — original roots, receipts and history intact |
| `RECOVERY_LAST_COMPLETED_STAGE` | **C13** |
| `RECOVERY_QUALIFIED` | **TRUE** — `COLD_RUNTIME_QUALIFIED` |
| `C13_FINGERPRINT` | `c4405921dd7648b7154820b42ce082f3cf4123ad80558054c0211ccb7c13ba25` |
| `C13_EXPORT_VERIFIED` | **TRUE** — actual/final freeze byte-identical (`75d305cf…`) |
| `A06_EXACT_REBIND` | **NOT APPLIED** — justified: `paho` absent on both interpreters |
| `A06_ACTUAL_RESULT` | 5 passed / 5 failed / 0 errors / 0 skipped → **NOT MET** |
| `G01_ROUTE_CENSUS_EXECUTABLE` | **66 registered, 0 unclassified, 0 unbound policy entries**, derived by `coverage_report()` |
| `G01_ACTUAL_RESOURCE_SELECTION` | **IMPLEMENTED** for pump operations, vent operations/overrides/state, scoped climate buffers, global assets |
| `G01_CROSS_TENANT_ISOLATION` | **PASS** — detail `404`, list/count constrained, accounting `403` |
| `G01_NESTED_RESOURCE_ISOLATION` | **PARTIAL** — declared-scope↔record binding enforced; crop-session/device-node nesting not mapped (no such resource on these routes) |
| `G01_MUTATION_LINEARIZATION` | **EXACT for G01-owned effects** (`BEGIN IMMEDIATE`); **revalidated-before-effect** for cross-store pump/vent mutation — no 2PC, not claimed |
| `G01_DEVICE_AUTHORITY_BINDING` | **NOT IMPLEMENTED** — G01 device table still unbound to F02/F04 |
| `G01_ALTERNATE_ISSUER_UNREACHABLE` | **TRUE** — no environment switch; API returns `503`; synthetic factory is test-only |
| `G01_DEVICE_REVOCATION_ENFORCEMENT` | **NOT QUALIFIED** — depends on the unbound device path |
| `G01_CROSS_DOMAIN_MIGRATION` | **NOT QUALIFIED** — additive `user_version` 4→5 only |
| `G01_BACKUP_RESTORE_QUALIFICATION` | **NOT RE-QUALIFIED**; P5 primitives byte-preserved |
| `G01_AUTHORITY_CONFIGURATION_REFUSAL` | **PARTIAL** — newer-schema refusal + fail-closed unconfigured authority; no explicit allocation-identity gate before first write |
| `LOGIN_ABUSE_PROTECTION` | **IMPLEMENTED** — 5 failures/900 s → 300 s lock, one message, durable, concurrent-bypass proof, restart-persistent |
| `BOOTSTRAP_ATOMIC_SINGLE_USE` | **IMPLEMENTED** — one `BEGIN IMMEDIATE`; 4 concurrent → exactly one owner |
| `HARNESS_ENVIRONMENT_RESTORATION` | **PASS** — bootstrap token restored; Central's reproduced defect fixed |
| `A6_ACTUAL_CONNECTION_COVERAGE` | `PARTIAL` — G01 + managed app instrumentation; imported P5 backup/restore source-backed |
| `A6_NATIVE_QUALIFICATION` | **FALSE** |
| `A6_INT_01` | `IMPLEMENTED_CANDIDATE` / `HOST_TESTED` / `NOT_NATIVE_QUALIFIED` |
| `A5_R1_Q02` | **not qualified** |
| `R25_G01_DISPOSITION` | G01-scoped software obligations closed as listed; not a green block |
| `R25_G02_RESIDUAL` | **OPEN** — G02 not started |
| `G01_INTEGRATED_QUALIFICATION` | **FALSE** |
| `G01_CANDIDATE_READY_FOR_CENTRAL_REVIEW` | **TRUE** |
| `G01_ACCEPTED` | **FALSE_PENDING_CENTRAL_REVIEW** |
| `G01_AUTHORITY_ACTIVATED` | **FALSE** |
| `PHYSICAL_ENABLEMENT` | **FALSE** |
| `GATE_SW_ACCEPTED` / `GATE_FULL_ACCEPTED` | **FALSE** |

## What changed in code

`services/g01/resource_scope.py` (new authorization seam) · `services/g01/identity.py`
(bounded login, atomic bootstrap, `require_any`, `vent:simulate`, issuer removed,
schema 5) · `services/g01/route_policy.py` (resource classes, unscoped permission
handling, actor publication, executable census) · `services/g01/api_scope.py`
(device route fails closed as `503`) · `api/app.py` (pump/vent/irrigation
ownership resolution) · `tests/g01_test_support.py` (env restoration, private app
store) · `tests/g01/test_resource_authorization.py`, `test_login_and_bootstrap.py`
(new) · 57 historical modules (authentication import alias only).

## Remaining blockers (precise)

1. **`paho` absent** on host and runtime venv → A06 collection, A6 native
   qualification, F04 device-lifecycle binding and every real-broker campaign are
   blocked, not skipped by choice.
2. **Device authority binding** to F02/F04 is unbuilt; the alternate issuer is
   merely unreachable.
3. **Cross-domain nonempty migration + verified isolated restore** not executed.
4. **Login/bootstrap/census/abuse coverage is host-level only**; nothing is
   natively qualified except the runtime tuple itself.
5. 57-module authentication fan-out is applied, but suites that post readings
   still need the adapter secret; full-tree green is not claimed
   (`8799 passed / 245 failed / 125 skipped / 12 errors`).

Do not start G02 before Central reviews this integrated G01 result.
