# CP01-B Integrated S4 — Final Evidence & Acceptance Closeout

**STATUS: READY_FOR_CENTRAL_S4_FREEZE**
**BRANCH: `arena/b7904c38-agrisence`** · **HEAD: `4ed5cfe100b6`** · **TREE: `3ad62c8caf7a`**
**SUPERSEDES: `c47f14d5deddb1e365f42e6c68560ab32414df0d`** (previous published tip)
**INTEGRATED_S4_FREEZE = RESERVED_FOR_CENTRAL.** No merge, PR, deployment, S5 or closure marker is performed by this packet.

---

## 1. Accepted results (unchanged, preserved verbatim)

| Result | Value |
|---|---|
| S3 proof population | **3796 collected / 3796 passed / 0 failed / 0 errors / 0 skipped** |
| S3 JUnit SHA-256 | `8e79d496fe9624189887e052cc7e2b1dd9e80032ae547bd5ab90897b8d66d110` |
| Full regression | **7816 collected / 7815 passed / 0 failed / 1 skipped**, 34 warnings, 256.31 s, `A3_WRAPPER_FINAL=PASS`, child 0, post-state PASS |

Both are accepted **within their recorded scopes**. Nothing was re-run to manufacture these numbers.

## 2. E01 — Execution ledger (`execution-ledger/execution-ledger.json`)

Provenance method: each producer identity is derived from (a) the wall-clock window of the surviving wrapper transcript, (b) commit timestamps in first-parent history, and (c) the resulting executable-source diff. **No wrapper transcript records a commit hash**, so attribution is derived and labelled as such.

| Stage | Producer identity | Label / run |
|---|---|---|
| S3 execution | `1412f5e` (executable state) | `r4-r3-s3full-r4-ec88d30d…` / `d7f3c483…`, 104.6 s |
| S3 JUnit (retained) | same executable state | `r4-r3-s3junit-r4-f88c0265…` / `b855106f…`, 100.5 s |
| Generator `--check` | same executable state | `r4-r3-gencheck-r4-f88c0265…` / `2abd19e0…` |
| Full regression | state at `68383e4` | `r4-r3-regress-r4-9d2b3299…` / `05e2b3bc…`, 256.3 s |

**Executable source comparison producer→HEAD: ZERO changed non-evidence paths.** Every later commit is verification tooling or evidence.

### Identity corrections against the previous packet (required, Central's premise was factually wrong)

1. **`1412f5e` cannot be the S3 execution commit.** It was committed at 22:30:09, *after* both S3 runs (22:05:59 and 22:13:41). It is the commit that first *recorded* the S3 evidence and first contained the corrected r25 source. The runs executed at the earlier r25 state (`228b0f1`/`29e4c9d` content).
2. **That difference is semantically immaterial, and this was measured, not assumed.** The r25 refactor removed 240 lines but preserved all 19 test-node names: AST name digest `8771c561…` is identical at `29e4c9d`, `1412f5e` and `HEAD`. The executed collection is therefore the same population, so the 3796 attribution is sound even though the historical HEAD claim was wrong.
3. **The accepted regression post-dates `68383e4`** (started 22:33:10, finished 22:37:29; `68383e4` was committed 22:31:28). The earlier `b60fbed…` run (22:10:52) is retained but **superseded**; it executed at `228b0f1` with the same 7815/1 result.
4. **The earlier pipeline used `HEAD` as expected execution identity**, letting the checkout be its own authority. That is not a check and has been removed.

## 3. E02 — Authentic verdicts, not reconstructions

The pipeline previously **hand-assembled a PASS summary** from three transcript fields and discarded the wrapper helper's authenticity checks. It now invokes the real `cp00-r1/cp01_verify_wrapped_run.py` over the retained transcript and JUnit and **fails closed** if the verdict is absent or not PASS.

Recovered authentic verdicts (14 fields each, `failures: []`):

| Artifact | Verdict | run_id |
|---|---|---|
| `junit/proof-wrapper-verdict.r4-r3-s3junit-b855106f.json` | **PASS** | `b855106f…` |
| `junit/generator-wrapper-verdict.json` | **PASS** (already authentic; verified byte-identical to a fresh recovery) | `2abd19e0…` |

