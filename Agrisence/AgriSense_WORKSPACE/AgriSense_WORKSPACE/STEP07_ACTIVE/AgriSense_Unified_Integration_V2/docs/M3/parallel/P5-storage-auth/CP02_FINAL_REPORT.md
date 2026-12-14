# CP02 FINAL REPORT — `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE`

**Lane:** P5 — G01 storage, identity, authorization, data isolation
**Repository:** `abdelrahmanmohamedhafez7-droid/Agrisence`
**Official ref:** `parallel/p5-g01-storage-auth` · **Execution ref:** `arena/f5cabea4-agrisence`
**Entry head:** `b4d1a0c6fbc6d946f7c30d6d2e39a6be7f272dd4` (tree `4f9c1c4d`)
**Tested executable:** `97954ad38b77f19abf336ec458cab128b3e49405` (tree `04ae72d0dee1ddc5ee4dc98b57995f4e00c83a56`)
**Docs-only packet head:** `64e2ac19fb68d897ae88df79187c0c911bc23100` (tree `627c35ca`, parent `97954ad3`)
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_AUTHENTICATION` / `NOT_SHARED_API_IMPLEMENTATION`
**Report date:** 2026-12-14 (UTC)

## 1. Scope and outcome

CP02 delivered, at bounded-synthetic scope: a namespaced authorization+membership
**candidate** over accepted F02/F03 primitives, a trusted server-side principal
resolution seam, an explicit action→permission map, deterministic revocation,
immutable audit context, non-disclosing public denials, a versioned consumer
interface, an A6 adoption applicability matrix with enforcement controls, and
three causal authorization mutants. CP01 was corrected (restored control titles,
JUnit alias, causal predicate hardening) before CP02 evidence was produced.

**Outcome:** `CP02_BOUNDED_SYNTHETIC_CANDIDATE_READY_FOR_INDEPENDENT_REVIEW`.
Not a production claim. Not G01 integrated acceptance. Not General Central
approval. Not lane/project acceptance. No merge performed.

## 2. Commits (execution branch, chronological)

| Commit | Tree | Kind | Summary |
|---|---|---|---|
| `97258d9df20a30b7aebe7cefdf533fd5372454b3` | `74ff7b17` | executable | Harden `cp01_causal.py` (typed refusal class + stable reason, unrelated-exception FAIL, valid-authority positive control, injected-unrelated-error control, no false security PASS); `run_cp01.py` records the unrelated-error control; `test_cp01_causal_control.py` (3 tests). |
| `532eec928f426fc105832ea5575221b5a27a10c6` | `c8022434` | executable | CP02 candidate: `cp02_interface.py`, `cp02_fixture_db.py`, `cp02_principal.py`, `cp02_authorization.py`, `cp02_revocation.py`, `cp02_audit.py`, `cp02_cases.py`, `cp02_a6_adoption.py`, `cp02_causal.py`, `run_cp02.py`; tests `test_cp02_{authorization,revocation_controls,a6_adoption,causal_mutations}.py` (15 files). |
| `97954ad38b77f19abf336ec458cab128b3e49405` | `04ae72d0` | executable | Causal subject copy runs discriminating tests with `--noconftest` so the self-contained subject avoids the shared F04 `tests/conftest.py`. **Tested executable.** |
| `64e2ac19fb68d897ae88df79187c0c911bc23100` | `627c35ca` | docs-only | CP02 packet, evidence, A6 adoption matrix, interface register `0.2.0-draft`, matrix/status updates, manifest. |

Executable subtree identity: at `64e2ac19` the subtrees
`scripts/parallel/p5_storage_auth` (`f5ba6987…`) and `tests/parallel/p5_storage_auth`
(`cc666b5b…`) are byte-identical to `97954ad3`.

## 3. Evidence index (`evidence/CP02/`)

| File | Content |
|---|---|
| `00_commands.log` | Every CP02 command + expected result (gitignored, force-added) |
| `01_entry-and-scope.txt` | Entry head, changed paths, allowlist PASS, subtree OIDs |
| `02_collection.txt` | 134 collected test nodes by module |
| `03_junit-cp02-full-lane.xml` | JUnit: 134 tests, 0 fail/error/skip |
| `04_test-results.txt` | `134 passed` |
| `05_cp02_runner_results.json` / `06_*stdout.txt` | CP02 runner: `ok=true`, 75/75 cases, 3/3 causal, A6 passed |
| `07_cp01_runner_hardened.json` / `08_*stdout.txt` | CP01 runner hardened: typed refusal, unrelated-error control, no false pass |
| `09_a6_adoption_applicability.json` | A6 predicate applicability + enforcement controls |
| `10_causal_campaign.json` | 3 mutants detected + restored |
| `11_revocation_controls.json` | 6 deterministic revocation controls |
| `12_audit_controls.json` | Audit/non-disclosure/refused-mutation controls |
| `13_cp02_cases.json` | 75 case outcomes |
| `14_runtime-identity.json` | Runtime pins (py3.11.2, SQLite 3.40.1, venv) |
| `15_source-pins.txt` | Blob pins for subject sources at `97954ad3` |
| `16_sanitized-logical-outputs.md` | Compact sanitized logical outputs |
| `existing-*.txt` / `existing-junit-*.xml` | Focused existing suite sanity (not counted); 3 retained pre-fix error snapshots |

## 4. Results (authoritative = evidence/CP02)

| Check | Result |
|---|---|
| Full P5 lane collection | **134** nodes |
| Full P5 lane execution | **134 passed**, 0 failed / 0 error / 0 skipped (~26 s) |
| CP02 candidate cases | **75/75** expected reason class; 1 audit row each; domain unchanged on denials |
| Revocation/concurrency controls | **6/6** deterministic (barrier/transaction seam, separate SQLite connections, no sleep races) |
| Audit + non-disclosure controls | **3/3** (completeness+immutability, non-disclosure, refused-mutation-no-state-change) |
| Causal authorization mutants | **3/3** detected behaviourally + restored; never committed |
| A6_INT_01 applicability | 7 predicates × 6 artifact kinds; positive + negative controls enforced; 75 actual records reconciled passed |
| CP01 runner (hardened) | `ok=true`; pristine TYPED; mutant UNEXPECTED_ACCEPTANCE; unrelated-error control `false_security_pass=false` |
| CP02 runner | `ok=true`; causal all detected/restored; A6 `all_negative_controls_fail=true` |
| Focused existing sanity | f02 registry 26, sessions 60, managed DB 11, f03 isolated 40, matrix 17, f01 d1 71, A06 12 = **237 passed** (NOT counted toward CP02) |

No silent exclusions/skip/xfail. Historical CP01 counts are not added to CP02 counts.

## 5. Requirement-by-requirement CP02 status

Status vocabulary: `BOUNDED_CANDIDATE_PARTIAL` = P5 candidate verified at bounded
fixture level, **no production/integration verification**; `PENDING_CP03` = not
exercised in CP02.

| Control | Restored exact title | CP02 status | Bounded evidence |
|---|---|---|---|
| P5-T01 | Authenticated permitted user | `BOUNDED_CANDIDATE_PARTIAL` | Trusted fixture human principal reaches protected resources; production auth UNVERIFIED |
| P5-T02 | Unauthenticated and default deny | `BOUNDED_CANDIDATE_PARTIAL` | Missing/unauth context, unknown action, default deny |
| P5-T03 | Cross-tenant object and list isolation | `BOUNDED_CANDIDATE_PARTIAL` | Two-tenant object + list isolation; read/update/delete/download negatives |
| P5-T04 | Nested farm/plot/crop/device mismatch | `BOUNDED_CANDIDATE_PARTIAL` | Nested farm/plot/crop/device scope substitution refused |
| P5-T05 | Revocation during operation and after restart | `BOUNDED_CANDIDATE_PARTIAL` | Operation-time revocation, deterministic concurrent ordering, restart persistence, downgrade |
| P5-T06 | Role escalation and forged actor refusal | `BOUNDED_CANDIDATE_PARTIAL` | Wrong role, downgrade, forged actor, escalation via request fields refused |
| P5-T07 | Device principal versus human principal confusion | `BOUNDED_CANDIDATE_PARTIAL` | Device domain cannot act as human; human cannot claim device authority |
| P5-T08 | Constraint and transaction rollback | `PENDING_CP03` | Deferred |
| P5-T09 | Representative nonempty migration | `PENDING_CP03` | Deferred |
| P5-T10 | WAL-consistent backup/restore and corrupt input rejection | `PENDING_CP03` | Deferred |
| P5-T11 | Historical audit and pagination scope | `BOUNDED_CANDIDATE_PARTIAL` | Historical audit + pagination scope within bounded fixture |
| P5-T12 | Causal authorization and constraint mutations | `BOUNDED_CANDIDATE_PARTIAL` | Causal authorization mutants (3); constraint mutation coverage deferred to CP03 |

Counts: `BOUNDED_CANDIDATE_PARTIAL` **9**; `PENDING_CP03` **3** (T08, T09, T10).
Auxiliary: 12 (`P5-A01..A12`); CP02 introduced `P5-A08..A12` all
`BOUNDED_CANDIDATE_PARTIAL`, `P5-A03` `BLOCKED_BY_AUTHORITATIVE_SOURCE`, rest
`EXISTING_PARTIAL`. Full per-dimension detail in `REQUIREMENT_MATRIX.json`.

## 6. Causal mutants (never committed; /tmp copies only)

| ID | Target weakening | Discriminating test | Detection |
|---|---|---|---|
| M1_TENANT_BOUNDARY_REMOVED | `_resolve_membership` drops `tenant_id=?` | `test_cross_tenant_scope_is_denied` | pristine pass → mutant detected → restored |
| M2_REVOKED_MEMBERSHIP_ACCEPTED | revoked membership accepted | `test_revoked_membership_is_denied` | pristine pass → mutant detected → restored |
| M3_DEVICE_DOMAIN_ACCEPTED_AS_HUMAN | device domain accepted as human | `test_device_domain_cannot_act_as_human` | pristine pass → mutant detected → restored |

## 7. A6 handling

- `A6_INT_01` = `OPEN_BLOCKING_APPLICABLE_REUSE` (not closed).
- B23-specific negative cause = `NOT_ESTABLISHED` (separate probe; not conflated).
- `CP02_ARTIFACT_KINDS` = 6; only P1 has two not-applicable kinds.
- Enforcement: 7 predicates, positive + negative controls pass; actual 75 records reconciled passed.
- Details: `A6_ADOPTION_APPLICABILITY_MATRIX.md`.

## 8. Publication and verification (§16–§18)

- Refs verified: `arena/f5cabea4-agrisence` and `parallel/p5-g01-storage-auth` both
  advanced `d94ad1c → 64e2ac1` by guarded non-force fast-forward with
  expected-old lease (`--force-with-lease=ref:d94ad1c4…`).
- Ancestry: `d94ad1c4` is an ancestor of HEAD (no history rewrite).
- Allowlist: `git diff --name-only b4d1a0c6..64e2ac19` restricted to
  `docs/M3/parallel/P5-storage-auth/**`, `scripts/parallel/p5_storage_auth/**`,
  `tests/parallel/p5_storage_auth/**` → **PASS**. No shared-path change.
- Manifest: 114 entries (docs 20, authority 3, evidence 67, exec 24); self-verify
  0 mismatch; manifest sha256 `ce3c9632…`; own final commit SHA excluded.
- Evidence hygiene: no `.sqlite/.db/.key/.pem/.pyc` in evidence; `00_commands.log`
  force-added; no secrets.
- Authenticated readback (gh api) confirmed both refs at `64e2ac19`, tree
  `627c35ca`, parent `97954ad3`, 51 files changed.
- Executable subtree identity between tested subject and docs-only commit: YES.

## 9. Non-claims / standing prohibitions honored

Not production authentication/authorization/identity store; no invented token
expiry, credential lifetime, password hashing, JWT/session protocol or approved
production role policy; no shared API implementation; no F02 lease-epoch change;
no F04 ACTIVE recovery; no P6/P7 or P2 mock promotion; no mutated shared source
committed; no force push / history rewrite / merge; no full PASS claimed on any
restored control from bounded/synthetic evidence; no A5/A6 reopening.

## 10. Discrepancies and interface

- `INTERFACE_REGISTER.md` → `p5-interface-register/0.2.0-draft`, adds IR-06
  (importable isolated authorization consumer interface) with `DISC-CP02-01..03`
  and `PROPOSAL-CP02-A/B/C` (unapplied integration proposals).
- `P2_DISCREPANCY_REGISTER.md` appended CP02 section.
- `CP01_CORRECTION_REPORT.md` recorded restored titles, withdrawn `T08`/`T12`
  `VERIFIED`, and JUnit alias reconciliation.

## 11. Next checkpoint

`EXACT_NEXT_CP = P5_CP03_STORAGE_AND_MIGRATIONS` — **not started**.
Carried-to-CP03 work: P5-T08 (constraint/transaction rollback), P5-T09
(representative nonempty migration), P5-T10 (WAL-consistent backup/restore +
corrupt input rejection), full T11/T12 constraint coverage, P5-A03 authoritative
store decision.
