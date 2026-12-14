# P7 G04 Alerts & Notifications — CP01-R1 final qualification status

**Status:** `CP01_R1_BOUNDED_PYTHON_FINAL_QUALIFICATION_PASS_INDEPENDENT_FINAL_REVIEW_PENDING`
**As-of:** 2026-12-14 UTC
**Execution branch:** `arena/f1a30657-agrisence`
**Entry HEAD/tree/parent:** `3649cc69e16ecd49d80ca08a0bf806738a1f888f` / `f41eca13b8091dca88b2c2395d10127f47ee8036` / `e9f8ada7969c141a99df2984c30967f60226b2f1`
**Candidate scope:** CP01-R1 only. CP02 remains unauthorized.
**Ref snapshot:** The prepublication readback recorded official P7 at the entry commit and the exact execution ref absent. Commit/push and ref readback are performed only after candidate-freeze gates; the final publication outcome is reported in the Directive 04 disposition.

## R1 implementation boundary

The original CP01 adapter, tests, and historical evidence are preserved. R1 adds `scripts/parallel/p7_alerts_notifications/r1_seams.py` and its adversarial test file. The seam keeps `tenant_id`, `farm_id`, `plot_id`, `crop_id`, and `device_id` separate; caller claims are compared with separately supplied **synthetic fixture** context only. Missing context, missing/malformed dimensions, mismatch in any dimension, inconsistent nested/flat scope, or caller-supplied authority claims fail closed. A match is `SYNTHETIC_FIXTURE_ONLY`, never production authentication or dispatch permission.

Versioned evidence proposals pin the inspected F01/F02-C source identities, validate source/version, provenance, state, and F01 timestamps, and keep authority `unverified_authority`, `dispatch_permitted=false`, persistence false, and lifecycle effect false. The seam adds no alert policy, event kinds, freshness thresholds, workers, routes, persistence, providers, retries, indicators, physical commands, or production integration. See `evidence/R1/R1_SOURCE_COVERAGE_MATRIX.md` and `REQUIREMENT_MATRIX.csv` for the source-backed G04 crosswalk and Directive 04’s authoritative P7-T01–T13 definitions mapped to exact partial CP01/R1 results and remaining phase gates.

## Actual verification results

- Inventory: **22 original CP01 + 23 R1 = 45 collected** by the dedicated runner.
- The initial R1 attempt is preserved unchanged: 45 collected, 31 passed, 0 assertion failures, 14 setup errors, 0 skipped, exit 1 because the unmodified interpreter lacked `rfc8785`. That was a dependency blocker and is superseded by the final qualification below; it is not represented as a pass.
- Only the exact P1-locked `rfc8785==0.1.4` wheel was approved for this unblock. Its 9,240 bytes and SHA-256 `520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48` were verified against the pinned lock before installation with `--no-index --no-deps` into `/tmp/p7-r1-final-qualification/venv`. No global install, dependency repin, unrelated package, substitute serializer, or canonical runtime rebuild occurred.
- Final runtime class: `BOUNDED_P7_PURE_PYTHON_DEVELOPMENT`; Python 3.11.2. This is not canonical P1/P7 runtime qualification.
- Final command from the active root: `PYTHONDONTWRITEBYTECODE=1 /tmp/p7-r1-final-qualification/venv/bin/python scripts/parallel/p7_alerts_notifications/run_tests.py --junit docs/M3/parallel/P7-alerts-notifications/evidence/R1/r1-final-qualification.directive04.junit.xml`.
- Final result: **45 passed, 0 failures, 0 errors, 0 skipped; runner process exit 0**. Fresh stdout/stderr/JUnit are captured with byte counts and SHA-256 in `evidence/R1/r1-final-qualification-execution.txt`; runtime/dependency capture is in the sibling `r1-final-qualification-*` records.
- The initial capture’s tool-level `functions.bash` result reported exit 1 despite its captured runner exit, stdout summary, and JUnit all reporting 0. This wrapper discrepancy was not hidden. A second direct runner invocation independently returned process and shell exit 0 with 45/45 and matching zero-error JUnit counts. Both captures are reconciled in `evidence/R1/r1-final-qualification-exit-reconciliation.txt`; the second output remains in `/tmp` to preserve the original evidence.
- Two causal mutation campaigns were reused after verifying the current adapter, seam, and runner hashes against the restoration record and checking each baseline/mutant/restored JUnit. Both had baseline pass, intended assertion-failing mutant, byte-identical source restoration, and restored-target pass. This is narrow causal-seam evidence, not a full suppression/dedup/authorization campaign; details are in `r1-final-qualification-causal-controls.txt`.
- The exact original F01 and F02-C Git blobs were independently verified unchanged in the index and working tree. Historical CP01’s 22/22 result and logs remain separate and identity-checked.

## P7-T01–T13 and downstream coverage