**Historical attempts are preserved, not overwritten:** `junit/composed-verifier.json` remains the FAIL-era record, and `junit/proof-wrapper-verdict.json` remains the reduced three-key form. The successful closeout verdict is published as a **new uniquely identified artifact**: `junit/composed-verifier.r4-r3-closeout-9036be6.json` → **`CP01B_ORIGINAL_S3_COMPOSED_SEMANTICS = PASS`**.

**`proof_case_count` corrected 3795 → 3796** where it describes the current population (now derived from the adopted population, never a literal).

**Independent expected execution identity is now required.** The verifier reads the declaration from the ledger, proves the declared commit exists, and requires **measured executable-source equivalence** with it. Falling back to the checkout under review is refused.

A **pre-existing defect was found and fixed**: the verifier's `--output` pointed at the pipeline's own result path, so the pipeline summary overwrote the semantic verdict on every run and the verifier's real output had **never been retained**. The verdict now lands in its own artifact.

## 4. E03 — Adoption and review boundary

`HISTORICAL_G01_G02_REVIEW = APPROVED_PRESERVED`
`CURRENT_FRESH_GLOBAL_CLOSURE_MARKER = NOT_EMITTED`

The historical inventory is genuinely **`APPROVED`** with `global_closure_authorized: true`. It is **not** synthetic and **not** unapproved, and nothing in the historical condition/inventory documents or the strict audit was altered.

The circular self-derived expected digest is replaced by **`source-adoption/reviewed-adoption-binding.json`**, a separately reviewed committed record that is itself refused if its working copy differs from its committed blob identity. Population: **73 historical / 68 unchanged / 5 authorized adoptions / 1 added helper (`tests/_deterministic_clock.py`) / 6 total changed** — exactly as specified, with content validation and negatives retained.

## 5. E04 — Regression inventory (`regression-inventory.json`)

Baseline **7804** is the number the pre-existing gate already declared (`run_pytest central-cp01-full 7804 7803 1`); delta **+12**, enumerated from git object comparison rather than recollection: eleven `test_a1…test_a11` scratch controls plus the connected-failure control.

The single skip is disposed of **by identity and reason**, not assumption:

- node: `tests_disease…test_missing_ultralytics_never_silent_classifier_fallback`
- reason: `Ultralytics installed; test the full cucumber model separately`
- method: targeted single-node execution with `--junitxml` (exit 0, 1 skipped)

**Limitation stated plainly:** the accepted regression ran without `--junitxml`, so no per-node historical skip record exists. The identity is a direct observation at the same source state, but it is **not** the historical run's own JUnit, and the 7,816 tests were **not** re-run to recover a descriptive field.

## 6. E05 — Artifact manifest (`artifact-manifest.json`)

40 artifacts under the reconciliation directory, each with its **git blob identity**, derived from the committed tree (not the working directory) and **excluding itself** so it cannot attest to its own contents. Historical failures and the connected-failure control (producer 0 / post-state FAIL / enclosing 5) are preserved. **No binaries, databases, archives, credentials or virtual environments are published.**

## 7. Negative controls — the gates fail closed (`negative-controls.json`)

| Control | Result |
|---|---|
| No independently declared execution identity | **FAIL** (refuses self-authority) |
| Declared identity whose sources differ | **FAIL** (measured delta detected) |
| Forged adopted digest · forged original digest | **REJECTED** |
| Unreviewed adoption with a plausible authorization string | **REJECTED** (membership, not strings) |
| Population-size lie · undeclared addition · tampered helper · closure-authority claim · drift on UNCHANGED | **REJECTED** |

## 8. Freeze state

| Field | Value |
|---|---|
| `historical_results_reused_as_execution` | `false` |
| `fresh_strict_marker_emitted` | `false` |
| `strict_completion_marker_emitted` | `false` |
| `integrated_s4_acceptance` | `PENDING_INDEPENDENT_CENTRAL_REVIEW` |
| Remote / unauthorized ref | `c47f14d5dedd` / `91ff1cf386e3` unchanged |

**STATUS: READY_FOR_CENTRAL_S4_FREEZE**
