# CP01-R2 — §15 qualified verification packet

**CHECKPOINT** `F02_B4_CP01_R2_QUALIFIED_VERIFICATION`
**STATUS** `READY_FOR_CENTRAL_B4_R2_REVIEW`
**EXECUTABLE CANDIDATE** `bc6c09fed1e5ca96c0bbdbb25f807820fcadf7b0` (tree `cdeafe6a2781c5843cf849c1fddbfbc5dc73e826`)
**PUBLICATION HEAD** `dfecba092fef5676914ee92af5dc0b102b64a119` (tree `ffc75c38c38ccbff26f709d3cf2db88f899ce5a4`) — 4 commits on top of the entry, all evidence-only relative to `bc6c09f` except the manifest
**ENTRY / PREVIOUS PUBLICATION** `fb5d53bbca472a9d7c44a8e73caae5f4a4b2e54b`
**B4 FINAL ACCEPTANCE** withheld — Central's call.
**`F02_C_AUTHORIZATION`** NOT_GRANTED. B4/S4/S5 not restarted.

---

## 1. The five corrections

### C01 — actual immutable request boundary — CLOSED

Central's finding was correct and is accepted without argument: a plain
`__slots__` attribute is reassignable, the previous carrier was not immutable in
fact, and the queue retained the caller's object.

| Requirement | How it is met |
|---|---|
| exact immutable bounded bytes at submission | `IngressBytes.seal()` yields an executor-owned `_SealedIngressFrame` |
| no caller payload replacement after validation | rebinding raises `ProvisioningError`; digest re-verified on every read |
| executor-owned snapshot | the frame copies the bytes; the caller cannot alias it |
| exact principal type / stable context | unchanged from the accepted API |
| 65536-byte cap | enforced at construction and re-enforced at seal |
| no unrestricted bytes channel | only bytes/bytearray/memoryview accepted; str/None/int refused |
| no generic SQL/callback/caller-selected dispatch | dispatch accepts only the sealed type |
| queue/cancellation/shutdown/lease semantics | unchanged, covered by retained tests |
| public executor APIs preserved | `submit_ingest`, `IngressBytes(...)`, handles unchanged |

Deterministic barrier controls, no sleep races:

| Control | Establishes |
|---|---|
| `test_sealed_snapshot_refuses_reassignment` | rebinding raises; payload unchanged |
| `test_sealed_snapshot_detects_tampering_despite_no_setter` | even `object.__setattr__` is caught by digest verification |
| `test_sealed_snapshot_owns_its_storage` | caller cannot alias executed storage |
| `test_carrier_replacement_cannot_bypass_size_or_type_boundary` | oversize/wrong type cannot be smuggled via a rebound carrier |
| `test_queued_payload_is_conserved_across_owner_thread_hold` | persisted raw bytes == originally submitted bytes despite caller mutation |
| `test_cancellation_and_uncertainty_unchanged` | cancellation and fail-closed uncertainty intact |

The decisive assertion is byte-level: `iot_event.raw_utf8` equals the original
envelope, not the mutated carrier.

### C02 — execution/publication reconciliation — CLOSED

Additive record only; no historical file touched. See
`C02-EXECUTION-IDENTITY-RECONCILIATION.md`.

| Role | Commit | Tree |
|---|---|---|
| historical initial candidate | `44fce63c6c6b18c6eef057b743207859ffb3e0de` | `b1f2797d1b20894bc0abe6cd180177ee25f0a02f` |
| **actual host execution candidate** | `cbdd0744cf7da03452c8c8d700a78ed2bd740c2a` | `acf1be67af7b9084194aa38c5df20ad70195d23d` |
| publication | `fb5d53bbca472a9d7c44a8e73caae5f4a4b2e54b` | `0fe924f70ae3da9f438469259194598de06dffed` |

Verified: `44fce63→fb5d53b` includes `iot/f02_b23_executor.py` and
`tests/test_f02_b4_ingest.py`; `cbdd074→fb5d53b` is seven evidence-only paths.

```text
FOCUSED_TOTAL_POPULATION=87
FOCUSED_FINAL_SELECTED=86
FOCUSED_FINAL_PASSED=86
FOCUSED_FINAL_DESELECTED=1
```

Re-verified from the committed inventory: 86 node ids, guard occurrences 0. The
deselected guard is **not** presented as passing.
`repository_default_database_created: false` is corrected to
`REPOSITORY_DEFAULT_DATABASE_CREATED_DURING_R1=TRUE` with the cause stated.

### C03 — actual managed SQLite commit refusal — CLOSED

`ManagedSimulation._commit` is **not** replaced. A real SQLite authorizer on the
managed connection makes SQLite itself deny COMMIT.

```text
authorizer action   (SQLITE_TRANSACTION, 'COMMIT') -> SQLITE_DENY
inner exception     sqlite3.DatabaseError  'not authorized'
sqlite_errorcode    23          sqlite_errorname  SQLITE_AUTH
outer               ProvisioningError 'uncertain commit; runtime cannot publish'
```