Directive 04 §5 supplies the authoritative lane-specific P7-T01–T13 definitions. They are mapped in the requirement matrix and source-coverage matrix to actual CP01/R1 nodes and bounded seam results. **No P7-T row is declared a complete control pass.** The record distinguishes actual tests from missing incident/service behavior:

- CP02 lifecycle work is pending and unauthorized.
- CP03 durable outbox/retry/backoff/restart work remains pending.
- CP04 interface, recipient-facing behavior, per-node indicator and buzzer work remains pending as applicable.
- CP05 final integrated regression remains pending.
- External/integrated/provider and physical qualification was not performed.

P7-T13 has only two verified causal mutants (candidate identity and a `farm_id` scope mismatch); it does not establish complete suppression, durable deduplication, or authentication behavior. T01–T12 similarly retain their row-specific missing controls and limits in the matrix.

## Source and upstream disposition reconciliation

- Dec 11 source verified locally at `/tmp/arena-coding-uploads/AGRISENSE_NEW_CENTRAL_MASTER_HANDOFF_20261211.md`: **235,553 bytes**, SHA-256 `3013e429f08edce9bbd54e3af6df6c496fab397c91abd821700dc06fe8219904`. The relevant G04 material is at source lines 426 and 436. Earlier unsuccessful repository/Drive searches remain historical in `evidence/CP01/DEC_11_SCOPE_CHECK.md`; they are superseded by the local checksum match, not rewritten as successful searches.
- P1 dispositions were checked against direct pinned records. P1-04’s separate General Central record at pinned ref `ad830a796473485dc0ca9c15db4dd8ba842e5fb4` (blob `2c562b4523e1b6227453fd0235dc8742f7661215`) says `P1_04_FINAL_DISPOSITION=ACCEPTED` prospectively for its pinned current P1 state only; historical promotion authorization/owner approval remain unestablished. P1-05’s CP09 validation and requirements matrix pass and state `P1_FINAL_CANDIDATE_READY_FOR_INDEPENDENT_ACCEPTANCE`; separate P1-05 final independent acceptance remains pending. Details: `evidence/R1/r1-final-qualification-p1-dispositions.txt`.
- P4 CP08 is accepted within its bounded handoff scope; its `lane_accepted=true` applies to that P4 record, while project acceptance, physical qualification, merge, and G03/G04/F05 remain false/pending. P4’s future G04 contract remains `PENDING_NOT_IMPLEMENTED_NOT_ACCEPTED`.
- A4 P12/A4_INT_01 is candidate-specifically accepted with qualifications; general reusable-runner conformance remains separate. A5_R1_Q02 and A6_INT_01 remain mandatory before applicable authoritative reuse. CP01-R1 does not reuse or close those gates by analogy.

## Remaining gates and authorization

1. The bounded CP01-R1 dedicated Python suite passes. Canonical P1/P7 runtime qualification, integrated service/provider behavior, live checks, and physical checks were not authorized or performed.
2. Independent Central **final CP01 acceptance remains pending**; no self-approval or full G04/P7 acceptance is claimed.
3. The P7-T01–T13 definitions are mapped, but only the named CP01/R1 seams were exercised. CP02 is unauthorized; CP03, CP04, CP05, and external/integrated/physical qualifications remain pending as listed above.
4. P5/G01 production identity authority, F02 production thresholds, accepted recipient/recovery/provider policies, durable storage/outbox/worker, indicators, live delivery, and physical acceptance remain outside CP01-R1.

| Field | Value at candidate freeze |
|---|---|
| Historical CP01 suite | `22 passed; exit 0` |
| Final CP01-R1 dedicated suite | `45 collected; 45 passed; 0 failures; 0 errors; 0 skipped; runner exit 0` |
| Exact dependency unblock | `rfc8785==0.1.4`; verified wheel; isolated private venv; no repin |
| Causal mutation campaigns | `2/2 pass with intended fail-and-byte-identical-restore controls` |
| Independent Central acceptance | `PENDING` |
| P7/G04 full lane acceptance | `false` |
| CP02 authorized | `false` |
| Commit/push at candidate freeze | `false` / `false` |
| Official P7 ref at prepublication readback | entry commit; no advancement recorded at candidate freeze |
| Production/merge/central integration/live delivery/physical actuation | `false` / `false` / `false` / `false` / `false` |

The final identity envelope lists every manifested file and excludes both recovery patch sidecars. The original prequalification sidecar `evidence/R1/R1_RECOVERY_EXPORT.patch` is preserved byte-for-byte (537,018 bytes; SHA-256 `c3a72514efc55ed55335dacfe360d4a26f36489cb9e11bb7557d1a8ce56d701b`; reconstructs prequalification tree `c075f14ec80ddc2c239918bc29abceec63604fed`). A separate final-qualification recovery patch reconstructs the completed staged candidate; both remain outside the candidate and manifest.

**Exact next acceptance action:** `INDEPENDENT_CENTRAL_FINAL_CP01_REVIEW`. Do not start CP02.
