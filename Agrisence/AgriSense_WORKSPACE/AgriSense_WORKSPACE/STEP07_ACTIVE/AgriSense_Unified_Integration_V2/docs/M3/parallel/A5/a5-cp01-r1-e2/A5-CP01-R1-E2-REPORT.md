# A5-CP01-R1-E2 — Original Evidence Recovery and Additive Publication

**Checkpoint:** `A5-CP01-R1-E2`
**Purpose:** `ORIGINAL_EVIDENCE_RECOVERY_AND_ADDITIVE_PUBLICATION_ONLY`
**Authorization:** `APPROVED_BOUNDED_EVIDENCE_RECOVERY`
**Execution / publication branch:** `parallel/a5-offline-tooling`
**Start HEAD:** `483d8a111d723794a6272aaad393137a032a62ad` / tree `8e6711f787cb655ca756bdce7c052782b3f3e999`

---

## 1. Headline

**`A5_E2=ORIGINAL_EVIDENCE_UNAVAILABLE`**

All four original E1 logs are **NOT_FOUND**. They were never committed to Git — `0` commits in
any ref touch any of the four paths, and `0 of 4` expected blobs exist in the object store — and
their only location, the `/tmp` E1 lane, was cleared by the environment lifecycle between
checkpoints. No log was regenerated, reconstructed, re-executed or modified. The E2 closeout
evidence is published additively; the E1 manifest is preserved unchanged at 47 entries.

This is an honest limitation, not a new engineering cycle.

## 2. Entry verification (all matches)

| Requirement | Required | Actual | Result |
|---|---|---|---|
| Continuation HEAD | `483d8a11…` | `483d8a11…` | MATCH |
| Continuation tree | `8e6711f7…` | `8e6711f7…` | MATCH |
| Direct parent | `a113c23…` | `a113c236874b…` | MATCH |
| Worktree clean | — | 0 status bytes | CLEAN |
| Remote branch at entry | `483d8a11…` | `483d8a11…` | MATCH |
| Normalized origin | approved repo | `…abdelrahmanmohamedhafez7-droid/Agrisence.git` | MATCH |

Ancestry `--is-ancestor` exit 0 for baseline `d57dfd05`, A5 start `40ed0c3f`, executable
`9243347`, R1 head `a113c23` and CP01 head `e0586bb`. The accepted executable subject
`9243347` / tree `a35e33e8…` is preserved. Candidate→publication is **69 added paths, all
`A`, none outside the A5 evidence directories**.

Frozen lanes all MATCH at entry: A1 `41db190a`, A2 `73075c29`, A3 `2c3c4775`, A4 `40ed0c3f`.

## 3. The publication defect, confirmed from Git objects

Established with `git ls-tree` / `git show` at the continuation commit — not from a filesystem
listing of the previous temporary directory:

* Manifest entries: **47** (authoritative, unchanged)
* Tracked files in the E1 package: **44** (of which 1 is the manifest itself → 43 referenced files present)
* Intended total: **48**
* Missing manifest-referenced files: **4**

The four expected digests in the assignment match the published manifest **exactly** (the
manifest format is `<sha>  <path>`, no `./` prefix).

**Ignore-rule cause — established by actual inspection, not assumed:**

```
git check-ignore -v -- <E1>/E1-NC01/E1-NC01.execs.log  ->  R/.gitignore:12:*.log
git check-ignore -v -- <E1>/harness.log                ->  R/.gitignore:12:*.log
```

The four logs matched the repository rule `*.log` (R/.gitignore line 12). The E1 export copied
them to disk, but the staged set was built without forced inclusion, so they were silently
excluded. The earlier failure's root cause is precisely this: **local filesystem completeness
did not establish committed-tree completeness.** The ignore rule was not modified in E2.

Manifest verification as published: `sha256sum -c` → exit **1**, **43 OK**, **4 FAILED open or
read**, **0 hash mismatches**. Errors were not suppressed.

## 4. Bounded recovery inspection

Locations tested (existence/hash of the four exact relative paths, plus read-only Git history):

| Location | Status |
|---|---|
| `/tmp/agrisence-a5-e1.wP4EVIvX` (E1 lane root) | **ABSENT** |
| `/tmp/a5-verified-tooling` (pinned tooling) | **ABSENT** |
| `/tmp/workspace-repair-backup` (procedural backup) | **ABSENT** |
| `/tmp/a5-e1-lane.txt` (lane pointer) | **ABSENT** |
| `/tmp/arena-workspace` | present, but **not** an A5 evidence location — not searched |

No broad filesystem search, no other-lane environment, no owner database, no symlink traversal.

| # | Path | Expected SHA-256 | Actual | Disposition |
|---|---|---|---|---|
| 1 | `E1-NC01/E1-NC01.execs.log` | `be85cbae…eb46` | NOT_AVAILABLE | **NOT_FOUND** |
| 2 | `E1-NC02/E1-NC02.execs.log` | `445ab85f…ece5` | NOT_AVAILABLE | **NOT_FOUND** |
| 3 | `E1-POS/E1-POS.execs.log` | `6c527fb8…e760` | NOT_AVAILABLE | **NOT_FOUND** |
| 4 | `harness.log` | `fdc0c293…8c45` | NOT_AVAILABLE | **NOT_FOUND** |

Recovered 0, hash mismatches 0. Nothing was published for these four.

## 5. Raw-trace reconciliation

