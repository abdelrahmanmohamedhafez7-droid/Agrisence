# P3-01 Changelog

Chronological record of changes inside `docs/M3/parallel/P3-engineering-gui/`.
Entries are grouped by authoring phase; each phase lists the artefacts it
produced and the reason.

## Phase 0 — Entry verification (no files written)

Before any artefact was authored, the checkpoint re-verified the live repository
state: remote URL, branch, HEAD, tree, parent, worktree cleanliness, shallowness,
and the remote head inventory. The checkout was shallow at entry; one
non-destructive `git fetch --deepen=1 origin` was required to resolve `HEAD^`.
No history was rewritten.

Outcome: entry gate PASS. See `evidence/P3-01/01_ENTRY_IDENTITY.md`.

## Phase 1 — Evidence scaffolding

Created `evidence/P3-01/` and the seven evidence documents:

1. `01_ENTRY_IDENTITY.md` — identity, ancestry, dependency objects, hygiene.
2. `02_REMOTE_INVENTORY.md` — 29-head inventory at entry, classification, post-publication readback placeholder.
3. `03_SOURCE_VERIFICATION.md` — route inventory, source hashes, per-source verification.
4. `04_TOOLCHAIN.md` — measured runtime and tooling facts.
5. `05_FOCUSED_VALIDATION.md` — exact commands, exit codes, observed output.
6. `06_SCOPE_VERIFICATION.md` — proof of exclusive path scope.
7. `07_KNOWN_LIMITATIONS.md` — limitations, blockers, inconsistencies.

## Phase 2 — Contract data

* `FEATURE_CONTRACT_MATRIX.json` — 99 feature records across nine functional
  areas. Generated deterministically from a single source table and then
  validated: JSON parses; all 25 fields present on every record; all status
  values within the six-value vocabulary; feature IDs unique; every journey
  reference resolves; all six journeys and all 15 channels represented.
* `SCENARIO_TEST_MATRIX.md` — 36 planned scenarios (S01–S36). None was executed.

## Phase 3 — Assessment and proposal

* `A4_PROTOTYPE_REUSE_ASSESSMENT.md` — selective reuse decisions for twelve
  prototype elements.
* `P3_ARCHITECTURE_PROPOSAL.md` — design proposal with six open questions.
* `READ_ONLY_ADAPTER_ALLOWLIST.json` — proposed allowlist; introduces no endpoint.

## Phase 4 — Provenance and status

* `SOURCE_PROVENANCE.json` — 40 source records with blob identifiers, SHA-256 and
  byte counts, plus eight A4 prototype file records.
* `STATUS.md` and `STATUS.json` — human-readable and machine-readable status.
* `P3_01_DISCOVERY_REPORT.md` — narrative discovery report.

## Phase 5 — Recovery and handoff

* `RECOVERY.md` — recovery procedures.
* `HANDOFF_MANIFEST.json` — byte-level inventory of the immutable artefacts.

## Phase 6 — Publication

* One commit on `arena/596f9a6f-agrisence`, published to
  `refs/heads/parallel/p3-engineering-gui` by fast-forward.
* No merge commit, no force-push, no tag, no PR.

## Post-publication

The content commit `260abc8f…` was published by a fast-forward push to
`refs/heads/parallel/p3-engineering-gui`. A post-publication `git ls-remote`
readback confirmed 29 heads with only the target ref changed; `main` and the
General Central branch were unchanged.

A metadata-only follow-up commit then recorded that readback in `STATUS.md`
§8 and `evidence/P3-01/02_REMOTE_INVENTORY.md` §3. It changed no evidence,
classification, or contract. The previously published commit is never
rewritten; corrections are always new commits.

A later inventory returned 30 heads: one ref
(`parallel/p2-flutter-handoff`) appeared, pointing at the entry commit and
not created by anything in this checkpoint. It is recorded in
`STATUS.md` §8.1 and `02_REMOTE_INVENTORY.md` §3 rather than omitted, because an
unexplained head-count change would otherwise look like an anomaly in this
lane's history.

## Revision R1 — P3-01-R1 targeted corrections

Independent review conditionally accepted the published discovery package and
required five targeted corrections. This revision applies them without
repeating discovery or re-running the A4 campaign.

- **R1-C01** — read-only semantics tightened: only allowlisted, source-reviewed
  `GET` operations are eligible; all non-`GET` operations, including advisory
  evaluation and synthetic ingestion, are excluded. The proposal, allowlist
  and scenario matrix were reconciled.
- **R1-C02** — `read_only_backend_eligible` added to every feature record;
  `read_only_safe` re-reviewed and corrected for `/api/v1/models/crops` and the
  three `/api/v1/pump-simulation/*` reads, which reconcile or lazily initialise
  state inside a `GET`.
- **R1-C03** — authorization and isolation boundaries documented; owner-data and
  production connectivity excluded; loopback test backend only; `AGRISENSE_DB_PATH`
  guard documented.
- **R1-C04** — coordination fields added to `STATUS.json`; identity statements
  aligned across STATUS.md, STATUS.json, RECOVERY.md and this changelog.
- **R1-C05** — documented unit and provenance ambiguities preserved; no invented
  conversions; timeline claims bounded.

Added `evidence/P3-01-R1/` (correction record, validation results, validator
source) and extended `SCENARIO_TEST_MATRIX.md` with S37–S39.

## Revision R1 publication readback

The correction revision was published as
`4d8bfc850f33ca751b5b6f274c862b324ee854a6` (tree
`998004e2476e413b19981471c6ff3ed6be37ab28`), parented on
`2be24d273bd4b9d7448af9357d1fd4e32e80ca46`. The push was a normal
fast-forward; no commit was amended, rebased or force-pushed, and no tag was
created. The published tree was compared with the local tree and is identical.
All 21 manifest entries were re-hashed from the published blobs with no
mismatch. `evidence/P3-01-R1/VALIDATION_RESULTS.json` records 31/31 structural
checks passing with exit code 0.
