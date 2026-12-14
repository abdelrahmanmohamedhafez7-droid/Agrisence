# P8 CP01-R1 — Bounded correction and published candidate

**Directive / checkpoint:** 02 / `P8_CP01_R1`
**Disposition:** `P8_CP01_R1_PUBLISHED_PENDING_INDEPENDENT_REVIEW`
**Execution ref:** `refs/heads/arena/21be6054-agrisence`
**First published candidate commit/tree/parent:** `e2887e95fa8d837f8c0a62874bb6c46e3652074f` / `77358d04697244f796fdf6115431ebc8cd532e2e` / `3649cc69e16ecd49d80ca08a0bf806738a1f888f`
**Official P8 ref:** remains `3649cc69e16ecd49d80ca08a0bf806738a1f888f`; not advanced.
**CP01 formal acceptance:** not granted. **CP02:** unauthorized.

## Corrections, preservation and evidence

The pre-R1 33-file candidate was preserved in `evidence/P8-CP01-R1/pre_r1_candidate_snapshot.tar`, with exact per-file hashes in its JSON index. All seven transferred-omission logs were recovered with the required exact byte lengths and SHA256 values. Their omission was explained by the active backend `.gitignore` rule `*.log`; only those authorized verified logs were explicitly force-staged. No ignore rule was modified.

R1-C01 now rejects duplicate test record IDs, duplicate node IDs even under different record IDs, and empty/malformed node IDs. R1-C02 binds production validation to fixed trusted constants for the authorized repository name and ID; synthetic fixtures require explicit trusted identities. Production validation enforces exact M5-01..05 rows.

The 28-test isolated suite passed (0 failures/errors/skips); six isolated causal controls passed; production validation verified all 110 source records, 15 subjects, 17 ref bindings, 28 unique test nodes, and the five required M5 rows against local Git objects. Local object identity is distinct from authenticated remote ownership evidence.

## Actual publication and readback

Directive 02's non-force push succeeded. Authenticated GitHub API ref and commit readback and `git ls-remote` matched the first candidate commit and tree. The authenticated recursive GitHub tree was not truncated and contained exactly the 47 candidate blobs; all 45 manifest-listed blob IDs matched the published commit and the two manifest exclusions were the manifest itself and separate digest receipt. See `evidence/P8-CP01-R1/publication_observation.json`. A follow-up receipt/status commit persists this publication observation on the same execution ref as a normal fast-forward update.

The official P8 ref remains unchanged. No merge, main update, production deployment, native recovery, hardware actuation, or CP02 execution occurred. Independent CP01-R1 review remains pending.

## Qualification and provenance limits

The original Dec 11 master handoff was not recovered and its supplied SHA256 remains unverified. M5 requirement text remains attributed to Directive 01. The entry receipt's historical worktree-cleanliness claim remains **UNVERIFIED**; the separate immutable base-tree queries established the three P8 namespaces were absent at the base commit.

Pre-publication and post-publication protected-ref comparisons show no protected ref was modified by this session. P5 advanced externally before the captured pre-push baseline; that movement is documented and not attributed to P8.
