# P7 G04 Alerts & Notifications — Directive 16 CP05 final regression and Central handoff

- **Current checkpoint:** `P7_CP05_FINAL_REGRESSION_AND_CENTRAL_HANDOFF`
- **Current disposition:** CP04 is `ACCEPTED_BOUNDED` at `bf4883e76336ccb3c6ca07b33269916bffc1f87e`. The CP05 bounded synthetic complete regression passed **158/158** with 0 failures, 0 errors, 0 skips, and exit 0; CP05 acceptance remains pending Independent Central review. General Central acceptance and integrated G04 acceptance remain pending.
- **Execution branch/ref:** `arena/f1a30657-agrisence` / `refs/heads/arena/f1a30657-agrisence`; CP05 descends from accepted CP04. Initial candidate `f55a58baab0e7caae69dfd3ffc92c622812578a2` was published by normal non-force update to this execution ref only, and authenticated `git ls-remote` readback verified it. At that readback, official P7 remained at accepted CP04 `bf4883e76336ccb3c6ca07b33269916bffc1f87e` and `main` at `d80f903eb4d980c8e21d64447c31fc904f860a86`. The final documentation-only closeout SHA is intentionally not embedded to avoid self-reference; verify the live execution ref for its exact current head. The official P7 ref must not advance.

**Regression subject and evidence:** the complete P7 script/test/fixture subject (25 tracked files) is frozen against the accepted CP04 commit/tree and byte/blob/mode reconciled after the sole fresh complete run. JUnit is `evidence/CP05/qualification/complete-regression.junit.xml` (158/158; SHA-256 `c785d2522e075be2fa63497b98088876a3ca1891126b7042fe6167bedfe7b234`). The suite ran in CPython 3.11.2 with SQLite 3.40.1, OpenSSL 3.0.20, `rfc8785==0.1.4`, and `PYTHONDONTWRITEBYTECODE=1`. The run occurred once; its actual suite label `cp05-preflight-count-only` and the fact that full stdout/stderr were not retained (only `tail -20` was shown) are explicitly recorded. The full JUnit was preserved byte-identically; no retry or rerun was made.

**Historical causal evidence:** CP04 D13’s 8 campaigns and D14’s 2 additional campaigns were audited from preserved baseline/mutant/restored JUnit and raw output hashes; 10/10 met their recorded one-assertion-failure/exact-restore shape. They were not rerun for CP05. See `evidence/CP05/CAUSAL_EVIDENCE_AUDIT.json`.

**Thirteen-control coverage:** `evidence/CP05/CP05_P7_T01_T13_COVERAGE.csv` maps each authoritative P7-T01–T13 row to complete-suite nodes and unexecuted requirements. Every row remains `PARTIAL_CANDIDATE_ONLY_NO_FULL_CONTROL_PASS`; no full P7/G04 acceptance is inferred.

**Accepted chain and manifest:** `evidence/CP05/CP05_CHECKPOINT_CHAIN_AUDIT.json` verifies the CP01–CP04 commit chain and historical manifests against actual refs/trees. The final authoritative lane manifest is `HANDOFF_MANIFEST.json`; the versioned CP05 manifest, sidecar, pointer, and verification receipt are under `evidence/CP05/`. Both untracked R1 recovery sidecars remain preserved, unstaged, and excluded.

**Boundary and open gates:** CP05 adds documentation/evidence only; P7 scripts, tests, fixtures, production paths, dependency files, migrations, and other lanes are unchanged. P2/P4 production contracts remain pending adoption; an accepted P6 durable receipt contract is required; production principal/recipient authority is not established; C23 inference interoperability and C29 deployed worker/client independence remain open. Existing-data migration, canonical runtime, live provider/external exactly-once delivery, and physical qualification remain unestablished. No Central integration, production operation, live notification, GPIO, or physical actuation is claimed.

**Review status:** CP05 and General Central acceptance remain pending independent review. The ordered adoption plan is `evidence/CP05/CENTRAL_ADOPTION_PLAN.md`. Only Independent Central may advance the official P7 ref.

## Historical Directive 14 CP04 status snapshot (retained byte-for-byte in `evidence/CP05/historical/STATUS_D14.md`)

The following status was current at the D14 snapshot and is retained as history. Its CP04-pending-review and prepublication-ref statements are not the current Directive 16 disposition.

# P7 G04 Alerts & Notifications — Directive 14 CP04 traceability-closure status

**Checkpoint:** `P7_CP04_FINAL_CONTROL_TRACEABILITY_CLOSURE`

