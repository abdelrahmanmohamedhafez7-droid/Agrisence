# GC-S07 — final return to General Central

Branch `arena/92fe256e-agrisence`. Non-force. No merge, no deployment, no
physical actuation, no authority activation.

| identity | value |
|---|---|
| entry head | `3af5939f16c1958465f23f2e574fa44a508222ea` |
| tested executable head | `daaf9bc48cfcd8248743b50a812231f2ae2a8cf5` |
| tested executable tree | `2b915a549c011b26a7e69c256565defa4ab8cf12` |
| tested executable parent | `3af5939f16c1958465f23f2e574fa44a508222ea` |
| final published head | fixed by the push readback |

## §8 identifier ledger

| identifier | actual result |
|---|---|
| `RECOVERY_TARGETS_TOTAL_STARTED` | 1 |
| `RECOVERY_TARGET_SURVIVAL` | **SURVIVED** and consumed in place; no replacement target |
| `C13_LIVE_IDENTITY_VERIFIED` | **TRUE** — fingerprint recomputed from the live file payload |
| `C13_EXPORT_VERIFIED` | **TRUE** — accepted P1 exporter, PASS, exact bytes, 830 files |
| `C13_FINGERPRINT` | `c4405921dd7648b7154820b42ce082f3cf4123ad80558054c0211ccb7c13ba25` |
| `PAHO_SEPARATE_CLIENT_PRESENT` | **TRUE** |
| `PAHO_ACTUAL_IMPORT_PATH` | `/home/user/p1s04-broker/client/lib/python3.12/site-packages/paho/mqtt/client.py` |
| `PAHO_VERSION` | **2.1.0** |
| `QUALIFIED_EXECUTION_ENVIRONMENT` | `PYTHONPATH=<broker client>/lib/python3.12/site-packages` + `/home/user/p1s04-runtime/venv/bin/python -B` (resolves to `python312/bin/python3.12`, prefix `venv`, base `python312`) |
| `A06_EXACT_REBIND` | **APPLIED** — minimum literals only, all refusal predicates preserved |
| `A06_ACTUAL_COLLECTION` | `tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one` + `tests/test_f04_d40_a06_binding.py` |
| `A06_ACTUAL_RESULT` | **10 passed / 0 failed / 0 errors / 0 skipped** (exit 0) |
| `G01_DEVICE_AUTHORITY_BINDING` | **NOT IMPLEMENTED** — no F02/F04 credential, session or binding is consumed by any G01 route; the ingestion boundary remains a shared internal adapter |
| `G01_DEVICE_REVOCATION_ENFORCEMENT` | **NOT IMPLEMENTED** — follows from the above; no device revocation is consulted |
| `G01_ALTERNATE_ISSUER_UNREACHABLE` | **TRUE** — no environment switch, API returns 503, factory is test-only |
| `G01_NONEMPTY_CROSS_DOMAIN_MIGRATION` | **NOT IMPLEMENTED** — G01 schema is still created independently; no shared-version reconciliation exists |
| `G01_AUTHORITY_CONFIGURATION_REFUSAL` | **PARTIAL** — refuses newer  and refuses to bootstrap without a configured token; no allocation-identity gate before first write |
| `G01_BACKUP_RESTORE_QUALIFICATION` | **NOT RE-QUALIFIED** — P5 primitives byte-preserved but not exercised on the integrated path |
| `G01_HISTORY_CONSERVATION` | **NOT QUALIFIED** — depends on the migration/restore work above |
| `G01_PLOT_SCOPE_WIDENING_REFUSAL` | **PASS** — directional coverage, causal controls in place |
| `G01_SOURCE_CONSTRAINED_SELECTION` | **IMPLEMENTED** for pump operations (SQL-level  from fresh authority); vent overrides already select by scope at the store |
| `G01_NESTED_RESOURCE_ISOLATION` | **PARTIAL** — record↔declared scope binding enforced for pump/vent; no crop-session or device-node nesting exists to bind |
| `G01_MUTATION_LINEARIZATION` | **EXACT** for G01-owned effects (`BEGIN IMMEDIATE`); **revalidated-before-effect** for cross-store pump/vent — no 2PC, not claimed |
| `A6_ACTUAL_CONNECTION_COVERAGE` | **PARTIAL** — G01 authority and managed app connections observed; imported P5 backup/restore path not exercised |
| `A6_NATIVE_QUALIFICATION` | **FALSE** |
| `A6_INT_01` | `IMPLEMENTED_CANDIDATE` / `HOST_TESTED` / `NOT_NATIVE_QUALIFIED`; reconciler unchanged |
| `A5_R1_Q02` | **not qualified** |
| `S06_FULL_TREE_NONPASS_DISPOSITION` | S07-CP04 taxonomy: A resolved for A06, B resolved for 60 modules, C open, D none found, E open, F not established |
| `AFFECTED_NATIVE_TEST_POPULATION` | 10 A06 nodes; 361 host nodes in both orders |
| `AFFECTED_NATIVE_TEST_RESULT` | 10/10 passed native; 361/361 passed host |
| `A6_G01_G17_LEDGER` | A6 connection instrumentation conserved and now exercised by A06 (10 nodes); per-requirement ledger unchanged from S04/S06 except A06 = **MET** |
| `R25_G01_DISPOSITION` | device binding and storage migration remain open; not a green block |
| `R25_G02_RESIDUAL` | **OPEN** — G02 not started |
| `G01_INTEGRATED_QUALIFICATION` | **FALSE** |
| `G01_CANDIDATE_READY_FOR_CENTRAL_REVIEW` | **TRUE** |
| `G01_ACCEPTED` | **FALSE_PENDING_CENTRAL_REVIEW** |
| `G01_AUTHORITY_ACTIVATED` | **FALSE** |
| `PHYSICAL_ENABLEMENT` | **FALSE** |
| `GATE_SW_ACCEPTED` / `GATE_FULL_ACCEPTED` | **FALSE** |

## Remaining open obligations (stated, not dressed up)

1. **G01 device authority binding** to F02/F04 registry identity, credential
   references, session authority, binding revisions and revocation. This is the
   largest remaining implementation item; it was not attempted beyond establishing
   that no G01 route consumes any device authority today.
2. **Nonempty cross-domain migration** across persistence/F02/G01 version domains
   with history conservation, rollback/restart and verified isolated restore,
   plus an explicit allocation-identity gate before schema writes.
3. **A6_INT_01 / A5_R1_Q02** at the integrated boundary.
4. **Nonpass class C/E/F** reconciliation in the affected suites.

Do not start G02 before Central reviews this increment.
