# P7 G04 Alerts & Notifications — CP02-R1 candidate status

**Checkpoint:** `P7_CP02_R1_FINITE_CORRECTION`
**Status:** `CP02_R1_CANDIDATE_QUALIFIED_INDEPENDENT_REVIEW_PENDING`
**As-of:** 2026-12-14 UTC (system date); exact execution/ref-capture timestamps are preserved in their evidence records.
**Execution branch:** `arena/f1a30657-agrisence`
**Candidate base HEAD/tree:** `09c9a5cc4441e54886e920a12a42e2679e54b733` / `e06ccd9e6ee20068d06f31371ed53ee5035a363e`
**Independent CP02 acceptance:** pending; this candidate is not accepted.

## CP01 disposition and authority boundary

Independent Central accepted CP01-R1 as `ACCEPTED_BOUNDED` for its isolated, non-dispatchable evidence-proposal and synthetic-scope comparison seams only. See `evidence/CP01/INDEPENDENT_CENTRAL_ACCEPTANCE.json`; Central reviewed the evidence but did not rerun the 45-node suite. CP01 acceptance is not full P7/G04 acceptance.

Directive 05 authorized the bounded CP02 candidate; Directive 06 authorized the finite CP02-R1 corrections and scoped candidate publication. This status records only a synthetic-only local SQLite lifecycle candidate and bounded test evidence. It does not assert production source contracts, policy, identity/tenant authority, storage, freshness thresholds, recovery authority, provider, route, worker, outbox, delivery, physical behavior, or full-control acceptance. CP03/CP04/CP05 remain unauthorized.

## Directive 06 corrections

The finite correction set binds mappings to exact source family/ref/version/blob/provenance; separates producer event IDs from fixture source-clock identities; refuses to order lifecycle evidence across unrelated clocks; checks source-observation, receipt, processing, and trusted-simulation time consistency before lifecycle effects; applies all five synthetic scope dimensions to consumer reads and aggregates; and separates camera receipt/missing inference from a distinct completed synthetic inference fixture. Interaction IDs are scoped to the complete synthetic scope, avoiding cross-scope ID collisions as an existence probe. The detailed controls and limits are in `evidence/CP02/CP02_P7_T01_T13_CROSSWALK.md` and the Directive 06 addendum in `evidence/R1/R1_SOURCE_COVERAGE_MATRIX.md`.

## Final bounded qualification

All runs used `PYTHONDONTWRITEBYTECODE=1` and `/tmp/p7-r1-final-qualification/venv/bin/python` (Python 3.11.2, `rfc8785==0.1.4`, approved wheel SHA-256 `520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48`).

| Gate | Result | Evidence |
|---|---|---|
| Preserved CP01/R1 regression | 45/45; 0 failures, errors, skips; exit 0 | `evidence/CP02/R1/execution/cp01-preserved-45-regression.junit.xml` |
| CP02 controls C01–C20 | 20/20; 0 failures, errors, skips; exit 0 | `evidence/CP02/R1/execution/cp02-c01-c20-controls.junit.xml` |
| CP02-R1 correction controls | 7/7; 0 failures, errors, skips; exit 0 | `evidence/CP02/R1/execution/cp02-r1-finite-correction-controls.junit.xml` |
| Causal mutation campaigns | 8/8; baseline/restored pass, one intended assertion-only failure per mutant, exact byte restoration; 0 errors/skips | `evidence/CP02/R1/mutations/mutation-report.json` |
| Preserved historical dedicated suite | 65/65; 0 failures, errors, skips; exit 0 | `evidence/CP02/R1/execution/cp02-preserved-historical-dedicated-65-suite.junit.xml` |
| Final complete discovery | 72/72; 0 failures, errors, skips; exit 0 | `evidence/CP02/R1/execution/cp02-r1-final-complete-suite.junit.xml` |