**Status:** D14 semantic crosswalks and the 75-row requirement matrix are locally verified. The D14 evidence envelope contains 44/44 focused CP04 tests, 158/158 dynamically discovered regression tests, two additional causal mutation campaigns, and a verified 727-entry handoff manifest. CP04 remains a bounded synthetic candidate pending Independent Central review. The manifest is local/prepublication only: no commit, push, or publication was performed.

**As-of:** 2026-12-14 UTC (Arena session date). Sandbox observations use their recorded 2026-12-15 timestamps; no evidence was re-dated.

**Execution branch/ref:** `arena/f1a30657-agrisence` / `refs/heads/arena/f1a30657-agrisence`. The published D13 candidate `14a44313251e5cfb2ac00e548bca114ee672b403` remains the immutable base/ancestor; D14 working changes are uncommitted.

**Authenticated prepublication refs:** execution `14a44313251e5cfb2ac00e548bca114ee672b403`; official P7 `aebf94ddf6d4da34532708b4d9648c22bdb2446e`; main `d80f903eb4d980c8e21d64447c31fc904f860a86`. The authenticated readback and timestamp are embedded in the local D14 manifest.

**Accepted baseline:** CP03 `ACCEPTED_BOUNDED` at head `aebf94ddf6d4da34532708b4d9648c22bdb2446e`, tree `31ab7318f50d58f42d1148df88b0121328fc33bf`. The local `evidence/CP03/INDEPENDENT_CENTRAL_ACCEPTANCE.json` is a hash-checked transcription of supplied bounded facts, not itself an independent decision.

**Official P7 hold:** `refs/heads/parallel/p7-g04-alerts-notifications` remains at accepted CP03; `main` is unchanged. No publication occurred; any future publication remains scoped to the existing execution ref.

**D14 evidence:** CP04 focused **44/44**, dynamically discovered complete regression **158/158**, and two additional causal campaigns **2/2**, all with zero failures/errors/skips and exit 0. D14 source freeze, JUnit, command/log, mutation report, and qualification records are under `evidence/CP04/qualification/D14/final/`. The published D13 results (**39/39**, **153/153**, **8/8**) remain historical and byte-preserved; they are not represented as D14 evidence.

**Traceability:** CP04-C01–C30 are mapped to local predicates and actual test nodes in `evidence/CP04/CP04_C01_C30_CROSSWALK.md`; P7-T01–T13 remain partial candidate seams in `evidence/CP04/CP04_P7_T01_T13_CROSSWALK.md`. `REQUIREMENT_MATRIX.csv` contains 30 CP04 and 13 P7-T D14 evidence mappings. CP04 acceptance and P7-T full-control acceptance are not claimed.

**Manifest/current pointer:** `evidence/CP04/CP04_FINAL_HANDOFF_MANIFEST.json`, sidecar `CP04_FINAL_HANDOFF_MANIFEST_SHA256.txt`, pointer `CURRENT_HANDOFF_MANIFEST.json`, and verifier receipt `CP04_MANIFEST_VERIFICATION.json`. The CP03 pointer and historical evidence remain separate and unchanged; both R1 recovery patch sidecars are identity-checked, preserved, unstaged, and excluded from the CP04 payload.

**Limitations/non-claims:** synthetic candidate only; CP04 acceptance remains pending Independent Central review. P2/P4 G04 materials remain proposals; P6's authoritative receipt contract, production authority, migration, canonical runtime, and physical qualification are unestablished/not qualified. No P7-T full-control acceptance, production operation, CP05, Central integration, live provider/notification route, GPIO, or physical actuation is claimed or started.

## Historical Directive 13 status snapshot (retained, not current)

The following top-level status was the point-in-time D13 candidate record. Its historical counts, identities, and scope are retained as authored; the current D14 record above supersedes it for the local worktree.

# P7 G04 Alerts & Notifications — Directive 13 CP04 finite-closure status

**Checkpoint:** `P7_CP04_FINAL_FINITE_CLOSURE`

**Status:** CP04 bounded synthetic candidate, crosswalks, 695-entry manifest/current pointer, and staged identity/scope verification are PASS. The verifier receipt is `evidence/CP04/CP04_MANIFEST_VERIFICATION.json`; publication is limited to the existing execution ref. CP04 independent review is pending.

**As-of:** 2026-12-14 UTC (Arena session date). Sandbox observations use their recorded 2026-12-15 timestamps; no evidence was re-dated.

