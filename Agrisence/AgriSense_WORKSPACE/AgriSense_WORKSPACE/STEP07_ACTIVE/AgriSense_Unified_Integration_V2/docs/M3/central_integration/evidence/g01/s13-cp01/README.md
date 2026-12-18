# GC-S13 CP01 — D02 cross-process exclusion + D01 representation semantics

Branch `arena/92fe256e-agrisense`, base `c43d401e0a6650c929506e6ffb3ee91b76c9ea7a`
(tree `eda5b6d7c2ddf5f7c89fb3cf15483944c214c22c`). Execution ref only; no protected
ref advanced, no merge, no deployment, no physical enablement.

These are **host** results (separate host environment, interpreter 3.11.2). Native
qualification for this checkpoint is not claimed here; it is produced in CP04 with the
qualified 3.12.12 runtime, whose survival was re-confirmed at entry
(`RUNTIME_FINGERPRINT_BEFORE=53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35`,
73,340 entries).

## D02 — one allocation identity, kernel admission for the whole operation

Central's three escapes (`CROSS_PROCESS_PREEXISTING_WRITE=COMMITTED`,
`LOCAL_DRAIN_COUNT=0`, `NESTED_PREEXISTING_WRITE=COMMITTED`, `NESTED_COUNT=1`) shared one
cause: the exclusion was process-local bookkeeping, and normal admission ran a check
*before* `connect` rather than holding anything for the operation's lifetime.

Mechanism (no second storage authority; the allocation tree is unchanged apart from
`.g01-migration/admission.gate`):

| concern | implementation |
| --- | --- |
| identity | `storage_adoption.allocation_identity()` — nearest ancestor carrying `.g01-migration`, else the registered allocation, else the directory; used by admission *and* by `maintenance_owner_of` |
| exclusion | one `flock` gate per allocation (`MAINTENANCE_DIR/admission.gate`); every authoritative operation holds `LOCK_SH` on its own open file description for the whole connection/operation lifetime |
| drain | maintenance takes `LOCK_EX` (non-blocking, polled until `drain_timeout_s`); granted only when no reader exists in any process → `operations_in_flight` otherwise |
| never creates state on the read side | a gate exists only for a real allocation (`_is_allocation`); a produced backup artifact or an absent root is never polluted with `.g01-migration` |
| crash safety | the kernel drops the lock when a holder dies; the durable `.g01-migration/maintenance.lock` claim still governs *who* may reclaim (`dead_holder_requires_recovery` unless the verified recovery path) |
| fail closed | unreadable ownership state refuses both normal admission and new maintenance; a record written by a historical build (`pid`/`caller`/`at_utc`) is a KNOWN older claim, not corruption |

Wiring: `sqlite_open_reconciliation` managed opener enters `admission()` through an
`ExitStack` held until after `connection.close()`; `iot/f03_schema.admit_owned` enters
the same boundary before `ownership_lock`, so a nested F03 ledger lives in the
allocation's admission domain instead of a rival one (`except ImportError: pass` remains
forbidden — a missing boundary is an `F03SchemaError`).

Causal controls (real independent processes/threads, no mocks of the primitive):

* pre-opened authoritative connection in another process → the lease is never granted
  and the interval stays empty;
* nested F03 ledger in the same domain → counted and drained by the same lease;
* genuine race (openers racing a lease) → `opens_inside_window == []`;
* success / refusal / after → a lease holder blocks others, releases, others proceed;
* crash → `SIGKILL`ed holder leaves no lock; a killed lease yields
  `dead_holder_requires_recovery` and is reclaimable only via `RECOVERY_TOKEN`;
* malformed ownership state → refused in both directions (normal, maintenance, F03),
  and a historical-shape record is honoured with its declared format.

## D01 — representation-aware verification (no second serializer)

Semantics were established from the pinned historical sources in disposable worktrees
(`/home/user/s13-hist-s10` @ `ac5c943c`, `/home/user/s13-hist-s11` @ `4bbed4b2`) and the
artifacts were generated **by that historical code**, never by the current one:

