# CP01-B → S5 CP00 — Integrated Compatibility Engineering

**STATUS: READY_FOR_CENTRAL_S5_REVIEW**
**CHECKPOINT: CENTRAL_S5_CP00_INTEGRATED_COMPATIBILITY_ENGINEERING**

| | |
|---|---|
| S4_FROZEN_BASELINE_HEAD | `379230384013e66e8ce77c785c70fb3465edf828` |
| S4_FROZEN_BASELINE_TREE | `88e566dfddd53bf2e498b2d3bd8ba0a501d5f234` |
| PUBLISHED_HEAD | `0647e6cf818f259958196afa925075aa158b1193` |
| PUBLISHED_TREE | `4e5382e8f7b9ea6723ae9b54bcbcb6b090808043` |
| ACTUAL_REMOTE_HEAD | `0647e6cf818f259958196afa925075aa158b1193` (verified `3792303..` fast-forward) |
| ADDITIONAL_RUNTIME_RECONSTRUCTIONS | **0** |
| EXISTING_RUNTIME_SURVIVAL | **SURVIVED** (10G, `cp01b-r4r3-r4r2-attempt/a3-runtime`) |

---

## 1. S4 freeze

`S4-FREEZE-RECORD.json` records the accepted baseline, the actual results
(3796/3796/0/0 S3; 7816/7815/0/1 regression), the published PASS verifier,
preserved historical G01/G02 approval, and the deliberate **absence** of a fresh
strict closure marker. No marker was manufactured; no historical failure was
rewritten. Boundary restated: backend regression is **not** deployment, actuation
or complete project acceptance.

## 2. Retained qualifications — corrected additively

### Q01 — `Q01_EXECUTION_ATTRIBUTION_DISPOSITION = CORRECTED_RESULT_PRESERVED`

The accepted 3796 result is unchanged. The attribution is now stated honestly in
three separated concepts, because **the wrapper recorded no commit at all**:

| Concept | Value |
|---|---|
| actual producer identity | **NOT_RECORDED** |
| inferred source state | r25 content at `29e4c9d`/`228b0f1` — `INFERRED_NOT_OBSERVED` |
| later verification subject | `1412f5e` (first commit to *record* the evidence) |

The name digest `8771c561…` is stated as proof of **population** identity only.
It is explicitly **not** claimed as test-body equivalence — 240 lines changed.

### Q02 — `Q02_INDEPENDENT_ADOPTION_BINDING = CORRECTED_AND_VERIFIED`

Central's premise is exactly right: the old check compared `git hash-object` of
the working file against `hash-object --stdin` of the bytes just read. **Both
operands hash the same bytes.** The comparison is a tautology and never consults a
commit. It was measured vacuous on the real file (`True`).

Corrected: the binding must be present at blob `28e25d1d…`, the adoption record at
`02707fd6…`, bytes come from the object store, and a divergent working copy is
refused. The expected inventory is rebuilt from the **preserved historical
document + pinned adoptions**, never from the judged document.

`Q02_ACTUAL_TARGETED_CONTROLS`: 7 controls, all behaving correctly —
3 positives PASS, 4 negatives REJECTED, plus the tautology demonstration and the
independence proof (identical expected digest for clean vs. tampered candidate).
End-to-end: **PASS, 3796 cases, zero issues**. No S3 or regression rerun.

### Q03 — `Q03_REGRESSION_POPULATION_RECONCILIATION = POPULATION_RECONCILED`

Central's observation is correct and the previous explanation was wrong.

- Actual collection scope is `tests tests_disease` only.
- The `docs/.../connected-failure` control is **outside** that scope, was
  separately dispatched, and **is no longer described as part of the regression**.
- Static enumeration gives **7808** collected; `test_f02_b3_2_database_isolation.py`
  cannot enumerate without the live assignment and contributes **8** → **7816**.
- Only **11** nodes are additions inside the collected scope (the scratch controls).
- The R25 adoption node already existed at `d15e036`; it is not a net addition.

The skip remains `prospective only`, never a historical per-node record.

## 3. S5 source-derived inventory

`compatibility/requirement-source-test-evidence-crosswalk.json` recovers the
requirements from the committed plan (`section 6.1` S5 row + S5 ledger line) and
the six-journey matrix — a recovery, not an invention.

