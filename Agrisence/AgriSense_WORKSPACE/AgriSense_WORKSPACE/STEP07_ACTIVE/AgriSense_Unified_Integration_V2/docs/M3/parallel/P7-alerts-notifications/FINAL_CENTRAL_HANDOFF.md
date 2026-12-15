# P7 G04 Alerts & Notifications — CP05 Final Regression and Central Handoff

- **Directive:** 16
- **Checkpoint:** `P7_CP05_FINAL_REGRESSION_AND_CENTRAL_HANDOFF`
- **Arena session date:** 2026-12-14 UTC (sandbox evidence timestamps are retained as observed; no historical timestamp was rewritten)
- **Execution branch:** `arena/f1a30657-agrisence`
- **Disposition:** CP04 `ACCEPTED_BOUNDED`; CP05 bounded synthetic final-regression candidate, pending Independent Central review; General Central acceptance remains pending.

## 1. Decision snapshot

- The accepted CP04 baseline is commit `bf4883e76336ccb3c6ca07b33269916bffc1f87e`, tree `99c4df317ea970683d08772d05aacc795811299a`, parent `14a44313251e5cfb2ac00e548bca114ee672b403`. Directive 16 supplies the CP04 Independent Central disposition `ACCEPTED_BOUNDED`. The CP05 acceptance record documents that provenance; it is not a locally authored Independent Central decision or signature.
- The required fresh complete P7 regression passed **158/158**, with **0 failures, 0 errors, 0 skips**, and runner exit 0. This is bounded synthetic repository-suite evidence only.
- CP05 records all thirteen P7-T controls against the actual complete-run JUnit. Every row remains `PARTIAL_CANDIDATE_ONLY_NO_FULL_CONTROL_PASS`; the regression does not supply missing source systems, production contracts, authority, deployment, or physical tests.
- CP05 adds documentation and evidence only. The frozen P7 scripts, tests, fixtures, dependency configuration, and production/shared paths were not changed.
- The initial CP05 candidate commit `f55a58baab0e7caae69dfd3ffc92c622812578a2` (tree `7dd4834db6544a61e4073560bcd4ed9b7c190eb9`, parent accepted CP04) was published by normal non-force update to `refs/heads/arena/f1a30657-agrisence`. Authenticated remote readback verified that commit; at that readback the official P7 ref remained at accepted CP04 and `main` remained at `d80f903eb4d980c8e21d64447c31fc904f860a86`. `evidence/CP05/CP05_PUBLICATION_READBACK.json` records the exact observations. The later documentation-only closeout SHA is intentionally not embedded in this recursive handoff manifest; verify the live execution ref for the current head. No official P7 advancement is authorized.
- No CP05 or General Central acceptance is claimed. No full G04 integration, production operation, live notification, external exactly-once delivery, GPIO, physical actuation, or physical qualification is claimed.

## 2. Checkpoint chain, references, and scope

The CP01, CP02, CP03, partial CP04, D13, and accepted CP04 commit identities and parent links were checked against Git objects. Historical CP01–CP04 manifests were re-read from their respective checkpoint commits; all **1,509 manifest entries** reconcile to the actual path, mode, Git blob, byte length, and SHA-256 identities in those trees (560 unique blobs were content-hash checked). Their manifest digests and versioned pointers/sidecars are preserved. See `evidence/CP05/CP05_CHECKPOINT_CHAIN_AUDIT.json`.

Immediately before the initial CP05 publication, authenticated `git ls-remote` observed both the execution ref and official P7 ref at accepted CP04 `bf4883e76336ccb3c6ca07b33269916bffc1f87e`; `main` was `d80f903eb4d980c8e21d64447c31fc904f860a86`. The initial candidate was then published non-force to the existing execution ref only, and post-push readback verified execution head `f55a58baab0e7caae69dfd3ffc92c622812578a2` while the official P7 ref and `main` remained unchanged. The exact timestamp and ref identities are in `evidence/CP05/CP05_PUBLICATION_READBACK.json`. No official P7 advancement or `main` update is authorized.

Cumulative accepted-history path checks found 732 changed paths from the recorded base to CP04 and 281 from CP03 to CP04; **zero** fell outside the three authorized P7 roots:

- `docs/M3/parallel/P7-alerts-notifications/**`
- `scripts/parallel/p7_alerts_notifications/**`
- `tests/parallel/p7_alerts_notifications/**`

The two existing untracked R1 recovery patch sidecars remain unchanged, unstaged, excluded from the candidate, and excluded from the manifest. No recovery patch was applied. See the CP05 path allowlist and checkpoint audit.

## 3. Frozen executable subject and fresh regression

The runner and all 25 tracked files in the P7 scripts/tests/fixture namespaces were frozen by exact byte, Git blob, and mode reconciliation against accepted CP04. The freeze record was assembled after the single regression invocation; it explicitly records that chronology. The accepted CP04 commit was already the local HEAD for that run, no tracked source changes preceded it, and all frozen executable files still match that exact commit. No second complete run was made.

