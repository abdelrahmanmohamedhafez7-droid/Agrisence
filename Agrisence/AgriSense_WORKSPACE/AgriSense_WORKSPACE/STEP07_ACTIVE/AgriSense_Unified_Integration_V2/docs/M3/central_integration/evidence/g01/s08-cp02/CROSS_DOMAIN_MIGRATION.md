# S08-CP02 — cross-domain migration, backup and isolated restore

## Correction to my own earlier reporting

S06/S07 reported `G01_NONEMPTY_CROSS_DOMAIN_MIGRATION=NOT_IMPLEMENTED`. That was
wrong about this adapter: `services/g01/storage_adoption.py` already carried the
P5-imported primitives (identify, versioned forward migration with a mandatory
conservation gate, WAL-consistent backup with manifest verification, isolated
restore, activation refusal) and 14 host tests. What was genuinely missing was the
**coordinated multi-domain** step and a device-trust population.

## Allocation gate (before any schema write)

`allocation_files(root)` refuses: a non-directory, a symlink, a path that is not
inside a private disposable allocation, and any file that is itself a symlink.
`assert_disposable_subject` remains the single-subject gate. An arbitrary
configured database is never a subject (control:
`test_allocation_gate_refuses_a_configured_database`).

## Coordinated migration

`migrate_allocation(root)` migrates each authoritative domain in **its own version
domain**:

| domain | primitive | version |
|---|---|---|
| `app_state.sqlite3` | P5-imported `cp03_migration.migrate` (conservation-gated) | P5 domain |
| `authority.sqlite3` | G01 additive schema | `user_version` 6 |

Neither domain writes the other's `user_version`, and neither file is merged into
the other. A failure in any domain restores every file from pre-migration copies,
so a partial cross-domain result cannot survive.

## Actual result (`tests/g01/test_cross_domain_migration.py`, 7 controls, all pass)

Population is nonempty and real: a representative greenhouse store (irrigation,
pump and ventilation history, scope identities), an F02 registry with node and
credential, a live F03 authority record, a G01 Owner and a granted device binding.

| requirement | result |
|---|---|
| cross-domain migration preserves both domains | PASS (authority stays v6, identity rows unchanged, `g01_device_bindings`=1, every app row ≥ before) |
| failure restores every file | PASS (both file digests identical after `fail_at="after_version_stamp"`) |
| idempotent + restart | PASS (second migration leaves identical logical state) |
| device trust and revocation survive | PASS (binding id and F03 revision unchanged across the migration) |
| WAL backup + isolated restore | PASS (integrity ok, FK clean, `authority_activated=False`) |
| restored authority activation | always refused (`AuthorityActivationRefused`) |
| configured database refused | PASS |

## Still not qualified

Native A6_INT_01/A5_R1_Q02 at the integrated boundary, and the *integrated* backup
of the authority domain through the same restore pipeline as the app domain (the
accepted backup primitive currently admits a source that lives directly under the
OS temp root). That is the precise remaining gap, not a claim of closure.