| Requirement | Result |
|---|---|
| real `_commit` executed | yes, reached the genuine COMMIT boundary |
| SQLite itself refused | yes, `SQLITE_AUTH` (23) |
| exception type + SQLite error identity | `sqlite3.DatabaseError` / `SQLITE_AUTH` / 23 |
| rollback + uncertain ownership | uncertain marker set; lease refuses to publish |
| no durable receipt | no accepted attempt row, no event row |
| full-row conservation | digests of event/observation/heartbeat/attempt/gap/cursor unchanged |
| no partial advancement | asserted per table |
| fail-closed lease | reopening raises; not repaired |
| existing mock control | retained, correctly classified as **lower fidelity** |

No `_commit` replacement, no weakening, no fault induced in original/protected
databases, no disk-fault/crash/power-loss claim.

### C04 — default-database incident and isolated startup — CLOSED

Private assignment established by a **separate process** before any import:

```text
status ESTABLISHED | mode 0o700 | distinct from default: true
default_database_absent_at_start: true | sidecars absent: true
resolved_database /tmp/r2-assignment-*/state.sqlite3
```

Fail-closed negative controls: residue → `STOPPED_UNEXPECTED_DEFAULT_DATABASE`
(file preserved); sidecar only → `STOPPED_UNEXPECTED_DEFAULT_SIDECAR`.

```text
FOCUSED_TOTAL_POPULATION=96   SELECTED=96   DESELECTED=0   RESULT=96 passed
```

`test_repository_database_is_never_created_by_ingress` **runs and passes**
(`1 passed`; present in the 96-node inventory).

The previously excluded `test_f02_b3_2_feature_compatibility.py` **runs**:
**27 passed**. Two dependency gaps existed, not one — `python-multipart` and
`Pillow`. Five intermediate failures were a `fastapi`/`starlette`
incompatibility, classified as an **environment defect**, not a repository
regression, and resolved by pinning a coherent pair.

Default database **ABSENT** after collection and after execution.
`api/app.py` and the guard are **unmodified**.

### C05 — residual F04/F05 verification — CLOSED

**Mixed plot.** The binding contract validates each channel's plot independently
with no same-plot constraint in a revision, so a two-plot revision is a
legitimately constructible authorized state. Preconditions shown by measurement —
both channels enabled on the **ACTIVE** revision, individually granted, on
**different** plots — then:

| Frame | Result |
|---|---|
| mixed across plots, active revision | `rejected` / `not_authorized` |
| `temp` alone, same revision | `accepted` |
| `temp2` alone, same revision | `accepted` |

The paired acceptances exclude revision, grant and channel validity as causes.
This is a **plot-boundary** refusal, never mislabelled as a revision rejection.
Nothing partial persisted.

**Profile.** All 7 pins re-derived from file bytes: `MATCH=7, MISMATCH=0`, each
cross-pinned in an accepted test module. Retention requires a pinned identity
**and** `active` **and** `exact_units` **and** input unit == output unit;
otherwise `raw_only`/`unsupported` with NULL normalized columns. No formula,
calibration, schema representation or scientific quantity is fabricated. An
authority-loading/internal failure fails the lease closed rather than being
silently downgraded to ordinary unsupported data. Raw bytes preserved.

---

## 2. Runtime reconstruction

```text
RUNTIME_SURVIVAL=FAILED_NOT_SURVIVED
AUTHORIZED_RECONSTRUCTIONS=1  USED=1  ADDITIONAL=0
```

| Component | Required | Reproduced |
|---|---|---|
| CPython | 3.12.12 | **3.12.12** |
| SQLite | 3.50.4 | **3.50.4** |
| OpenSSL | 3.0.20 | **3.0.20** |
| zlib runtime | 1.3.1 | **1.3.1** |
| SQLite source id | recorded | **identical string** |

```text
PACKAGE_FREEZE_ENTRIES  123 required / 21 reproduced   NOT REPRODUCED
PACKAGE_FREEZE_SHA256   75d305cf… / 442be244…          NOT REPRODUCED
PTH_SHA256              2638ce9e…                      NOT REPRODUCED
```

The 123-entry list is not preserved in the repository; only its digest survives,
and a digest cannot be inverted. Reported as unreproduced, never approximated.
It is **not** a confounder: no executed B4/B3 module and no executed app path
imports torch/tensorflow/cv2/numpy/pandas/keras/sklearn/catboost/lightgbm/xgboost
(verified by search). Recipe and source digests published in `reconstruction/`.

---

## 3. Measured results

| Run | Nodes | Result |
|---|---|---|
| B4 full population (reconstructed runtime) | 96 | **96 passed** |
| — `test_f02_b4_ingest.py` | 41 | incl. the guard |
| — `r1_authority`/`r1_concurrency`/`r1_faults`/`r1_profile`/`r1_restart` | 17/11/10/5/3 | |
| — `r2_verification` | 9 | new |
| B3 neighbour set | 146 | **146 passed** |
| Default-DB guard alone | 1 | **1 passed** |
| Broader B3 sweep (informational) | 978 | 971 passed, 7 failed — **pre-existing**, identical on host and reconstructed runtimes |