**Execution branch/ref:** `arena/f1a30657-agrisence` / `refs/heads/arena/f1a30657-agrisence`; candidate ancestry continues from published partial checkpoint `3d6739aa419eecf0a1e941ab22276886dc58a6b8`, parent `aebf94ddf6d4da34532708b4d9648c22bdb2446e`.

**Authenticated prepublication refs:** execution `3d6739aa419eecf0a1e941ab22276886dc58a6b8`; official P7 `aebf94ddf6d4da34532708b4d9648c22bdb2446e`; main `d80f903eb4d980c8e21d64447c31fc904f860a86`. The final live readback and timestamp are captured in the CP04 manifest.

**Accepted baseline:** CP03 `ACCEPTED_BOUNDED` at head `aebf94ddf6d4da34532708b4d9648c22bdb2446e`, tree `31ab7318f50d58f42d1148df88b0121328fc33bf`. The local `evidence/CP03/INDEPENDENT_CENTRAL_ACCEPTANCE.json` is a hash-checked transcription of supplied bounded facts, not itself an independent decision.

**Official P7 hold:** `refs/heads/parallel/p7-g04-alerts-notifications` remains at accepted CP03; `main` is unchanged. CP04 work is scoped to the existing execution ref only.

**Final-subject evidence:** CP04 focused **39/39**, dynamically discovered complete regression **153/153**, and causal mutations **8/8**, with zero failures/errors/skips and exit 0. Source freeze and fresh evidence are under `evidence/CP04/qualification/D13/final/`.

**Crosswalks and matrix:** CP04-C01–C30, synthetic upload-attempt controls A–H, and P7-T01–T13 are crosswalked in `evidence/CP04/`; `REQUIREMENT_MATRIX.csv` contains 30 CP04 and 13 P7-T rows. P7-T remains partial candidate coverage only, not full-control acceptance.

**Finite causal correction:** attempt evidence is explicitly synthetic/versioned and bound to attempt, capture, complete scope, descriptor fingerprint, proposal outcome, and timestamps; a separate correlated synthetic receipt is mandatory. P4 outcome labels are not adopted as P6/F01 wire states. Preserve red/critical priority, two-second logical yellow, duplicate suppression, and schema-v1 refusal without migration.

**Manifest/current pointer:** `evidence/CP04/CP04_FINAL_HANDOFF_MANIFEST.json`, sidecar `CP04_FINAL_HANDOFF_MANIFEST_SHA256.txt`, pointer `CURRENT_HANDOFF_MANIFEST.json`, and verifier receipt `CP04_MANIFEST_VERIFICATION.json`. The CP03 pointer and historical evidence remain separate and unchanged; both R1 recovery patch sidecars are preserved but excluded from the CP04 payload and publication.

**Non-claims:** no CP04 acceptance, full P7/G04 acceptance, production operation, CP05, Central integration, route/worker/scheduler, migration, provider/live notification, GPIO, or physical actuation.

## Historical CP03-R1 status snapshot (retained, not current)

The following CP03-R1 status narrative is preserved as history. Current CP03 acceptance, CP04 qualification, and local publication status are stated in the Directive 14 summary above and in the CP04 evidence envelope.

# P7 G04 Alerts & Notifications — CP03-R1 bounded candidate status

**Checkpoint:** `P7_CP03_R1_FINAL_RECOVERY_AND_PUBLICATION` (qualification checkpoint: `P7_CP03_R1_FINITE_CORRECTION`)
**Status:** CP03-R1 bounded synthetic candidate published on the execution branch; Independent Central review remains pending.
**As-of:** 2026-12-14 UTC (Arena session date). The preserved qualification timestamp is `2026-12-15T09:48:36Z`; the sandbox clock was observed on 2026-12-15. The date discrepancy is recorded as provenance and no historical timestamp was rewritten.
**Execution branch:** `arena/f1a30657-agrisence`
**CP03 entry HEAD/tree:** `9f73e248a72a3a0bb839b9f2a9ec2f62133d9d1f` / `0086123917985ec164203509098498151d20c15b`
**CP02 Independent Central disposition:** `ACCEPTED_BOUNDED`; durable record `evidence/CP02/INDEPENDENT_CENTRAL_ACCEPTANCE.json`.
**CP03 Independent Central disposition:** pending; no CP03 acceptance is claimed.
**CP03-R1 handoff:** `evidence/CP03/CP03_R1_HANDOFF_MANIFEST.json`; its CP03-local current pointer is `evidence/CP03/CURRENT_HANDOFF_MANIFEST.json`. The CP02-local pointer and accepted CP02 manifest remain unchanged.
**Publication boundary:** D10 published only to `refs/heads/arena/f1a30657-agrisence`, without force. Authenticated post-push readback verified the execution ref; official `refs/heads/parallel/p7-g04-alerts-notifications` remains at accepted CP02 `9f73e248a72a3a0bb839b9f2a9ec2f62133d9d1f`.

