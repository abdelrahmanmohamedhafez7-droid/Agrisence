# P5 — G01 storage, identity, authorization, data isolation (CP01 packet)

Start here: **`STATUS.md`**.

| Document | Purpose |
|---|---|
| `STATUS.md` / `STATUS.json` | Current checkpoint state, results roll-up, flags, next action |
| `GOVERNING_SOURCE_INVENTORY.md` | P1–P4, A6 (17 gap IDs, `A6_INT_01`), Central integration, G01/G02 conditions, P4 identity, P2 proposals |
| `SOURCE_INVENTORY.md` | Backend storage/identity/session/API source map with verified facts |
| `REQUIREMENT_MATRIX.json` / `.csv` | P5-T01..T12 with status labels and evidence mapping |
| `INTERFACE_REGISTER.md` | `p5-interface-register/0.1.0-draft` for P6/P7/G02 (lane-reviewed draft only) |
| `P2_DISCREPANCY_REGISTER.md` | 12 P2 DTO-vs-backend discrepancies |
| `PATH_ALLOWLIST.md` | Write fence + allowlist validation |
| `PATCH_PROPOSALS.md` | Unapplied shared-change proposals only |
| `HANDOFF_MANIFEST.json` | File manifest (self-hash excluded) + leaf proof + hashes |
| `CHANGELOG.md` | Executable + docs commits, results, limitations |
| `RECOVERY.md` | How to reproduce CP01 in a disposable environment |
| `evidence/CP01/` | Raw evidence: entry verification, runtime, pins, refs, collection, junit, runner JSON, causal, sanitized outputs, environment, scope, clean-tree |

**Harness code:** `scripts/parallel/p5_storage_auth/` · **Tests:** `tests/parallel/p5_storage_auth/`.

**Scope:** bounded, synthetic-only verification of existing accepted F02/F03 primitives.
No production authn/authz/identity store/migration, no G01 integrated acceptance, no Central approval.