**`RAW_TRACE_RECONCILIATION=NOT_POSSIBLE_DUE_TO_ORIGINAL_EVIDENCE_UNAVAILABILITY`**

No independent recount was performed and none is claimed. The historical evaluator was not run
as a substitute acceptance test, the tracer was not executed, and the three CLI controls were
not re-executed. The committed `e1-control-evaluation.json` remains a **derived** record
(POS 42 records / NC01 2 / NC02 2; one runner entry and one identity probe per negative; F01
dispatch 0). Agreement between that derived record and the earlier reported derived values is
**not** an independent reconciliation, and is not presented as one.

All requested raw counts are recorded as `NOT_AVAILABLE`. A Python/Node F01 split was never
separately derived, so even the derived value cannot be subdivided — both are recorded as
`NOT_AVAILABLE` rather than manufactured.

The original observer's limitations stand: traced ancestry only (never universal observation),
execve *attempts* rather than completions, and no visibility into in-process decisions that
never `exec`. A fourth limitation is added in E2: the raw traces are themselves no longer
available, so even those bounded claims cannot now be re-audited from original bytes.

## 6. Tooling integrity qualification

**`ORIGINAL_TOOLING_COMPLETE_TEMPORAL_INTEGRITY=INDEPENDENTLY_ESTABLISHED_FOR_R1_SCOPE_ONLY`**

Genuine, separately captured, committed records exist for the **R1** run:
`r1-integrity-before.json` (phase `before`) and `r1-integrity-after.json` (phase `after`). Their
committed bytes show an **identical 779-file tooling inventory** and identical protected
sections; the only difference is the `phase` field.

For **E1**, no separate before/after pair was ever committed — only a single point-in-time
pristine inventory plus identity snapshots — and the lane that could have held a transient pair
is gone. E1's own temporal tooling integrity therefore **remains not independently established**.
Presenting R1's pair as E1's would be false; constructing a current inventory and labelling it
historical is explicitly prohibited and was not done. No tooling was re-provisioned.

## 7. Procedural dispositions

* **E1-G01** — `RETAIN_CORRECTED_PUBLICATION_WITH_RECORDED_PROCEDURAL_DEVIATION`. Restated as fact: the first attempt was parented on the executable subject, the non-fast-forward push was rejected, and the published commit `483d8a1` is a direct child of `a113c23` (re-verified at E2 entry). No history rewritten.
* **E1-G02** — `HISTORICAL_NON_AUTHORITATIVE_ATTEMPTS_RECORDED`. Statement preserved verbatim: *"No additional full aggregate was required or intentionally commissioned as an authoritative verification step. Unintended aggregate executions occurred during failed harness attempts."* Nothing was rerun in E2. Failed-attempt retention is **PARTIAL**: committed harness stdout/stderr retain the harness-level failure outputs, but per-attempt artifacts lived only in the cleared lane and are `NOT_AVAILABLE`.
* **E1-G03** — `PROCEDURAL_DEVIATION_RECORDED_NO_FURTHER_CLEANUP`. The reported backup is **ABSENT**, so its bytes are `NOT_AVAILABLE`. GitHub verification confirms frozen branches and the authorized publication were unaffected. E2 performed **no** restore, reset, clean, rename, reconstruction or overwrite — and deliberately did not inspect or touch the Arena workspace, since doing so is itself outside scope.

`ORIGINAL_WORKSPACE_ADDITIONAL_MODIFICATION=NONE`

## 8. Historical checksum verification

| Package | Entries | Exit | OK | Failed |
|---|---|---|---|---|
| CP01 `…/A5/SHA256SUMS` | 16 | **0** | 16 | 0 |
| R1 `…/A5/a5-cp01-r1/SHA256SUMS` | 24 | **0** | 24 | 0 |
| E1 `…/A5/a5-cp01-r1-e1/SHA256SUMS` | 47 | **1** | 43 | 4 missing |

All verified from their manifest-relative directories. All three manifests preserved unchanged.

## 9. Publication

Additive only, on the required continuation HEAD, with the E1 incorrect-parent procedure
deliberately avoided (the commit is created as a direct child of `483d8a1`).

* Staged additions: E2 evidence paths only, all status `A`, nothing outside
  `a5-cp01-r1-e2/`; no existing tracked file changed; no executable change.
* Push: normal non-force fast-forward to `refs/heads/parallel/a5-offline-tooling`.

Published identity, remote-derived verification and immutable links follow in the coordination
packet and §`DURABLE_EVIDENCE_PATHS_AND_CHECKSUMS`.

## 10. Status

```
A5_E2=ORIGINAL_EVIDENCE_UNAVAILABLE
A5_EXECUTABLE_ENGINEERING=COMPLETE_WITHIN_AUTHORIZED_SCOPE
A5_FINAL_ACCEPTANCE=NOT_SELF_AUTHORIZED
A4_INT_01_CLOSURE=PENDING_CENTRAL_DISPOSITION
```

**Recommendation to Central:** the A5 executable work is complete and accepted; the four
original raw-trace logs and the E1 temporal tooling pair are permanently unobtainable, so the E1
package remains 44 of an intended 48 files with 43/47 manifest verification. This is a bounded
evidence limitation, not an engineering defect. Recommend Central dispose of the remaining
evidence gap and issue the A5 freeze on the accepted executable and supplemental CLI outcomes.
No E3 or further checkpoint was initiated; no merge, PR, deploy, physical actuation or database
operation was performed.
