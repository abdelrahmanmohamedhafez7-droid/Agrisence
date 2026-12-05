# D07 — Finite causal acceptance matrix

**Status:** `DESIGN_ONLY` — no row is executable yet; each names the checkpoint at which it
becomes executable

**Finite by construction.** This matrix is the *complete* set of F03 acceptance rows. It is
not a template to be multiplied: there is no Cartesian product of (transport × resource ×
failure mode), because most such combinations are not distinct behaviours and testing them
would produce volume rather than evidence. Each row below exists because it exercises a
*causal* difference — a place where two implementations that look alike produce different
durable state.

**No row tests code that does not exist.** Every row's "existing authority" column names a
symbol present in this checkout today; its "proposed location" names what F03 would add.
A row with an empty "existing authority" would mean F03 is reinventing something, and none
is.

---

## 1. The matrix

| # | Requirement | Existing authority (present now) | Proposed location | Positive control | Negative control | Causal evidence | Expected durable state | Deferred qualification |
|---|---|---|---|---|---|---|---|---|
| **R01** | Six identities stay separate | `pump_simulation.resource_key:153`, `vent_contracts.vent_resource_key:124`, F01 `Command:186` | `f03_command_ledger` PK on `command_id` | one operation, two commands → two ledger rows, one `operation_id` | attempt to record two different `command_sha256` under one `command_id` | the two-command case is distinguishable only if `command_id ≠ operation_id` | 2 ledger rows, 1 operation id, 2 distinct shas | CP02 |
| **R02** | Window A and B independent | `VENT_WINDOW_IDS:60`, `state_version_for:3631` | ledger `resource_key` column | A `CONFIRMED`, B `UNKNOWN` coexist | a command for A must not appear in B's history | B's rows unchanged when A's state advances | A: `CONFIRMED`; B: `UNKNOWN`, own version | CP02 |
| **R03** | No windowless default | `validate_window:103` (strict), `vent_resource_key(None)` → legacy lane | `command_submit` gate | explicit `"a"` and `"b"` accepted | vent command with `window=None` **refused** | refusal is recorded; no legacy-lane row exists | 0 rows for the refused command | CP02 |
| **R04** | Expiry is binding | F01 `Command.expires_at:186` | dispatch + device re-check | dispatch before expiry succeeds | dispatch after expiry → `EXPIRED`, never `AUTHORIZED` | clock advance between authorize and dispatch changes outcome | `disposition='EXPIRED'`, outbox `ABANDONED` | CP02 |
| **R05** | Expired cannot become executable on reconnect | `f03_command_outbox.state` | reconcile-on-start | valid command reconnects → dispatched | expired command reconnects → abandoned before any dispatch | abandon-then-dispatch ordering is observable | outbox `ABANDONED`, no `SENT` row | CP02 |
| **R06** | Duplicate ACK is harmless | F01 `CommandAck:216` (`command_id`, `command_sha256`) | `f03_operation_inbox` PK | ACK applied once | same ACK twice → second discarded, state unchanged | state identical with 1 or 2 receipts | 1 inbox row, ledger `ACKNOWLEDGED` once | CP02 |
| **R07** | ACK ≠ completion | D03 §2.1 | ledger lifecycle | ACK → `ACKNOWLEDGED` | ACK alone never reaches `CONFIRMED` | state after ACK differs from state after result | `disposition='ACKNOWLEDGED'` | CP02 |
| **R08** | Offline ≠ stopped | `f02c_read` `physical_state='NOT_DETERMINED'` | ledger never infers | OFFLINE node → unknown resource state | OFFLINE must not write `STOPPED`/`CLOSED` | no ledger row asserts a physical state from absence | resource state `UNKNOWN` | CP02 |
| **R09** | Unknown position blocks unsafe op | `vent_simulation.assess_operation_safety:2618` | F03 surfaces the refusal | known-closed → windowed move authorized | `UNKNOWN` position → operation refused | refusal is domain-owned, ledger records it | 0 ledger rows; attempt row recorded | CP02 |
| **R10** | No duplicate irreversible effect | D04 §3 | outbox + device dedup on `command_id` | retry after crash-before-`SENT` | crash at boundary 4 → possibly-sent flagged | attempt count distinguishes 1 vs 2 sends | 2 attempt rows, 1 physical effect | CP02 |
| **R11** | Restart at each boundary | D05 §4 table | `reconcile_on_start` | clean restart → no orphans | kill at boundaries 1–8 → detectable, idempotent recovery | orphan detection finds exactly the injected orphan | boundary-specific expected rows | CP02 |
| **R12** | Conflicting command refused | F01 `operation_version:186` | ledger version compare | newer version supersedes older | same version, different sha → contradiction refused | ordering fact vs decision distinction | older `EXPIRED:SUPERSEDED`, contradiction recorded | CP02 |
| **R13** | Scope isolation | `iot_resource_binding` CHECK; F02-C `node_authority:153` | `command_submit` | same tenant, own plot → accepted | foreign tenant / other plot → refused | binding lookup refuses, not string compare | 0 rows for foreign scope | CP02 |
| **R14** | No simulation→physical authority | D06 §1 | no such path exists | simulation command recorded as simulation | no ledger row can authorize physical action | absence of any actuation symbol in the module | `synthetic` flag preserved | CP02 |
| **R15** | Broker outage is not stale accumulation | D05 §6 | outbox server-side | outage then reconnect → fresh only | expiry during outage → abandoned | reconnect burst contains no expired command | `ABANDONED` rows, no `SENT` | CP02 |

