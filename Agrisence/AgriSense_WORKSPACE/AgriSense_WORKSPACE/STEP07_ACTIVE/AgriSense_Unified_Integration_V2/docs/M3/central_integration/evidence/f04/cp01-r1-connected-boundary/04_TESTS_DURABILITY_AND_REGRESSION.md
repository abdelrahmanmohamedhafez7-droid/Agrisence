# CP01-R1 Tests, Durable State and Regression

All runs at the tested candidate through the A3 wrapper (`a3_run.py`, suppressed launch,
`-E -s -S -B`), qualified runtime CPython 3.12.12, fresh isolated stores, one clock.
Counts are read from the committed JUnit files.

## Populations

| Population | Modules | Collected | Passed | Failed | Error | Skipped | xfail | Exit | Wrapper |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| F04 CP01-R1 | 5 | 98 | 98 | 0 | 0 | 0 | 0 | 0 | PASS |
| F03 full | 4 | 225 | 225 | 0 | 0 | 0 | 0 | 0 | PASS |
| F02 affected | 2 | 53 | 53 | 0 | 0 | 0 | 0 | 0 | PASS |

`junit_f04.xml` `tests="98" errors="0" failures="0" skipped="0"`
`junit_f03-225.xml` `tests="225" errors="0" failures="0" skipped="0"`
`junit_f02-affected.xml` `tests="53" errors="0" failures="0" skipped="0"`

The single F02 warning is the pre-existing deprecation warning in the accepted suite,
visible in `pytest_f02-affected.log`, produced by no F04 code.

## Historical node conservation — 73 → 73

| Module | At CP01 | At CP01-R1 | Status |
|---|---:|---:|---|
| `test_f04_transport.py` | 34 | 34 | unchanged |
| `test_f04_authority.py` | 14 | 14 | unchanged |
| `test_f04_gateway.py` | 14 | 14 | unchanged |
| `test_f04_causal_controls.py` | 11 | 11 | unchanged count; M6 rewritten in place |
| **historical total** | **73** | **73** | **conserved** |
| `test_f04_connected_lifecycle.py` | — | 25 | new |
| **total** | **73** | **98** | |

No historical node was removed, renamed, skipped, xfailed or weakened. The one in-place
change is M6, whose original assertion referenced the removed bypass signature; it now
asserts that the bypass is unexpressible, which is strictly stronger.

## Durable-state assertions in the new controls

Every negative asserts both the refusal cause and the absence of an unauthorized effect.

| Control | Refusal cause asserted | Durable side effect asserted absent |
|---|---|---|
| C1-N1 foreign principal | `f02_receipt_authority_refused` @ `f02_sessions` | `f03_operation_inbox` count unchanged; command still `AUTHORIZED` |
| C1-N2 revoked credential | F02 refusal @ `f02_sessions` | inbox unchanged; **F03 ledger authority deliberately NOT rewritten** |
| C1-N3 stale session/boot | `authority` | inbox unchanged |
| C1-N4 foreign environment | `structure` | inbox unchanged |
| C1-N5 topic/kind | `delivery_kind_contradicts_message`, `topic_contradicts_message` | inbox unchanged |
| C1-N6 mid-flight change | `authority`, `superseded_by_concurrent_change` | detected and reported, not hidden |
| C1-N7 forged `source_id` | `authority` | inbox unchanged |
| C2-N1 forged claim | `claim_owner_token_mismatch`, `CLAIM_OWNER_MISMATCH` | `t.sent == ()` |
| C2-N2 expired | submission `EXPIRED` + dispatch refusal | zero outbox rows; `t.sent == ()` |
| C2-N3 / N3b / N3c tampered or absent wire | `ISSUED_WIRE_BINDING_INCONSISTENT`; adapter `DispatchInterrupted` | `t.sent == ()` |
| C2-N6 repeat | `ATTEMPT_STATE_SENT` | exactly one transmission |
| C2-N7 possibly sent | `possibly_sent`, `retry_eligible: False` | durable state stays `CLAIMED` |
| C2-N8 transport failure | `failed` / `TRANSPORT_REFUSED` / `verdict_class: transport` | `physical_delivery: False`, `ack_is_completion: False` |

C2-P additionally asserts the transmitted bytes equal the **persisted** `wire_payload`, and
that the durable outbox row advanced to `SENT` through the outbox rather than around it.

## Mutations — 16 applied, 16 killed, 0 survived

8 CP01 mutants re-executed, 8 new. Full machine-readable results in `mutation_sweep.json`.

Three survived the first pass and exposed real gaps:

| Mutant | Why it initially survived | Control added |
|---|---|---|
| M6 claim-shape | no test passed a non-Claim object | `test_C2_N1b_a_claim_shaped_object_is_refused_before_any_send` |
| R4 adapter digest | the outbox independently refuses tampered bytes, so the adapter's own check was never reached in the original control | `test_C2_N3b`, `test_C2_N3c` drive the adapter directly |
| R7 post-consumption equality | C1-N6 already refuses via the post snapshot alone | `test_C1_N6b` isolates the comparison by drifting a single field |

All 16 are KILLED after the added controls. The survivals are recorded rather than omitted.

## Runtime and isolation

| Item | Value |
|---|---|
| Interpreter | `/home/user/agrisence-a3/runtime/venv/bin/python` 3.12.12 |
| `pip freeze --all` | 123 entries, SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` |
| `.pth` pin | `distutils-precedence.pth` `2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224` |
| Launch | `-E -s -S -B`, suppression verified by the wrapper |
| Reuse | the qualified runtime was **reused**, not rebuilt; A7's 3.11.2 never used |

The guard was also observed working correctly: one early invocation lacking
`A3_LANE_PROCESS_DIR` returned `A3_DB_GUARD: FAIL`, `APPLICATION_IMPORT_REACHED: NO`,
`DATABASE_MUTATION: NONE_BY_GUARD`, exit 3.
