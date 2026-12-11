# 04 — schema identities: exactly which module owns which version

`SCHEMA_VERSION = 9` belongs to **one** module and **one** store. It is not a global
application schema version. There are five distinct, independently versioned things.

## The five identities

| # | Constant | Module | Version | The store / object it governs |
|---|---|---|---|---|
| 1 | `SCHEMA_VERSION` | `iot/f03_contracts.py:53` | **9** | F03 command ledger, component `f03_command_ledger`, `LEDGER_CONTRACT='f03-command-ledger/1'` |
| 2 | `SCHEMA_VERSION` | `iot/f02c_schema.py:15` | **4** | F02-C measurement projection, prefix `f02c_`, component `f02c_projection` inside the managed simulation database |
| 3 | `VENT_SCHEMA_VERSION` | `services/persistence.py:79` | **2** | `GreenhouseStore` vent tables via `PRAGMA user_version` — the **domain** store |
| 4 | `VENT_SIMULATION_SCHEMA_VERSION` | `services/vent_simulation.py:67` | **1** | vent simulation operation payloads (recorded inside the payload, not a table version) |
| 5 | `TELEMETRY_SCHEMA_VERSION` | `iot/contracts.py:13` | `"1.0"` | telemetry wire contract |

## What was measured, not assumed

Opening a real A3 assignment store read-only:

```
/home/user/agrisence-a3/db-assignments/a3-e0edacae-0ptux0sv/state.sqlite3
  PRAGMA user_version           = 2                  <- identity #3 (GreenhouseStore/domain)
  iot_schema_meta               = (no such table)    <- identity #1 is NOT installed here
  f03_* tables                  = 0
```

That is the correct and expected state: the A3 **assignment** store is the domain store. The F03
ledger is a **separate** database with its own root and its own component row, opened through
`schema.admit_owned(...)` / `schema.open_existing(...)`, which is exactly why the F03 tests create
their own `ledger/` root under `tmp_path` and call `_owned_root_for(...)`.

**Consequence for F04:** F04 will touch **three** independently versioned stores if it persists
transport state — the domain store (user_version 2), the F03 ledger (9), and F02-C projection (4)
inside the managed database. A single "schema version" bump is therefore the wrong mental model;
each store is refused independently by its own opener.

## Every one of them refuses rather than migrates

| Store | Refusal site | Behaviour |
|---|---|---|
| F03 ledger | `iot/f03_schema.py:998` | `assignment schema_version … is not the current …` → raise |
| F02-C projection | `iot/f02c_schema.py:246` | `if meta != [('f02c_projection', SCHEMA_VERSION)]:` → raise |
| Domain vent | `services/persistence.py:258` | `if version >= VENT_SCHEMA_VERSION: return` — note: the domain store has an **additive migration** for `user_version 0/1 → 2` (documented as never rewriting existing rows), which is a deliberate, historical exception. Above-current versions are still refused. |

There is **no** migration routine in `iot/`. The F02-C and F03 openers refuse any mismatch.

## `F04_SCHEMA_POSTURE` — preserved verbatim

```
F04_SCHEMA_POSTURE = REFUSE_INCOMPATIBLE_SCHEMA_NO_AUTOMATIC_MIGRATION
```

Justified by the measured behaviour of identities #1 and #2 (both refuse), and preserved unchanged
in R1. The domain store's historical additive `0/1 → 2` migration is a pre-existing property of
that store, not a licence for F04 to add migrations. F04 must not introduce a migration path for
any `f04_*` object; it must refuse and require re-provisioning.

## Correction to an EP-01 implication

`iot/f03_contracts.py` records the version history in comments (`1 → 2` for the A01 reservation,
`4` for C01). Reading that comment chain, EP-01 recorded "SCHEMA 8 → 9 at the historical candidate
closeout". The constant is 9 and the comment chain documents 1, 2 and 4; intermediate values 3, 5–8
are not individually annotated at the constant. The **measured fact** is: the constant is 9 at the
tested candidate and at HEAD, and the opener requires an exact match. The comment does not
reconstruct every bump, and this document does not claim it does.
