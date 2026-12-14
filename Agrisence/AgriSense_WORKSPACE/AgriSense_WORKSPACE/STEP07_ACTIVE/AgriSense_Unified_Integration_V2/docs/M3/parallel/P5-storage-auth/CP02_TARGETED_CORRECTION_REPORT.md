# CP02 Targeted Correction Report (Directive 03, Part A)

**Checkpoint:** `P5_CP03_STORAGE_AND_MIGRATIONS` — Part A finite CP02 correction
**Entry head:** `a7d496466eb102856a6c176b05efde35463367ef` (tree `f991f028…`, parent `64e2ac19…`)
**Original subject:** `scripts/parallel/p5_storage_auth/cp02_authorization.py`
blob `5c0810b1…` sha256 `40fc9434…`; `cp02_fixture_db.py` blob `c7ea8a79…` sha256 `6bb4f120…`
**Corrected executable:** `4563769a9d4a3bff8df1ced1526a9cad3483464d`
(tree `1c2aad7a385966f901395a4a9ec06ad09eb2eee1`, parent `a7d49646`)
**Classification:** unchanged — `PROPOSED_BOUNDED_CANDIDATE` /
`NOT_PRODUCTION_AUTHENTICATION` / `NOT_SHARED_API_IMPLEMENTATION`

## 1. Findings reproduced on the ORIGINAL subject

Evidence `evidence/CP02-correction/09_reproduction_on_original_subject.json`
(executed from a `git archive a7d49646` disposable copy):

| Finding | Observed on original subject |
|---|---|
| C02-R1 | `decision_reason=DENY_MALFORMED_REQUEST`, `allowed=false`, audit `outcome=allowed, reason=ALLOW` |
| C02-R2 | `decision_reason=DENY_MALFORMED_REQUEST`, `allowed=false`, audit `outcome=allowed, reason=ALLOW` |
| C02-R3 | with crop claim `DENY_RESOURCE_INACTIVE`; without claim `ALLOW`, value present |
| C02-R4 | revocation committed before protected read; `returned_decision_allowed=true`, `protected_data_returned=true`, count 3 |

The original subject identity (blobs/sha256) is preserved in
`evidence/CP02-correction/01_entry-identities.txt` and `13_source_pins.txt`.

## 2. Corrections (actual enforcement seams)

### C02-R1 / C02-R2 — single truthful final decision audit

`cp02_authorization.py` was restructured around one decision pipeline:

- `_authorize(conn, ev, ...)` runs request-shape validation, principal
  resolution, effective-ancestry resolution, membership/role resolution, device
  grant and the operation-specific `operation_check` (pagination for
  list/paginate/history, mutation value validation for update) WITHOUT recording
  any audit row, returning the final reason class.
- `evaluate_decision()` and `_run_read()`/`_run_mutation()` record exactly ONE
  audit row derived from the FINAL reason class; the returned `Decision` and the
  persisted audit row are always the same `(allowed/denied, reason_class)`.
- Request shape is validated first; format errors deny before principal lookup.
  Operation input (pagination shape/bounds, update value) is validated after
  authorization so unauthorized callers cannot use input validation as an oracle;
  an authorized caller with bad input gets one `DENY_MALFORMED_REQUEST` decision
  and one truthful denied audit row, no state change.
- No path calls `evaluate_decision()` then overrides the decision.

### C02-R3 — actual/effective resource ancestry

