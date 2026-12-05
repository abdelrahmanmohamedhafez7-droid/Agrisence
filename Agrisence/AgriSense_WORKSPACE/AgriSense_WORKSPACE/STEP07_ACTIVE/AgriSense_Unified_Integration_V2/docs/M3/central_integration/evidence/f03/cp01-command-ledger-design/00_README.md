# F03 CP01 — Command ledger design (design only)

**Checkpoint:** `F03_CP01_DESIGN_PREPARATION`
**Authorization:** `F03_CP01_DESIGN_PREPARATION=AUTHORIZED`; `F03_IMPLEMENTATION=NOT_AUTHORIZED`
**Controlling milestone:** V4 §6.4 (F03 — command ledger and transactional outbox)
**Executable F03 source in this package:** **0 files**

---

## Contents

| Doc | Subject |
|---|---|
| `D01_DOMAIN_INVENTORY.md` | what exists (with file:line + symbol), and what is genuinely missing |
| `D02_IDENTITY_SEPARATION.md` | the six identities, and the exact resource keys |
| `D03_LIFECYCLE_VS_PHYSICAL_TRUTH.md` | DESIRED…CONFIRMED vs physical reality |
| `D04_LEDGER_INBOX_OUTBOX.md` | smallest durable structure, host recommendation, no cross-DB atomicity |
| `D05_REPLAY_EXPIRY_RECOVERY.md` | expiry binding, replay kinds, restart at each boundary |
| `D06_AUTHORIZATION_BOUNDARY.md` | simulation-only, trusted caller, G01 owns public auth |
| `D07_ACCEPTANCE_MATRIX.md` | 15 finite causal acceptance rows |
| `D08_DECISION_TABLE.md` | 5 genuinely unresolved decisions |

---

## The design in six sentences

F03 owns a durable record of **commands** — what was authorized, for which device and
resource, until when, and what happened — and it reuses the accepted pump and dual-window
vent state machines rather than copying them. Resource identity is the accepted
`v1:["farm","plot"]` / `vent_v1:["farm","plot","a"|"b"]`, with **no windowless default**.
Acknowledgement is receipt, never completion; `OFFLINE` is our blindness, never the
machine's state; window A and window B are independent. Expiry is binding, so an expired
command can never become executable on reconnect. There is **no cross-database atomicity**
and **no exactly-once claim**: at-least-once delivery, idempotent processing,
possibly-never physical resolution. F03 authenticates nothing — G01 owns public
authentication, and F03 may only be called by an already-authorized trusted caller with a
resolved scope.

---

## Why this package is design only

Central's decision is explicit: `F03_IMPLEMENTATION=NOT_AUTHORIZED`. This package therefore
contains no table, no function, no migration and no test. Every proposal is marked
`PROPOSED`; every existing symbol is cited by file and line so the two cannot be confused.

The value of the package is that CP02 can start without design ambiguity: the identities are
fixed by accepted code, the lifecycle is stated against the domain's own vocabularies, the
finite acceptance matrix names causal rather than combinatorial coverage, and the five open
decisions are the only ones that need answering.

---

## Relationship to Package A (F02-C R4)

Independent. Package A changed `iot/f02c_*.py` and its tests; this package changes only
documentation. No source file is shared between them and the two commits are published
separately, per Central's instruction to keep the F03 design-only commit distinct from the
F02-C executable corrections.

One deliberate connection: D04 and D05 adopt the *lesson* of Package A's A02/A04
corrections — record the exact originating observation rather than match on a timestamp, and
make identity binding durable rather than process-local. Those are stated as requirements on
F03's own tables, not inherited by import.