## Directive 10 — final recovery, verification, and scoped publication

The D10 preflight classified the workspace `SOURCE_AND_RUNTIME_SURVIVED`. All eight D09-frozen source identities remained exact, the approved private runtime was still present, and the attached recovery delta was verified but neither copied into the repository nor applied. The historical qualification was reused; Directive 10 did **not** rerun tests or mutation campaigns.

R1-01 through R1-05 were checked against the frozen test source, the preserved dedicated 10/10 JUnit, and the preserved dynamically discovered 114/114 JUnit. All ten named R1 control tests occur in both JUnit records. The five R1-specific causal mutants each have a passing baseline, exactly one intended `AssertionError`, exact source restoration, and a passing restored run; all 15 phase JUnit records were parsed without executing tests. The original 11/11 qualification campaign and raw failure evidence remain preserved.

The lane-local manifest utility verified the qualification/source-freeze/mutation-report hashes, all eight frozen source identities, the 33 mutation phase reports, current documentation identities, and the three authorized namespace inventories. The authoritative CP03-R1 manifest, SHA-256 sidecar, verifier receipt, and CP03-specific pointer are under `evidence/CP03/`. Its payload inventory excludes the current recursive manifest envelope and the two verified recovery patch sidecars; it also filters generated caches/bytecode, database files and SQLite sidecars, virtual environments/runtime caches, and credential/sensitive-material paths. Raw captured logs were not normalized, repository-level ignore rules were not changed, and all changed paths were confined to the authorized docs/scripts/tests subtrees.

The normal non-force publication advanced only the execution ref. The official P7 ref remains at accepted CP02, and the CP02 `CURRENT_HANDOFF_MANIFEST.json` still points to the historical CP02-R1 manifest with SHA-256 `709e033c8e0c4d2c8ed768c36a6d69c3782c5075b19408d624ebe9d0ee69b1f0`. CP03 acceptance remains pending Independent Central review. This publication is not full P7/G04 acceptance, Central integration, production or canonical-runtime qualification, live delivery, exactly-once delivery, or physical qualification; CP04/CP05 remain unstarted.

The Arena session date is retained as 2026-12-14 UTC. The container clock and historical qualification report show 2026-12-15 UTC; both facts are recorded without re-dating the evidence. D10 completed packaging and remote ref verification, not a fresh qualification.

## CP01 disposition and authority boundary

Independent Central accepted CP01-R1 as `ACCEPTED_BOUNDED` for its isolated, non-dispatchable evidence-proposal and synthetic-scope comparison seams only. See `evidence/CP01/INDEPENDENT_CENTRAL_ACCEPTANCE.json`; Central reviewed the evidence but did not rerun the 45-node suite. CP01 acceptance is not full P7/G04 acceptance.

Directive 05 authorized the bounded CP02 candidate; Directive 06 authorized its finite corrections; Directive 08 records Independent Central's bounded CP02 acceptance and authorizes CP03 implementation. CP03 adds only an isolated, create-new-only synthetic SQLite outbox candidate and bounded tests. It does not establish production source contracts, lifecycle/recipient/retry policy, principal or tenant authority, shared storage, freshness/recovery authority, route, production worker/scheduler, external provider, delivery, physical behavior, or full-control acceptance. CP03 remains pending independent review; CP04/CP05 remain unstarted.

## Directive 08 CP02 acceptance and initial CP03 bounded qualification — historical snapshot

Independent Central's bounded CP02 acceptance and guarded official publication are recorded at `evidence/CP02/INDEPENDENT_CENTRAL_ACCEPTANCE.json`. The surviving `CP02_R1_PUBLICATION_READBACK.txt` remains byte-preserved as an earlier 2026-12-14 pre-guarded-publication snapshot; it is not the later post-update readback and is not re-dated.

CP03 implements the isolated synthetic outbox described in `evidence/CP03/CP03_DESIGN.md`. Fresh bounded qualification passed C01–C32 **32/32**, reran the preserved CP01/CP02 regression **72/72**, passed six causal mutations **6/6**, and passed final complete discovery **104/104**, all with zero failures/errors/skips and exit 0. JUnit, stdout/stderr, runtime identity, mutation logs, and source hashes are in `evidence/CP03/execution/` and `evidence/CP03/mutations/`; P7-T01–T13 disposition is in `evidence/CP03/CP03_P7_T01_T13_CROSSWALK.md`.