**Eleven compatibility families** — all sources verified present:

| ID | Family | Disposition |
|---|---|---|
| CF01 | Scientific model input | DEMONSTRATED (S4) |
| CF02 | Rule & feature | DEMONSTRATED (S3/S4) |
| CF03 | Typed measurements/units | STATIC CONTRACT |
| CF04 | Typed→legacy bypass prevention | STATIC CONTRACT |
| CF05 | Farm/crop/cycle/session/device scope | **REQUIRES FRESH EXECUTION** |
| CF06 | Timezone/observation-time | **REQUIRES FRESH EXECUTION** |
| CF07 | Open-field/greenhouse profiles | DEMONSTRATED (S3) |
| CF08 | Trusted identity/authorization | STATIC CONTRACT |
| CF09 | Persistence/numerical accounting | DEMONSTRATED (S3) |
| CF10 | Disease adapter | DEMONSTRATED (S4) |
| CF11 | API/external-client contract | STATIC CONTRACT |

`FC01`=PRESENT_STATIC_LEDGER · `FC02`=PARTIAL · `FC03`=ENFORCED_IN_SOURCE
(`backend_adapter` binds signatures and calls `guard_consumer_evidence` before
invocation) · `FC04`=PARTIAL · `FC05`=DEFINED, needs a focused journey control.

**Rule 2 contract verified from source**: active `rule2_comprehensive_v3`,
rollback `rule2_comprehensive_v2` present in `config/core_component_registry.json`.

## 4. Focused S5 verification — and one genuine finding

`controls/focused-compatibility-controls.json`. Runtime reused after integrity
revalidation; **zero reconstructions**.

**S5-INC-01 — test-isolation state leak.** Running the scratch controls before
`test_f02_b3_2_s3_r17_accounting.py` in one process makes all 7 r17 tests fail
(`blocked SQLite connection outside the private acceptance root`). Reverse order
passes 18/18. Pinpointed to `test_a6`/`test_a7`, which call
`install_sqlite_open_guard` — a **process-wide SQLite audit hook with no
uninstall** — leaving a `/tmp/a3-tmp` restriction live for later tests.

Measured in both modes: COMPOSED=0 fails 7/7; COMPOSED=1 fixes A7 but A6 still
fails 1. **Neither mode is fully clean**, so the accepted 7815/0/1 must have been
protected by launcher scoping these two-file probes do not reproduce. That
residual is recorded as unexplained rather than claimed away.

**No production source is implicated.** No production change was made. The
proposed correction (restore the prior hook, or isolate it in a subprocess) is
test-only and **awaits Central authorization**.

## 5. Handoffs and dependencies

- **A4** `A4_FULL_OFFLINE_RUNNER_QUALIFICATION` — retained.
- **A5** `A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE` — retained; not consumed as production authority.
- **A6** `A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE` — retained; not consumed.
- **A7** `A7_DEPENDENCY_DISPOSITION`: transport **unavailable** for integration until independent acceptance. No S5 activity in this checkpoint had a genuine A7 dependency, so none was blocked on it. PR #7 untouched.

## 6. Integrity

| Check | Result |
|---|---|
| `PROTECTED_STATE_INTEGRITY` | Intact — no path outside `cp01-b`/`s5` evidence changed vs. the frozen baseline |
| `SCIENTIFIC_ARTIFACT_INTEGRITY` | Intact — no scientific or production source modified |
| `FROZEN_REFERENCE_INTEGRITY` | **All ten unchanged**, re-verified after publication |

`Q04_NEW_COMMITTED_MANIFEST` = `s5/SHA256-MANIFEST.json` — 7 files, real SHA-256 of
exact committed bytes plus git blob ids, verifiable two independent ways,
excluding itself.

## 7. Next-decision dispositions

- `F02_B4_READINESS` = **NOT_READY** — depends on S5 acceptance, which is reserved for Central.
- Not started, by instruction: F02-C, F03, F04, F05, B4 production, freshness, transport.
- RT02 clean-host verification remains open.

**REMAINING_BLOCKERS**: (1) S5 final acceptance is Central's; (2) CF05/CF06 need
focused controls; (3) S5-INC-01 test-only fix needs authorization; (4) A7
acceptance pending; (5) RT02 open.

**STATUS: READY_FOR_CENTRAL_S5_REVIEW**
