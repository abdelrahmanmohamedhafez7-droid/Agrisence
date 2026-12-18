# GC-S17-R2 — bounded acceptance correction (additive to `s17-r1/`)

Central accepted S17-R1's G01 writer exclusion, cross-process revocation controls, live F03
revalidation, stale-grant refusal and the 669-case campaign. This round is the bounded
correction Central named; it does **not** reopen the ordering implementation, add a lane,
merge, deploy or actuate anything.

Everything in `s17-r1/` is conserved byte-for-byte. This directory is additive: `git diff
--name-status 0574bfcc <publication>` lists only files under `s17-r2/`.

| field | value |
| --- | --- |
| branch | `arena/92fe256e-agrisence` |
| base (R1 publication) | `0574bfcc67dd1e13f17c86ed4f537f8bade0d1d7` / tree `2df8c8cc98d319fdc5deb9c7a3dfa3a5db814c59` |
| **frozen + tested HEAD** | `44640ff85e0bc056764ad824712cacbff02ff769` |
| **frozen + tested TREE** | `c12f078d4ff6158ed95a7d05b4ba04ed63c5f18f` |
| published HEAD / TREE | recorded in `PUBLICATION_RECEIPT.md` (evidence-only commit on top of the frozen candidate) |
| runtime | `/home/user/p1s17-runtime/venv/bin/python` — fingerprint `2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860`, 73,340 entries (unchanged, before == after) |
| broker | `/home/user/p1s17-broker` — `6a11eb95e7608c483f7dcb0cbec56bace32438074efbee982d179ca2c7e16449` |

## 1. F03 authority resolution ⇔ admitted assignment

**The gap.** `f04_supervised_gateway.run` is handed an *admitted* F03 holder, but
`device_authority.live_authority` resolved its database through
`AGRISENCE_DEVICE_AUTHORITY_DB`. Two independently valid ledgers could therefore exist: the
one the operational lease protects, and whichever one the environment named. A gate that
authorized against the wrong file would be authorizing against an authority nobody holds, and
the boundary's revalidation would *agree* with it — both read the same wrong file.

**The correction.** `services/g01/device_authority.py:bind_admitted_ledger(holder)` is the
first statement of the operational entry (`iot/f04_supervised_gateway.py:run`). In order:

1. the argument must be an **admitted, open** holder (`conn` + `assignment` present, not
   `_closed`) — a bare `LedgerAssignment` is refused;
2. `assignment.environment` must be `broker`;
3. the path is **derived**: `realpath(assignment.root / f03_schema.LEDGER_FILENAME)`, and the
   file must exist;
4. the derivation is **proven** against the admitted connection itself:
   `PRAGMA database_list` on `holder.conn` must name exactly that file — a handle whose
   assignment claims a ledger its connection is not open on is refused;
5. a **configured** `AGRISENCE_DEVICE_AUTHORITY_DB` must be that same file, otherwise
   `DeviceAuthorityRefused` — *before* readiness and before any protected effect, and the
   environment is **not** silently repinned;
6. an **unconfigured** resolution is bound to the admitted ledger rather than left to a
   default path (a derivation, not a bypass: it is strictly narrower than the previous
   default resolution);
7. the verified path is pinned into the environment and returned, so the gate, the boundary's
   live revalidation (`_bound_live_authority(node_id, db_path=admitted_ledger)`) and every
   later read in the process resolve the same file for the gateway's lifetime.

No second registry, issuer or scheduler is introduced: the path comes from the accepted F03
assignment and the proof from the accepted holder's own connection.

**Identity correspondence, operationally.** The child's status stream reaches
`CONTAINMENT_ESTABLISHED → F03_ADMITTED → GATEWAY_INITIALIZED → BROKER_SUBSCRIPTIONS_READY`
unchanged (adding a status here is refused by the supervisor, which is why the binding is
reported through the returned path and the controls, not through a new event).

## 2. Wrong-ledger control (two independently valid ledgers)

`tests/test_f03_admitted_ledger_binding.py` — **7 controls**, each over two real, admitted,
authority-bearing F03 ledgers (`ledger-first`, `ledger-second`):