**15 rows.** Not 150. Each is a behaviour that differs causally between a correct and an
incorrect implementation, and each has a negative control that must fail on the incorrect
one — the same discipline applied to A01–A04 in Package A, where every control was measured
against the pre-correction code.

---

## 2. Rows deliberately **not** present, and why

Stating these is part of keeping the matrix finite and honest.

| Omitted | Why |
|---|---|
| (transport × resource) combinations | MQTT vs HTTP is an F04 concern; F03's ledger is transport-agnostic. Two transports are not two behaviours |
| every (state × event) pair | most pairs are unreachable; the reachable transitions are R04–R09 |
| pump and vent as separate matrices | the identities differ (D02), the *ledger mechanics* do not. R01–R15 apply to both, and R02/R03/R09 specialise the vent case where it genuinely differs |
| malformed-payload fuzzing | belongs to F01 validation, already accepted; F03 receives already-validated structures |
| performance / load | not an acceptance criterion in V4 §6.4, and inventing a throughput target would be inventing a production parameter |
| cross-database atomicity | **impossible by design** (D04 §2). A row for it would be a test that must never pass |
| "exactly once delivery" | **not claimed** (D05 §3). A row for it would be a test asserting something the design denies |

---

## 3. What each row must demonstrate when implemented

A row is not satisfied by "the test passes". Following the Package A standard, each must
record:

1. the **positive** control's expected durable state, read back from the database (not from
   the return value);
2. the **negative** control's expected refusal, and the absence of the forbidden row;
3. the **discrimination measurement** — the same test run against a deliberately incorrect
   implementation, showing it fails. A control that passes both ways proves nothing, as
   A04's first attempt demonstrated (Package A `07_DISCRIMINATION_RECORD.md`).

---

## 4. Dependencies between rows

Not all rows are independent, and pretending otherwise would misstate the schedule:

- **R10 depends on R04/R05** — you cannot show "no duplicate irreversible effect" without a
  working expiry and abandon-then-dispatch ordering.
- **R11 depends on R06** — restart recovery relies on idempotent ingest to be safe to repeat.
- **R09 depends on R08** — the unknown-position refusal is only reachable if `OFFLINE` was
  not laundered into a physical state.
- **R14 is a structural property**, verified by inspection of imports and by the absence of
  an actuation symbol — not by a behavioural test, because the correct behaviour is that no
  such path exists.

Everything else is independent and can be built in any order.