Default database **ABSENT** before collection and after execution, every run.

---

## 4. Preserved / not fabricated

- R1 evidence **unchanged**, still at `fb5d53b`.
- R1 residue **lost** to environment loss — loss of live bytes, **not** preservation.
- R1's neighbour figure **61** is reported as **unreproducible**: the transcript
  keeps the count but not the module list, and it is not reconstructed by guesswork.
- The 7 `s2_r1` failures are preserved as pre-existing, not explained away, not
  counted as passing.
- No production code weakened; no retry/recovery/retention/quota policy invented;
  no physical, planting or deployment claim.

---

## 5. Standing constraints respected

`RETROACTIVE_RESET_AUTHORIZATION=NOT_GRANTED` — no `reset --hard`, `clean`,
stash drop or force-push. Recovery used a separate worktree; the original checkout
was left untouched.

`RETROACTIVE_DELETION_AUTHORIZATION=NOT_GRANTED` — no residue deleted, renamed,
truncated or migrated; no sidecar created.

`F02_C_AUTHORIZATION=NOT_GRANTED`; B4/S4/S5 not restarted; ten frozen refs and
PR #7 untouched; nonce-labelled value not disclosed; runtime binaries, venvs and
raw databases not published.

---

## 6. Status

```text
STATUS=READY_FOR_CENTRAL_B4_R2_REVIEW
```

Flagged for Central rather than closed here:

1. `PACKAGE_FREEZE` identity is **unreproduced** (21 vs 123). Byte-identical
   package identity would need a separate authorization, since the original list
   does not exist in the repository.
2. The broad sweep's 7 `s2_r1` failures are **pre-existing and
   runtime-independent**; outside B4 scope, but not hidden.
packet lines: 241
# CP01-R2 — §15 qualified verification packet

**CHECKPOINT** `F02_B4_CP01_R2_QUALIFIED_VERIFICATION`
**STATUS** `READY_FOR_CENTRAL_B4_R2_REVIEW`
**EXECUTABLE CANDIDATE** `bc6c09fed1e5ca96c0bbdbb25f807820fcadf7b0` (tree `cdeafe6a2781c5843cf849c1fddbfbc5dc73e826`)
**PUBLICATION HEAD** `dfecba092fef5676914ee92af5dc0b102b64a119` (tree `ffc75c38c38ccbff26f709d3cf2db88f899ce5a4`) — 4 commits on top of the entry, all evidence-only relative to `bc6c09f` except the manifest
**ENTRY / PREVIOUS PUBLICATION** `fb5d53bbca472a9d7c44a8e73caae5f4a4b2e54b`


---

## 7. Publication record

Pushed to the single authorized destination, non-force:

```text
source        dfecba092fef5676914ee92af5dc0b102b64a119
destination   refs/heads/arena/b7904c38-agrisence
result        fb5d53b..dfecba0  (fast-forward, 4 commits)
```

Verified from a **fresh clone of origin**, not from the working tree:

| Check | Result |
|---|---|
| origin URL | `github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git` |
| remote HEAD | `dfecba092fef5676914ee92af5dc0b102b64a119` — matches |
| remote tree | `ffc75c38c38ccbff26f709d3cf2db88f899ce5a4` — matches |
| ancestry | `fb5d53b` is an ancestor of the published HEAD |
| manifest re-verified from remote objects | **15/15** |
| runtime binaries / venvs / raw databases published | **none** (the only `.sqlite3` paths in the tree are the two pre-existing `tests/fixtures/vent_legacy_v1_*.sqlite3` fixtures) |

### A near-miss worth recording

During verification a clone was taken from `arena/b7904c38-agrisense` — note the
trailing **`ense`** rather than **`ence`**. Those are **two different remote
branches**:

| Branch | Commit | Relationship to this checkpoint |
|---|---|---|
| `arena/b7904c38-agrisence` | `fb5d53b` → `dfecba0` | **the authorized destination** |
| `arena/b7904c38-agrisense` | `91ff1cf` | a different branch carrying unrelated R4-R3-R4 work; **never touched** |

The near-miss was a clone-ref selection error in verification tooling, **not** a
push. Both branches were confirmed intact after publication, and the forbidden
branch still points at `91ff1cf386e38d273f0c7384ac6c4472c480eabb`, unchanged.
No reset, clean, stash drop or force-push occurred at any point.

### Protected refs

All ten frozen refs confirmed unchanged after the push:

```text
main d80f903eb4d9 · parallel/a5-offline-tooling 40e6eb71f4ff
arena/d047b5b9-agrisence bca1ad5a5804 · arena/m3-a-audit 22df2cddf829
arena/m3-b-ai-integration ce12feb1718c · arena/m3-c-soil-nutrition 687912b4789d
arena/m3-d-irrigation-simulation 29defeb7d6d0 · arena/m3-e-ventilation-simulation fb77eb64c9ed
arena/2992a1da-agrisence 37cdf1f36078 · arena/38ada4cb-agrisence a7393fbbf0e1
```

PR #7 — `arena/2992a1da-agrisence` — remains **OPEN** and untouched.