Thirteen frozen source/test/fixture/qualification identities matched before and after the 65- and 72-node runs. The execution-summary SHA-256 is `329c74982f555b54b87ce2bff53bc2ac5066ea38b8be5fc0df32c679eee1e9e4`; the structured eight-campaign mutation-report SHA-256 is `17b6584015ca60137cfc3d79266a66deaf9981b16c04fc82e5ad631cd504735a`. Full node lists, commands, stdout/stderr, JUnit hashes, runtime probe, and source identities are under `evidence/CP02/R1/`.

## Handoff and publication boundary

The prepublication authenticated protected-ref snapshot is `evidence/CP02/PROTECTED_REFS_BEFORE_R1_PUBLICATION.txt` (SHA-256 `4cb2c51833907212716bcffc7d7c5b69fca01c18144d8542cb34653652f838c4`). At that readback, both `refs/heads/arena/f1a30657-agrisence` and `refs/heads/parallel/p7-g04-alerts-notifications` were at accepted CP01 `09c9a5cc4441e54886e920a12a42e2679e54b733`. The prepublication readback is a point-in-time record; any later scoped publication state must be read from `evidence/CP02/CP02_R1_PUBLICATION_READBACK.txt` when that record exists.

The pre-R1 CP02 manifest, sidecar, and verification record remain historical and byte-preserved. Directive 06 uses a separate `CP02_R1_*` manifest, sidecar, verification record, and `CURRENT_HANDOFF_MANIFEST.json` pointer. Publication is limited to the qualified increment on the execution branch, without force; the official P7 ref stays at accepted CP01 unless separately authorized. Candidate publication does not equal Independent Central acceptance. Consult `evidence/CP02/CP02_R1_MANIFEST_VERIFICATION.txt` and the publication readback record for the final artifact/ref outcomes.

No PR/merge, official P7 advancement, Central integration, canonical-runtime qualification, production operation, live notification, provider delivery, physical command, actuation, or physical qualification is claimed here.

## Directive 07 final recovery and publication preparation

**Review date:** 2026-12-14 UTC (system date). The Directive 07 preflight classified the workspace as `B_SOURCE_SURVIVED_RUNTIME_LOST`. The exact recovery delta was verified but not applied; the private qualification venv was absent. No CP02 suite or mutation campaign was re-executed during recovery. The D06 qualification records remain historical evidence, not fresh runs.

Before replacing the authoritative current R1 envelope, its 250-entry manifest, SHA-256 sidecar, verification receipt, and current pointer were copied byte-for-byte to `evidence/CP02/R1/historical/250-entry-pre-recovery/`. The original receipt is retained as a historical point-in-time receipt. Seven `.pyc` paths it referenced were absent; no bytecode or cache was recreated. The current manifest now uses lane-local packaging exclusions for generated/runtime caches, bytecode, temporary databases, virtual environments, sensitive-material paths, and the two recovery exports. Repository-level ignore rules are unchanged. The recovery exports remain untracked and excluded.

The packaging-only update to `cp02_manifest.py` is recorded separately from qualification: the historical 13-file before/after captures remain byte-preserved; the 12 non-manifest-tool source/test/fixture identities still match; no lifecycle or test source changed, and no fresh CP02 tests are claimed. D06 date references were checked against the system date and remain 2026-12-14 UTC.

A focused in-memory SQLite DDL probe confirmed that `CREATE TABLE IF NOT EXISTS` does not migrate a legacy global `interaction_id` primary key to `(interaction_id, scope_json)`. Existing databases with the old key therefore do not support scoped reuse of one opaque interaction ID. No migration or existing-data compatibility qualification was performed. The captured `mapping_source_version_bypass-mutant.stdout.txt` is preserved byte-for-byte (SHA-256 `270e02f6751678e61e21eb9640b7d6ab1b4ffe38cacdf730d307bd14623ad556`); its single trailing space at line 6 is part of the captured output and was not normalized.

The prepublication authenticated readback remained at CP01 for both execution and official P7 refs. Any authorized publication is limited to `refs/heads/arena/f1a30657-agrisence`, without force; official P7 must remain at `09c9a5cc4441e54886e920a12a42e2679e54b733`. CP02 Independent Central acceptance remains pending.