| control | expectation |
| --- | --- |
| bound path is the lease's ledger | `bind_admitted_ledger` returns the admitted realpath and pins it; `live_authority(NODE, db_path=bound)` resolves |
| **wrong configured ledger** | both files valid, env names the other one ⇒ `DeviceAuthorityRefused`, environment unchanged (no silent repin) |
| unconfigured | derives from the lease, `_db_path()` becomes the admitted ledger, live authority resolves |
| bare assignment | refused — "requires an ADMITTED F03 holder" |
| closed handle | refused — "protects no ledger" |
| forged assignment (claim moved to the other ledger) | refused by the `PRAGMA database_list` proof |
| non-broker assignment | refused |

`tests/g01/test_operational_gateway_g01.py::test_a_configured_ledger_that_is_not_the_admitted_one_is_refused_before_readiness`
is the **operational** control, with a real broker and the real supervised child:

* wrong ledger configured ⇒ status stream stops at `('CONTAINMENT_ESTABLISHED',
  'F03_ADMITTED')`, no `GATEWAY_INITIALIZED`, no `BROKER_SUBSCRIPTIONS_READY`, child exits
  non-zero (`DeviceAuthorityRefused` naming both full paths);
* the same entry with the admitted ledger ⇒ readiness, one published frame, one durable
  observation, `attempts == {event_id}` — so the refused child left no effect behind.

(The parent deliberately does not read the F02 store between the two children: an F02 read
leaves WAL sidecars and the next admission refuses a non-quiescent snapshot. That is the
store's own rule, so "no effect" is established from the durable rows of the run that did
deliver.)

## 3. A6: the ordering guard's open is inside the observed population

**The gap.** `binding_ordering_guard` took allocation admission and then called
`sqlite3.connect` directly, so `g01-admission-ordering` — the connection held across the F02
commit — was outside the population the A6 campaign reconciled, and the campaign still
passed.

**The correction.** The guard opens through the accepted `ManagedSqliteOpener`:

```
with ledger.managed_connection(path, operation_id="g01-admission-ordering",
                               isolation_level=None, commit_on_success=False) as connection:
```

Admission is the opener's own (shared, cross-process, held for the whole connection lifetime,
released only after the connection closes); `BEGIN IMMEDIATE` and `PRAGMA busy_timeout`
(bounded acquisition) are unchanged; a failed acquisition is still `DeviceAuthorityRefused`;
`ROLLBACK` stays in `finally`; there is no guard-side commit and no guard-side durable
mutation.

`services/g01/a6_integration.py` adds `ORDERING_GUARD_PLAN` (1 operation, 1 root, 0 children),
`ORDERING_GUARD_CAMPAIGN` and `run_ordering_guard_campaign()`, which declares the operation,
holds the **real** guard once with the injected opener, then reconciles.

Measured (`tests/g01/test_a6_integration.py`, **2 additive controls**, 15 in the file total):

| run | declared | observed | roots | children | failures | verdict |
| --- | --- | --- | --- | --- | --- | --- |
| admitted | 1 op | 1 (`g01-admission-ordering`, `opened`, `parent`) | 1 | 0 | 0 (attestations 1) | ok |
| refused (maintenance interval held by another thread) | 1 op | 1 (`failed`, `G01PolicyError`) | 1 | 0 | 1 | **not ok** |
| after the interval | 1 op | 1 (`opened`) | 1 | 0 | 0 | ok |

A refused open is accounted as a **failed** open, not an absent one: `refused_opens ==
[("g01-admission-ordering", "G01PolicyError", "failed")]` and the verdict errors are
`authoritative_open_failure` + `stage_failure` (detail: `maintenance_in_progress`).

**Additive proof.** `PLAN` (11 ops / 9 roots / 2 children) and `DEVICE_READ_PLAN` (3) are
unchanged, and `ORDERING_GUARD_PLAN` is disjoint from `PLAN`. No probe connection is used and
no historical evidence was modified.

## 4. Native campaign (frozen candidate `44640ff8` / `c12f078d`)

`run_campaign.sh` — one pass, environment identical to S17/S17-R1; the only selection
difference from R1 is additive (lane A also runs the new F03 binding controls). No lane was
narrowed.

