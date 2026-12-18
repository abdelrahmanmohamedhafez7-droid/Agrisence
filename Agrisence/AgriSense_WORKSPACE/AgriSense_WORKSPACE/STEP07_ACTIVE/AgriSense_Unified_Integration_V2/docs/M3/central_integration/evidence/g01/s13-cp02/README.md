# GC-S13 CP02 — A6 real open coverage + A5_R1_Q02 applicability

Host results (interpreter 3.11.2). Native confirmation is CP04's job; nothing here is
native evidence. `G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW`.

## A6_INT_01 — the S12 partial is now closed on its own terms

S12's defect, stated exactly: the campaign's opens were around the operations rather than
the opens performing them (the snapshot destination was created by a raw
`sqlite3.connect` and then re-opened through the reconciler), and interrupted recovery was
not in the population at all.

| family | S13 status | what the observed open IS |
| --- | --- | --- |
| `g01-identity-ownership` | unchanged | the G01 authority open that runs the ownership query |
| `device-authority-lookup` | unchanged | the F03 ledger open that runs `iot.f03_connected.current_authority` |
| `device-ownership-lookup` | unchanged | the authority open that runs the binding query |
| `migration-inventory` / `migration-verification` | unchanged | the application-store open that runs P5 `describe` / the single canonical serializer |
| `snapshot-source` | unchanged | the live store open that performs `source.backup(...)` |
| `snapshot-destination` | **fixed** | the managed child open that *performs* the online copy (raw `sqlite3.connect` removed) |
| `backup-source` / `backup-destination` | unchanged | the store open and the produced-artifact open |
| `restore-destination` | unchanged | the restored domain opened from the verified backup |
| `interrupted-recovery-verify` | **new** | a real child process is killed after the first domain commits (`os._exit(17)`, genuine journal left behind); recovery restores from it and verifies the committed domain **on the recovery connection that restored it** (`recover_interrupted_migration(observer=...)`) |

Declared before it runs: `PLAN` (11 operation identities), `ROOT_COUNT=9`,
`CHILD_COUNT=2`; the recovery operation is exactly one ROOT observation (the journal's
first domain, the state whose migration had committed), so the population is exact and
not assembled from whatever happened. Expected roots/children were raised *because* the
lifecycle grew, not to fit an observation.

Causal negatives (all fail the verdict, none hidden):

* corrupt mandatory domain → the family records the real error and dependent operations
  are named in `population_loss`;
* a planned operation that never opens → `population_loss` names it;
* a child that exits 0 instead of dying → the campaign refuses ("did not leave a real
  journal to recover: exit 0"), so a fabricated interruption cannot pass;
* a malformed ownership claim → every open is refused, `verdict_ok=false`.

`A06 success ≠ A6_INT_01 closure`: the campaign reports its own gaps (`GAPS`), and the
backup/restore *writers* remain file-level operations, so only the source and the produced
artifacts are observed. That limitation is stated, not papered over.

## A5_R1_Q02 — exact requirement, exact call path, bounded disposition

Requirement (authority map §5.4, unchanged): the reusable worker wrapper must be
fail-closed before it is reused; its reuse question ("is the adopted source the one that
ran?") was answered yes, and the **lane's acceptance** is Central's, `PENDING`.

Call-path evidence (`A5_CALLPATH.txt`, executed in this checkpoint):

* accepted wrapper `scripts/f02_b3_2_runtime/parallel_a3/a3_run.py`, sha256
  `204501756b89bb18e7dd933a3877639ef8412d8232c9ad242e22343680fd3a1b`;
* the only in-tree importer is `scripts/f02_b3_2_runtime/parallel_a3/a3_f04_probe.py`
  (an F04 diagnostic probe);
* **no** `services/g01`, `iot`, or `tests/g01` module imports or invokes it.

Disposition: `A5_R1_Q02_ACCEPTED_WRAPPER_REUSE_IN_G01 = NOT_APPLICABLE` — with the exact
requirement above, the executed call-path evidence, and this bounded rationale: the G01
lane spawns no worker through that wrapper, so no reuse obligation attaches to it, and
nothing in this checkpoint modifies, re-derives or claims the wrapper's lane acceptance.

The G01 lane **does** gain one child-process boundary in this checkpoint (the deliberate
crash that creates a real journal). It is not a reuse of the A5 wrapper and no wrapper
predicate is claimed from it, but the applicable containment controls were implemented
for it directly:

| predicate | control |
| --- | --- |
| pre-spawn refusal | the campaign refuses unless the child returns 17 *and* leaves a journal; no shell, `-B`, `PYTHONDONTWRITEBYTECODE=1`, cwd = repository root |
| process containment | disposable, privately adopted allocation copy; the child holds no campaign authority and its own opens are **not** counted in the campaign population |
| post-execution isolation | the child cannot mutate the live allocation: it only ever sees the copy inside the campaign scratch, which is removed afterwards |
| failure propagation | exit code, journal presence and the recovery outcome are all asserted; a normal exit is a failure |
| nonzero exit / interrupted execution | exit 17 is required, so a fabricated interruption fails |
| protected-mutation prevention | the child runs against a copy; the campaign's own domains are unchanged (asserted by the backup family's manifest and the restore's `integrity_ok`) |
| evidence accounting | exact namespace (`S13`), observations only from the campaign ledger, no probe connections |

## Host population

`tests/g01/` → **319 passed** in both collection orders (this checkpoint's own run;
`junit` is refreshed in CP04 with the native run). `test_a6_integration.py` is now 10
controls. No nonpass is hidden or relabelled.

## Status

`A6_INT_01=IMPLEMENTED_HOST_TESTED_PENDING_NATIVE`, `A5_R1_Q02=NOT_APPLICABLE_G01_NO_WRAPPER_CONSUMER`
(with the executed call-path evidence above; the lane's own acceptance remains
`PENDING_CENTRAL`), `A06_FINAL_RESULT=PENDING (CP04)`.
