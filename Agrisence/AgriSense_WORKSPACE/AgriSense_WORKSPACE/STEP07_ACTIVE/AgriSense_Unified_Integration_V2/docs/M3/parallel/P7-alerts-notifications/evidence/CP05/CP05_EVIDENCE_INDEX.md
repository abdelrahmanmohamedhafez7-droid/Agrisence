# CP05 evidence index

- **Checkpoint:** `P7_CP05_FINAL_REGRESSION_AND_CENTRAL_HANDOFF`
- **Status:** bounded synthetic candidate; CP05 and General Central acceptance pending independent review.
- **Accepted baseline:** CP04 `ACCEPTED_BOUNDED`, head `bf4883e76336ccb3c6ca07b33269916bffc1f87e`.
- **Publication state:** Initial CP05 candidate `f55a58baab0e7caae69dfd3ffc92c622812578a2` was pushed non-force to the execution ref only and verified by authenticated remote readback. The official P7 ref remained at accepted CP04 and `main` remained unchanged at that readback. The later documentation-only closeout refresh records the receipt and updated manifest; its latest ref identity is verified out-of-band rather than embedded recursively.

| Evidence | Purpose / identity |
|---|---|
| `CP04_ACCEPTANCE_RECORD.json` | Records the supplied CP04 `ACCEPTED_BOUNDED` disposition and provenance; explicitly distinguishes the task-provided disposition from a locally signed acceptance artifact. |
| `CP05_CHECKPOINT_CHAIN_AUDIT.json` | CP01–CP04 commit/parent/tree chain, actual historical manifest verification, namespace scope, accepted-CP04 refs, and preserved recovery-sidecar identities. |
| `CP05_PUBLICATION_READBACK.json` | Authenticated remote readback of initial candidate `f55a58baab0e7caae69dfd3ffc92c622812578a2`; verifies the execution ref while official P7 and `main` remain unchanged at their recorded heads. |
| `EXECUTABLE_SUBJECT_FREEZE.json` | Hash/mode/blob inventory of all 25 P7 script/test/fixture files at accepted CP04, bounded runtime, and the post-run identity-reconciliation chronology. |
| `qualification/complete-regression.junit.xml` | Full 158-test JUnit output, copied byte-identically from the only fresh complete runner invocation; SHA-256 `c785d2522e075be2fa63497b98088876a3ca1891126b7042fe6167bedfe7b234`. |
| `qualification/qualification.json` | 158/158 result, zero failures/errors/skips, runtime, selected group and the explicit stdout-tail capture limitation. |
| `qualification/complete-regression-command.txt` | Exact complete-regression invocation and provenance; the original JUnit suite label was not rewritten. |
| `CAUSAL_EVIDENCE_AUDIT.json` | Read-only audit of CP04 D13 8/8 and D14 2/2 preserved baseline/mutant/restored evidence; no mutation campaign rerun. |
| `CP05_P7_T01_T13_COVERAGE.csv` | One row per P7-T control, actual complete-suite nodes/results, retained partial disposition, and remaining gaps. |
| `CENTRAL_ADOPTION_PLAN.md` | Ordered contract, authority, integration, qualification, Independent Central, and separate production/physical gates. |
| `historical/CP01_R1_ROOT_HANDOFF_MANIFEST.json` | Byte-identical archive of the CP01-R1 root manifest before the root path is updated to CP05. |
| `historical/STATUS_D14.md`, `historical/STATUS_D14.json` | Byte-identical pre-CP05 status snapshots, retained before current status updates. |
| `CP05_FINAL_HANDOFF_MANIFEST.json` | Versioned CP05 payload manifest; the root `HANDOFF_MANIFEST.json` is the authoritative lane-level copy. |
| `CP05_FINAL_HANDOFF_MANIFEST_SHA256.txt` | SHA-256 sidecar for the versioned CP05 manifest. |
| `CURRENT_HANDOFF_MANIFEST.json` | CP05-local current-manifest pointer. |
| `CP05_MANIFEST_VERIFICATION.json` | Verification receipt for payload file paths, sizes, SHA-256/Git blobs/modes, namespace digests, and exclusions. |

## Qualification and publication limits

The complete regression was run once on the accepted CP04 subject, under the existing bounded runner and private environment. Its JUnit has all 158 cases; the raw full stdout/stderr was not retained because the shell displayed only `tail -20`. No second complete run or historical D13/D14 mutation rerun was made. The full P7-T controls remain partial. The two R1 recovery patch sidecars remain untracked, unchanged, unstaged, and unpublished. This package does not assert canonical runtime, Central integration, production authority, live provider delivery, external exactly-once delivery, migration compatibility, GPIO, or physical qualification.