| era | journal | digest representation |
| --- | --- | --- |
| S10 | `g01-migration-journal-v2` (4 domains) | `g01-canonical-v0` |
| S11 | `g01-migration-journal-v3` (4 domains) | `g01-canonical-v1` |

`services/g01/backup_adapter.py` exposes these as **verification-only** representations
(`legacy_digest_v0`, `canonical_state_v1`, `canonical_digest_v1`, `digest_for`,
`digest_for_path`, `UnknownRepresentation`); the current serializer is untouched.
`storage_adoption.journal_representation()` maps journal schema → representation and the
recovery outcome carries `digest_representation` + `legacy_digest`.

`allocation_backup` now resolves a manifest's representation instead of assuming the
current algorithm (the manifest schema stayed `v1` while the digest changed):

* new manifests declare `digest_representation` (their real one);
* a manifest that declares nothing is **resolved** against the known representations and
  reported as `resolved-from-artifacts` (or `ambiguous-but-consistent:…`);
* an unknown declaration, a declaration that does not match the artifacts, or a manifest
  matching no known representation is refused (`AllocationBackupRefused`);
* integrity, FK, schema and membership checks are unchanged; the restore still refuses to
  activate anything and preserves the original bytes.

### Genuine-artifact verification (executed, not manufactured)

`historical-artifacts/GENERATION.json` — the pinned eras' own code produced the
artifacts; `historical-artifacts/VERIFICATION.json` — the **current** code consumed them:

| artifact | journal/manifest sha256 | representation | verdict |
| --- | --- | --- | --- |
| S10 journal v2 | `066ee3dd396205bba0cc4cf059616588b155340aecf7e46c8f1b5b1de7c1bb71` | `g01-canonical-v0` | recovered, 4 domains, journal consumed, archived bytes identical |
| S11 journal v3 | `0c5ef010057eaa87ec65afc8e6472b7f75718ff6ddc507fde2cee46651290150` | `g01-canonical-v1` | recovered, 4 domains, journal consumed, archived bytes identical |
| S10 backup | `707d3a6d298bc2fdf548de2ef91749be9d8a6fc32e37b33e461fac386baa582f` | `g01-canonical-v0` (resolved) | `integrity_ok=true`, 4 domains, `authority_activated=false` |
| S11 backup | `a529fdce67c0c4e2d79a266c9b102e53f3e651291771a6e64b2c092d68699551` | `g01-canonical-v1` (resolved) | `integrity_ok=true`, 4 domains, `authority_activated=false` |

The archived `s10-journal.json`, `s11-journal.json`, `s10-allocation-manifest.json`,
`s11-allocation-manifest.json` are the original text bytes; databases are deliberately
not committed (binaries are prohibited), so the end-to-end restore is executed and its
result recorded rather than re-run from the repository.

Negative controls in `tests/g01/test_historical_representation.py` (6 passed): a manifest
labelled `g01-canonical-v0` whose digests are current is refused
(`does not match its declared representation`); an unknown declaration is refused; a
manifest matching no representation is refused; v0/v1/current digests of the same state
are distinct, so resolution cannot be a coincidence.

## Host population

`junit-g01-host.xml`: `tests/g01/` → **310 passed** (1 warning: the unhandled-thread
warning from the deliberately malformed-record control). New/updated controls:
`test_cross_process_exclusion.py` (7), `test_maintenance_exclusion.py` (22),
`test_historical_representation.py` (6). Both collection orders produce the same result;
no nonpass is hidden or relabelled.

## Status

`D02_MECHANISM=IMPLEMENTED_HOST_TESTED`, `D01_MECHANISM=IMPLEMENTED_HOST_TESTED`
(native confirmation in CP04). `G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW`,
`TERM1_ACCEPTED=FALSE`, `GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`,
`PHYSICAL_ENABLEMENT=FALSE`.