| lane | selection | JUnit | tests | result |
| --- | --- | --- | --- | --- |
| A — G01 | `tests/g01` + `tests/test_f03_admitted_ledger_binding.py` | `junit-g01-native.xml` | **380** | PASS |
| B — F02 (ordering + authorization + affected) | 12 modules | `junit-f02-native.xml` | **231** | PASS |
| C — F04 gateway / connected authority / supervised / D50 / D52 | 5 modules | `junit-f04-native.xml` | **41** | PASS |
| D — B07 matrix | `tests/test_f03_b07_matrix.py` | `junit-b07-native.xml` | **17** | PASS |
| E — A06 identity | `test_A06_runtime_identity_is_the_qualified_one` + `tests/test_f04_d40_a06_binding.py` | `junit-a06-native.xml` | **10** | PASS |
| **total** | | | **679** | **0 failures, 0 errors** |

Targeted controls first (`tests/test_f03_admitted_ledger_binding.py`,
`tests/g01/test_a6_integration.py`, `tests/test_f02_g01_ordering.py`,
`tests/test_f02_g01_authorization.py`, `tests/g01/test_operational_gateway_g01.py`):
**58 passed in 76.18 s**.

An earlier draft of the correction refused an *unconfigured* resolution. That draft failed 14
of the 41 lane-C cases (D44/D50/D52 start the supervised entry without naming a ledger, which
R1 tolerated because the live reader only ran per delivery). It was corrected — unconfigured
now derives from the lease — and lane C is green at the frozen identity. Recorded here so the
correction is visible rather than presented as if it had never happened.

## 5. Runtime fingerprint

`fingerprint-before.json` == `fingerprint-after.json` (byte-identical):

```
entries       73340
fingerprint   2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860
broker_sha    6a11eb95e7608c483f7dcb0cbec56bace32438074efbee982d179ca2c7e16449
plugin_sha    9d3508b7ceab90cf8141f7c44545de1b3c00f807a7582c99a498c4e20b8cf316
paho_sha      5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a
```

The qualified runtime of p1s17 was reused because its identity matched; nothing was rebuilt
and no dependency was installed.

## 6. Residual disposition (final, bounded)

| residual | disposition |
| --- | --- |
| `F03_WRITE_EXCLUSION_IN_NON_GATEWAY_CONSUMERS` | **CLOSED — BOUNDED, NOT OPERATIONAL.** Classified against real call sites, not against a hope: the only supported *operational* writer of the F03 ledger is the supervised entry itself (`iot/f04_gateway_supervision.py:admit_owned` → `f04_supervised_gateway.run`, now bound) and `iot/f03_schema.py` (definitions). Everything else referencing F03 provisioning is (a) the F03 lane's own machinery (`f03_authority`, `f03_ledger`, `f03_connected`, `f03_inbox/outbox`), (b) the bounded synthetic subject builder `scripts/parallel/p5_storage_auth/cp03_subjects.py` (`PROPOSED_BOUNDED_CANDIDATE`, disposable `/tmp` roots, no owner/application/credential path), (c) four frozen reproduction scripts under `docs/M3/.../evidence/`, (d) tests. No supported effecting consumer remains outside the binding. |
| `IN_INTERVAL_MUTATION_REFUSED_NOT_QUEUED` | **BOUNDED BY DESIGN.** Stores open with `timeout=0`; an operation inside a maintenance interval is refused (`maintenance_in_progress`), never queued. R2 adds no queue: the guard's refusal is now *observed* (`authoritative_open_failure`) instead of silent. |
| `MEMBERSHIP-R3_SELF_SERVICE_JUSTIFIED_EXCLUSION` | **UNCHANGED, OUT OF SCOPE.** Membership self-service remains a justified exclusion; R2 adds no membership authority. |

## 7. What is *not* claimed

No merge, no force push, no deployment, no physical actuation, no new parallel lane, no
reopening of R1's accepted facts. `main`, `parallel/central-integration`,
`parallel/p1-runtime-recovery` and `arena/803721a2-agrisence` are untouched; the misspelled
`arena/92fe256e-agrisense` does not exist and is never confused with this branch. Central's
final acceptance is the boundary this round stops at.