At the Directive 08 historical snapshot, the last authenticated ref observation before CP03 work (2026-12-15T09:01:34Z) recorded both execution and official P7 refs at accepted CP02 head `9f73e248a72a3a0bb839b9f2a9ec2f62133d9d1f`; no later remote observation or CP03 publication had then been recorded. Directive 10 publication and readback are documented at the top of this status. CP03 remains pending Independent Central review. Candidate scope remains synthetic and disposable: no shared migration, existing-data adoption, production identity/recipient authority, external provider/network, production worker/scheduler, cross-database atomicity, exactly-once delivery, live notification, or physical operation. CP04 indicators and buzzer work have not started. P2 G04 contracts remain mock-only proposals; P5 storage/migration, A5 offline tooling, and the pinned A6 ref were reviewed only as separate bounded/unavailable sources, not adopted as P7 authority.

## Directive 06 corrections

The finite correction set binds mappings to exact source family/ref/version/blob/provenance; separates producer event IDs from fixture source-clock identities; refuses to order lifecycle evidence across unrelated clocks; checks source-observation, receipt, processing, and trusted-simulation time consistency before lifecycle effects; applies all five synthetic scope dimensions to consumer reads and aggregates; and separates camera receipt/missing inference from a distinct completed synthetic inference fixture. Interaction IDs are scoped to the complete synthetic scope, avoiding cross-scope ID collisions as an existence probe. The detailed controls and limits are in `evidence/CP02/CP02_P7_T01_T13_CROSSWALK.md` and the Directive 06 addendum in `evidence/R1/R1_SOURCE_COVERAGE_MATRIX.md`.

## Directive 06 historical CP02-R1 qualification (not fresh CP03 evidence)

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

## Directive 06 prepublication boundary (historical snapshot)

The statements in this section are point-in-time Directive 06 facts and are superseded for current status by the Directive 08 section above. The D06 prepublication authenticated protected-ref snapshot is `evidence/CP02/PROTECTED_REFS_BEFORE_R1_PUBLICATION.txt` (SHA-256 `4cb2c51833907212716bcffc7d7c5b69fca01c18144d8542cb34653652f838c4`). At that readback, both `refs/heads/arena/f1a30657-agrisence` and `refs/heads/parallel/p7-g04-alerts-notifications` were at accepted CP01 `09c9a5cc4441e54886e920a12a42e2679e54b733`. This was a point-in-time prepublication record; subsequent CP02 acceptance and guarded publication are documented separately in the Directive 08 records above.

The pre-R1 CP02 manifest, sidecar, and verification record were retained as historical artifacts. For D06, a separate `CP02_R1_*` manifest, sidecar, verification record, and `CURRENT_HANDOFF_MANIFEST.json` pointer were used. D06's authorized publication scope was the qualified execution-branch increment, without force; at the D06 snapshot the official P7 ref was held at accepted CP01. Candidate publication did not itself equal Independent Central acceptance. The D06 artifact and ref outcomes are recorded in `evidence/CP02/CP02_R1_MANIFEST_VERIFICATION.txt` and the contemporaneous publication record; the historical `CP02_R1_PUBLICATION_READBACK.txt` is not the later guarded-publication observation.

The D06 status snapshot made no claim of PR/merge, official-ref advancement, Central integration, canonical-runtime qualification, production operation, live notification/provider delivery, physical command/actuation, or physical qualification. The later CP02 guarded publication is separately documented above; CP03 itself has not been committed or published, and no post-CP03 ref readback is recorded.

## Directive 07 final recovery and publication preparation (historical snapshot)

The following records Directive 07's state before the separate bounded CP02 acceptance and guarded official publication; it is not the current ref or acceptance status. **Review date:** 2026-12-14 UTC (system date). The Directive 07 preflight classified the workspace as `B_SOURCE_SURVIVED_RUNTIME_LOST`. The exact recovery delta was verified but not applied; the private qualification venv was absent. No CP02 suite or mutation campaign was re-executed during recovery. The D06 qualification records remain historical evidence, not fresh runs.