`_resolve_hierarchy(conn, claims, action=...)` derives the effective ancestry
from the ACTUAL stored record row: `record.crop_session_id` is resolved to the
governing crop session and its lifecycle is applied whether or not the caller
supplied the optional `crop_session_id` claim. An explicit claim that disagrees
with the stored record is `DENY_NESTED_MISMATCH`. `_resolve_membership` uses the
EFFECTIVE crop scope (so a crop-limited membership is enforced against the
record's real crop). `_scoped_records` joins the crop session and requires an
active crop, and every returned row is verified against the resolved scope.

Documented historical policy (`HISTORY_CLOSED_CROP_POLICY`): `history` is an
intentional historical read — a CLOSED crop session remains readable for
immutable history while current membership is active (tenant/farm/plot must be
active; a revoked membership still denies). Ordinary detail/download/update on a
closed crop denies `DENY_RESOURCE_INACTIVE` identically with or without the
optional claim.

### C02-R4 — bounded read linearization

New `_run_read(conn, ...)`: Phase A opens a coherent read snapshot (`BEGIN`),
runs the full decision pipeline and commits (no audit); if denied, the final
decision is fixed and one denied audit row is appended, no data read. Phase B
opens `BEGIN IMMEDIATE` — **the read linearization point** — re-runs the full
decision pipeline against current stored state, selects the protected data
inside the same transaction, appends the single final audit row and commits.
Consequences:

- a revocation COMMITTED before Phase B's write lock is acquired is observed by
  the in-transaction re-read → `DENY_MEMBERSHIP_REVOKED`, no data returned, one
  denied audit row (`10_correction_behavior_on_corrected_subject.json`);
- a revocation attempted while Phase B holds the write lock cannot commit until
  the read commits → the read is linearized first (allowed, data returned), the
  very next read is denied (proved with barriers + separate connections, no
  sleeps);
- the pre-check decision is never reused as a permit: every operation
  re-verifies from stored state; the target `record_uid` is pinned between the
  pre-check and finalization (target replacement → `DENY_UNRESOLVED_RESOURCE`);
  every data query is scoped (constrained by tenant/farm/plot/record_uid).

### §8A — mutation and success-audit atomicity

`_run_mutation()` commits the protected mutation and the mandatory
success audit inside ONE `BEGIN IMMEDIATE` transaction; the success audit is
appended BEFORE COMMIT. An injected audit-write failure (test trigger
`c02_audit_inject_fail`) rolls back the mutation: domain digest unchanged,
history unchanged, zero audit rows, no open transaction
(`AUDIT_ATOMICITY` in evidence).

### §8B — actual actor attribution

History rows written by `op_update`/`op_delete` now carry the ACTUAL trusted
synthetic actor id (`ev.actor`, e.g. `bob`/`alice`), `actor_domain`
(`human_fixture`) and the operation `correlation_id` from the trusted principal
and request context — the constant `human_fixture:authorized` label is removed.
Caller-supplied actor fields remain refused (`DENY_REQUEST_AUTHORITY_FIELD`).

### §8C — historical identity preservation

`c02_record_history` is keyed by the immutable `c02_record.record_uid` and
stamps `tenant_id/farm_id/plot_id/crop_session_id` at event time
(schema change in `cp02_fixture_db.py`: `record_uid` UNIQUE column on
`c02_record`; `c02_record_history` columns `record_uid, record_id, tenant_id,
farm_id, plot_id, crop_session_id, event, value, tick, actor, actor_domain,
correlation_id`; index `c02_record_history_uid_idx`; triggers
`c02_record_no_reparent`, `c02_record_uid_immutable`, plus the existing
immutability triggers). Consequences verified: deletion cannot remove history
(rows survive), history scope survives deletion, a reused `record_id` with a new
`record_uid` exposes only its own history, re-parenting is refused by trigger,
and `op_history` filters by `record_uid` + scope and paginates inside the
scope-filtered query (pagination cannot widen historical scope). Historical
authorization uses CURRENT membership while preserving original event
provenance. No production retention/deletion policy is implemented.

## 3. Regression controls and causal controls

`tests/parallel/p5_storage_auth/test_cp02_correction.py` — 28 discriminating
regression tests (R1 parametrized over invalid/unsupported/typed/valid
pagination and list/paginate/history; R2 valid/invalid update under permitted
and unpermitted principals; R3 closed crop with/without claim, history
historical read, crop-limited membership, explicit mismatch, inactive ancestry,
overlapping ids; R4 both orderings + target replacement; §8A audit atomicity;
§8B actor provenance; §8C delete survival, id reuse, re-parent refusal,
scope-bound pagination).

Plus `cp02_cases` grew 5 case-table entries (`aux_pagination_wrong_type`,
`aux_pagination_string_type`, `aux_pagination_valid`,
`aux_invalid_update_empty_value`, `aux_invalid_update_nonstring_value`) and each
case record now carries `audit_matches_decision`; `test_cp02_authorization.py`
and `run_cp02.py` assert it.

Causal correction campaign `scripts/parallel/p5_storage_auth/
cp02_correction_causal.py` (evidence `05_correction_causal_campaign.json`,
wrapper `test_cp02_correction_causal.py`):

| Mutant | Target | Discriminating test | Pristine → Mutant → Rebuilt |
|---|---|---|---|
| M4_OPERATION_INPUT_CHECK_REMOVED | `_authorize` operation_check | `test_c02_r1_invalid_pagination_is_denied_without_allow_audit` | 0 → 1 → 0, unrelated_error=false |
| M5_EFFECTIVE_ANCESTRY_CROP_CHECK_REMOVED | `_resolve_hierarchy` effective crop | `test_c02_r3_closed_crop_is_denied_without_optional_claim` | 0 → 1 → 0 |
| M6_READ_FINALIZE_REVERIFY_REMOVED | `_run_read` finalization | `test_c02_r4_revocation_before_finalize_denies_read` | 0 → 1 → 0 |
| M7_MUTATION_AUDIT_NOT_ATOMIC | `_run_mutation` commit order | `test_c02_audit_write_failure_rolls_back_mutation` | 0 → 1 → 0 |

All four detected, restored, `mutant_committed=false`. Existing CP02 causal
campaign re-run on the corrected subject: 3/3 detected + restored
(`06_existing_cp02_causal_campaign.json`).

## 4. Results after correction (tested executable 4563769a)

| Check | Result | Evidence |
|---|---|---|
| Correction regression module | **28 passed** | `test_cp02_correction.py` |
| Full P5 lane (CP01 + CP02 + correction) | **170 passed**, 0 fail/error/skip | `03_junit-cp02-correction-lane.xml`, `04_test-results.txt` |
| CP02 runner (80 cases, 6 revocation, 3 audit, A6, 3 causal) | `ok=true`, all `audit_matches_decision=true` | `07_cp02_runner_corrected.json` |
| Correction causal campaign | 4/4 detected + restored | `05_correction_causal_campaign.json` |
| Existing CP02 causal campaign | 3/3 detected + restored | `06_existing_cp02_causal_campaign.json` |
| CP01 hardened runner re-check | `ok=true`, hardened=true | `11_cp01_runner_recheck.json` |
| Behavior on corrected subject (R1–R4, atomicity, actor, history) | all corrected | `10_correction_behavior_on_corrected_subject.json` |

Environment: Debian 12 x86_64, CPython 3.11.2, SQLite 3.40.1, disposable
`/tmp/p5venv` (bounded development environment; `evidence/CP03/` records full
runtime identity). No repository requirements/lock changed.

## 5. Requirement-dimension and threat-model updates

- Threat-model claims affected by the correction revised in
  `CP02_THREAT_MODEL.md` (audit truthfulness, effective ancestry, read
  linearization, mutation/audit atomicity, history identity).
- `REQUIREMENT_MATRIX.json/.csv` updated for T03, T04, T05, T06, T11, T12 (CP02
  corrected dimension evidence); production authentication remains **not**
  verified; status remains `BOUNDED_CANDIDATE_PARTIAL` for bounded controls.
- Interface register bumped to `p5-cp02-interface/0.1.1` (`IR-07`) with the four
  correction policy markers.

## 6. Disposition

All mandatory corrections pass; CP02 bounded behavior is stable; the correction
increment is published as a coherent checkpoint before CP03 broad work. CP02
bounded acceptance is proposed only at bounded-synthetic scope; **no production
authentication/authorization claim**, no G01 integrated acceptance, no Central
approval, no merge.
