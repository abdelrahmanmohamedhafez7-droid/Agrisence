# F03 final connected admission and runtime handoff

Finite closeout of D01–D03. Every result below is read from the committed JUnit in this
directory, produced against published source candidate `2326e76a8332`.

## D01 — an admitted ledger must be usable

| Requirement | Control | Result |
|---|---|---|
| `D01_ACTUAL_ADMITTED_WRITE_AND_REOPEN` | `test_D01_admitted_ledger_accepts_a_real_connected_cycle` | PASS |
| `D01_ASSIGNMENT_CONTINUITY` | `test_D01_assignment_continuity_across_reopen` | PASS |
| `D01_REJECTED_FILE_NON_MUTATION` | `test_D01_rejected_assignment_writes_nothing` | PASS |
| limitation, stated | `test_D01_content_rewrite_on_the_same_file_is_not_detected_and_is_documented` | PASS |

**The defect.** `admit` opened `mode=ro` for its checks, then executed
`PRAGMA journal_mode = WAL` on that same handle and returned it. The pragma *succeeded*
because the database was already WAL, so nothing failed until the first write, which gave
`attempt to write a readonly database`. The control that was supposed to cover this compared
the bytes of a **rejected** database: a claim about refusals, silent about whether an admitted
ledger can be used.

**The correction.** Inspect read-only → verify identity and environment → close → reopen
write-capable on the same assignment → re-verify identity → configure the journal → prove the
write path inside a transaction that is rolled back. A refusal is byte-identical afterwards
because it never had a write path to begin with.

**The limitation, not hidden.** Rewriting a ledger's content in place keeps its `dev:ino`, so
admission cannot detect it. Two path stats are not handle-identity proof — Central's finding
is correct, and the control asserts the limitation rather than implying coverage. Closing it
needs an enforced ownership/lease contract on an owned directory. **That is an open blocker.**

## D02 — the exact issued command and current authority before dispatch

| Requirement | Control | Result |
|---|---|---|
| `D02_VALIDATED_EXACT_WIRE_BINDING` | `test_D02_exact_validated_bytes_are_persisted` | PASS |
| `D02_INCOMPLETE_BINDING_NON_DISPATCHABLE` | `test_D02_incomplete_binding_cannot_dispatch_across_restart` | PASS |
| `D02_ACTUAL_CURRENT_AUTHORITY_AT_DISPATCH` | `test_D02_revoked_authority_refuses_before_the_adapter` | PASS |
| `D02_LEGACY_FIXTURE_BYPASS_REFUSAL` | `test_D02_legacy_fixture_entry_cannot_dispatch_a_connected_command` | PASS |
| `D02_CONNECTED_RECEIPT_AUTHORITY` | preserved from the previous round (25 C01–C04 controls, still passing) | PASS |

**The defect.** `_reserve_for_send` checked disposition and expiry, then reached the adapter.
An unbound or revoked command arrived at the domain, and its receipt was refused afterwards —
a description of history, not a gate on effect. `bind_issued_wire` stored a digest and a
revision but not the message, so the gate had nothing exact to check against.

**The correction.** The canonical bytes are persisted beside their digest and cross-checked at
bind time. Reserved sends require the binding (digest **and** bytes, re-hashed) and revalidate
current device authority from the durable relation.

**The lane trap.** The gate is scoped by the **ledger's** recorded environment, not the
command's `environment` column — that column reads `sim` inside fixture-provisioned ledgers,
so scoping on it silently disabled the gate. Nineteen accepted isolated controls caught the
mistake; their assertions were unchanged, only how they obtain dispatchable commands.

## D03 — exact intent, and resolution that names this command's operation

| Requirement | Control | Result |
|---|---|---|
| `D03_STOP_NON_DUPLICATION` | `test_D03_pump_stop_cannot_create_a_run` | PASS |
| `D03_EXACT_INTENT_AND_PARAMETER_BINDING` | `test_D03_window_desired_state_must_match_the_command`, `test_D03_mismatched_parameters_refuse_before_effect` | PASS |
| `D03_EXACT_DOMAIN_RESOLUTION_CORRELATION` | `test_D03_resolver_cannot_settle_on_an_unrelated_operation` | PASS |
| `D03_UNCERTAINTY_CONSERVATION` | `test_D03_uncertainty_is_conserved_when_resolution_proves_nothing` | PASS |

**Three defects.**

1. The pump adapter accepted `pump_stop` and called `create_operation` — which creates a
   **run**. A durable stop started watering. The service has no "a stop creates an operation"
   interface, so an unsupported stop is now refused before any effect, as a non-execution.
2. The window adapter took `desired_state` from its own inputs, so a command recorded as
   `open` could be performed as `closed`. The command decides now; disagreement is a refusal.
3. `reconcile` wrote whatever `operation_id` a resolver returned, so an unrelated valid
   operation settled the link. Resolution is bound to the command's deterministic event
   identity; anything else leaves the link unresolved.

**What was deliberately not done.** The pump adapter does **not** pass `authorized_runtime_s`
to `create_operation`. That service derives the runtime from its own recomputation and takes
no runtime argument, precisely so an operation is never created from caller-supplied runtime.
Imposing the command's value would re-implement the service's authority. The adapter refuses a
command that authorises no runtime instead, and the contract makes such a command
unconstructible.

## Targeted mutation result

`6 KILLED / 1 SURVIVED` across seven mutants of exactly the new gates. The survivor —
"window takes `desired_state` from inputs" — is genuine redundancy: the inputs-disagreement
refusal fires first, so reverting the argument alone still refuses. Recorded, not repaired by
deleting the earlier check to make the mutant look lethal.

No historical campaign was re-run; the three previously reported survivors are unchanged.

## Runtime

`CPython 3.11.2 / SQLite 3.40.1 / OpenSSL 3.0.20 / zlib 1.2.13`. Both qualified runtime paths
are **ABSENT** and were not reconstructed — Central's instruction for this assignment. The A06
runtime-identity control **skips** rather than passes, and the skip is listed by name in the
JUnit. These results are **development evidence on a substitute runtime**, not a qualified
certification. `QUALIFIED_RUNTIME_REVERIFICATION=PENDING`.