Before replacing the authoritative R1 envelope at that time, its 250-entry manifest, SHA-256 sidecar, verification receipt, and current pointer were copied byte-for-byte to `evidence/CP02/R1/historical/250-entry-pre-recovery/`. The original receipt was retained as a historical point-in-time receipt. Seven `.pyc` paths it referenced were absent; no bytecode or cache was recreated. The replacement R1 manifest used lane-local packaging exclusions for generated/runtime caches, bytecode, temporary databases, virtual environments, sensitive-material paths, and the two recovery exports. Repository-level ignore rules were unchanged; the recovery exports were kept untracked and excluded from that publication envelope.

The packaging-only update to `cp02_manifest.py` was recorded separately from qualification: the historical 13-file before/after captures were byte-preserved; the 12 non-manifest-tool source/test/fixture identities matched; no lifecycle or test source changed, and no fresh CP02 tests were claimed at that point. D06 date references were recorded as 2026-12-14 UTC.

A focused in-memory SQLite DDL probe confirmed that `CREATE TABLE IF NOT EXISTS` does not migrate a legacy global `interaction_id` primary key to `(interaction_id, scope_json)`. Existing databases with the old key therefore do not support scoped reuse of one opaque interaction ID. No migration or existing-data compatibility qualification was performed. The captured `mapping_source_version_bypass-mutant.stdout.txt` is preserved byte-for-byte (SHA-256 `270e02f6751678e61e21eb9640b7d6ab1b4ffe38cacdf730d307bd14623ad556`); its single trailing space at line 6 is part of the captured output and was not normalized.

The D07 prepublication authenticated readback recorded both execution and official P7 refs at CP01. At that snapshot, CP02 Independent Central acceptance was pending and only the execution-branch publication was authorized without force. Directive 08 later recorded CP02 `ACCEPTED_BOUNDED` and its guarded official publication. The CP03 candidate remains pending separate Independent Central review; see the current summary above for the last authenticated pre-CP03 ref observation.

## Directive 09 CP03-R1 finite correction — qualification snapshot before Directive 10

CP03-R1 adds only finite, synthetic corrections to the isolated CP03 outbox: exact CP02 source-derived audit/event/projection binding; deterministic content-bound versioned synthetic delivery-confirmation evidence; schema guards requiring confirmation for the fixture-only `DELIVERED` projection; provider-result timing bounded by claim, dispatch authorization, and lease; pre-dispatch cancellation with history preservation and lease-generation fencing; post-dispatch uncertainty; and recipient-facing fixture reads requiring a separate active, scope-bound principal/recipient `read_notifications` grant. These are not production source, principal, recipient, G04 policy, or provider contracts.

Fresh bounded qualification ran with `PYTHONDONTWRITEBYTECODE=1` using `/tmp/p7-cp03-bounded/venv/bin/python` (CPython 3.11.2, SQLite 3.40.1, OpenSSL 3.0.20, `rfc8785==0.1.4`; approved wheel SHA-256 `520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48`). CP03 controls passed **32/32**, preserved CP01/CP02 passed **72/72**, CP03-R1 controls passed **10/10**, eleven causal mutations passed **11/11**, and dynamically discovered complete testing passed **114/114**. Every test suite had zero failures, errors, and skips and exit 0; every mutant produced one intended assertion-only failure and the source restored byte-identically. Eight source/test identities matched before and after mutation restore and final complete discovery.

Current execution evidence: `evidence/CP03/R1/execution/qualification.json`; static syntax/diff/schema/source-identity checks: `evidence/CP03/R1/execution/static_checks.json`; current mutation evidence: `evidence/CP03/R1/mutations/mutation-report.json` (SHA-256 `6d2e412cd645b8270545f7e5082e9439a045ee88af6aaf8089b939244ca11eb8`). Current JUnit hashes are in the structured qualification report and `evidence/CP03/CP03_P7_T01_T13_CROSSWALK.md`. Postqualification documentation/evidence hashes, including `CHANGELOG.md` and `STATUS.md`, are in `evidence/CP03/R1/recovery/current_hashes.json`; the earlier preflight remains preserved as a historical snapshot with stale source hashes. The initial D08 104-node/six-mutation result is historical and preserved separately.

At the D09 qualification snapshot, the execution record's timestamp was retained verbatim and was one UTC day later than the Arena session date. The absence of a CP03 manifest, commit, push, or post-CP03 ref readback described that D09 snapshot only; Directive 10 recovery, manifest creation, scoped publication, and remote readback are recorded above. CP03 Independent Central acceptance remains pending, and official P7 remains at accepted CP02. No CP04/CP05, production operation, live delivery, or physical behavior has started.