| Item | Result |
|---|---|
| Runner | `scripts/parallel/p7_alerts_notifications/run_tests.py`, SHA-256 recorded in `evidence/CP05/EXECUTABLE_SUBJECT_FREEZE.json` |
| Selection | Existing runner `--group complete` (dynamic `test_*.py` discovery) |
| Runtime | CPython 3.11.2, SQLite 3.40.1, OpenSSL 3.0.20, `rfc8785==0.1.4`; private bounded venv outside the repository; `PYTHONDONTWRITEBYTECODE=1` |
| Result | **158 passed; 0 failures; 0 errors; 0 skipped; exit 0** |
| JUnit | `evidence/CP05/qualification/complete-regression.junit.xml`; SHA-256 `c785d2522e075be2fa63497b98088876a3ca1891126b7042fe6167bedfe7b234`; suite runtime 4.400257 seconds |
| Per-module counts | adapter 22; R1 seams 23; CP02 lifecycle 20; CP02-R1 7; CP03 outbox 32; CP03-R1 10; CP04 indicators 44 |

**Evidence-capture note:** The sole full-suite invocation was initially run during read-only preflight, with JUnit written to `/tmp/p7-cp05-preflight-empty.xml` and suite name `cp05-preflight-count-only`. The exact JUnit bytes were copied into CP05 evidence without rewriting. The shell used `tail -20`, so full raw stdout/stderr were not persisted; the complete JUnit contains all 158 case outcomes and timings, and the captured runner summary reported 158/0/0/0 with exit 0. This capture limitation is recorded rather than repaired by a prohibited second full run. No retry occurred.

## 4. Causal evidence audit

The preserved CP04 D13 **8/8** and D14 additional **2/2** causal campaigns were audited, not rerun. The audit parsed all 30 baseline/mutant/restored JUnit records and checked the report-referenced stdout/stderr/JUnit bytes and hashes. Each campaign has a passing baseline, exactly one intended `AssertionError` in the mutant with zero mutant errors/skips, exact source restoration, and a passing restored target. See `evidence/CP05/CAUSAL_EVIDENCE_AUDIT.json` and the original immutable CP04 reports under `evidence/CP04/qualification/{D13,D14}/final/mutations/`.

This is an audit of the existing ten selected campaigns—not fresh CP05 mutation execution, exhaustive P7-T13 coverage, or production/integrated security evidence.

## 5. Thirteen-control coverage

`evidence/CP05/CP05_P7_T01_T13_COVERAGE.csv` contains one row per authoritative P7-T control, exact mapped regression nodes, JUnit inclusion/result, and the unexecuted predicates and external gates. All listed nodes are present and passing in the fresh 158-node complete JUnit. `REQUIREMENT_MATRIX.csv` carries the CP05 regression evidence for all thirteen rows; the D14 semantic crosswalk remains preserved at `evidence/CP04/CP04_P7_T01_T13_CROSSWALK.md`.

The regression provides partial local candidate evidence only. Sensor measurements, source/model behavior, accepted policy and authority, deployed workers/clients, provider/live-delivery behavior, authoritative P6 receipts, device outputs, and physical operation remain out of scope or unqualified. No P7-T or full P7/G04 control is promoted to accepted.

## 6. Versioned interfaces and Central adoption

CP05 introduces **no executable interface or wire-contract change**. Current local interface versions and their scope are recorded in `INTERFACE_REGISTER.md`:

- CP02 synthetic lifecycle/event/interaction/recovery policy: local fixture schemas under `p7-cp02-.../1`; disposable SQLite schema v1 only.
- CP03 synthetic outbox: schema/policy v2, retry v1, transition handoff v1, delivery-attempt v1, provider receipt v1, and synthetic delivery-confirmation v1. This is not a deployed worker or live provider contract.
- CP04 synthetic indicator policy and required-health policy v2; severity mapping v1; capture descriptor v1; upload-attempt fixture v1; synthetic P6 receipt fixture v2. `p2-g04-proposed/1.0.0` remains a proposal label, not an adopted P2 contract.
- P2/P4 production contracts remain pending adoption. The accepted P6 durable receipt contract is a required Central dependency; CP04's `P6ReceiptFixture` v2 is synthetic evidence and cannot substitute for it.

Follow the ordered gates in `evidence/CP05/CENTRAL_ADOPTION_PLAN.md`. Contract owner approval, version/digest pins, production authority, C23 interoperability, C29 deployed worker/client independence, data migration, canonical runtime, live-delivery semantics, and physical qualification are separate gates. This handoff does not start or approve them.

## 7. Independent review requested

Independent Central should review the accepted CP04 baseline and CP05 chain/manifests, verify the 158-node JUnit and its capture limitation against the frozen accepted subject, examine the thirteen-control coverage and ten historical mutation triplets, and issue a separate CP05 disposition. Any CP05 acceptance must remain bounded to the submitted synthetic evidence. General Central acceptance and full G04 integration require their own contract/adoption and qualification decisions. Only Independent Central may advance the official P7 ref; this CP05 candidate does not authorize or request that advancement.

## 8. Evidence index

Start at `evidence/CP05/CP05_EVIDENCE_INDEX.md`. The authoritative lane manifest is `HANDOFF_MANIFEST.json`; the versioned CP05 copy, SHA-256 sidecar, current pointer, and verification receipt are under `evidence/CP05/`.
