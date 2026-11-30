# A2-CP02 — Coordination Packet (§23)

**From:** A2 lane (`arena/33eb9825-agrisence`) · **To:** central review / lead / owners
**Subject:** A2-CP02 bounded independent S4 disease compatibility implementation — complete
**Status:** `READY_FOR_REVIEW`

## 1. What was delivered

| Artifact | Path (backend-relative) |
|---|---|
| Independent candidate report (11 dispositions) | `docs/M3/parallel/A2/S4_INDEPENDENT_CANDIDATE_REPORT.md` |
| C1 contract ledger (14 obligations, producer↔consumer, F01–F04 + MOD table) | `docs/M3/parallel/A2/disease-contract-ledger.md` |
| Shared change requests (2 × 17-field, PROPOSED, none applied) | `docs/M3/parallel/A2/shared-change-requests.md` |
| Real inference evidence (REAL vs CONTROLLED, synthetic disclosed) | `docs/M3/parallel/A2/real-inference-evidence.md` |
| Path ownership manifest (deny-by-default) | `docs/M3/parallel/A2/path-ownership-manifest.txt` |
| Regression summary (literal commands) | `docs/M3/parallel/A2/regression-summary.md` |
| CP01 acceptance record (lane-local, CP01 archives untouched) | `docs/M3/parallel/A2/CP01_ACCEPTANCE_RECORD.md` |
| This packet | `docs/M3/parallel/A2/coordination-packet.md` |
| Tests (6 files, 91 items) | `tests_disease/test_parallel_s4_*.py` |
| Lane helpers + DB proof workers + capture worker | `tests_disease/parallel_s4/**` |
| Raw evidence logs (failed attempts preserved) + JUnit + manifests | `docs/M3/parallel/A2/evidence/**` |

## 2. Headline results

- **11/11 dispositions: `EXISTING_CONTRACT_ALREADY_PROTECTS`** (F01–F04 + MOD-01..07);
  details in the candidate report §4 and ledger §4.
- Focused suite: **91 passed** (run5; runs 1–4 preserved as failed-attempt evidence).
- Full regression: **`tests tests_disease` → 6287 passed, 1 pre-existing conditional skip,
  0 failed, exit 0**, JUnit + raw log committed.
- Protected: **26/26 scientific artifacts + V3/V4/core-registry/Rule2/owner-inventory/Rule5-frozen
  MATCH before AND after** regression.
- DB isolation: prospective proofs A/B PASS + two-direction posthoc PASS; wrong var unset;
  repo default DB absent throughout.
- REAL inference (synthetic input, disclosed): tomato 0.396636/0.396649, cucumber 0.2139 —
  identical values to the CP01 record; hybrid debug shows REAL detector + default full-image
  fusion branch; CONTROLLED branches labeled separately.
- **Production edits: zero.** Allowlist held for every commit.

## 3. Decisions requested from central/owners

1. **SCR-A2-01** — type guidance-component state failures (`ComponentError`) as explicit
   unavailability (or document hard-fail as intentional). `agrisense/api.py` +
   `api/unified_workflow.py` are A2-read-only; patch proposed, not applied.
2. **SCR-A2-02** — machine-readable error codes on disease-route 503s (schema change → central
   milestone; proposed, not applied).
3. Accept/reject the CP02 candidate and its dispositions; no other owner decision is required
   for A2 (routine in-scope test additions did not need owner decisions; no blockers hit).

## 4. Explicit non-claims

- No merge, PR, release, force-push, or other-branch operation performed.
- No system-wide MOD acceptance; no S3/S4-integrated/merge/release acceptance claimed.
- No accuracy/diagnosis/treatment claims; synthetic ≠ accuracy; Rule5 remains advisory-only
  (`automatic_treatment=false`, `guidance_only_no_actuation=true`, `physical_model_eligible=false`,
  `actuator_authorized=false` verified on every partition).
- ENV-002 historical limitation preserved; CP01 archives never rebuilt/retransmitted.
- A1 lane (`arena/39adb68d-agrisence`) and immutable source
  (`parallel/s4-disease-compatibility` @ `d57dfd05`) untouched.

## 5. Git publication

| Step | Result |
|---|---|
| Checkpoint 1 (executable first: tests + C1 docs + raw evidence) | commit `d469dc0` — 23 files, allowlist check PASS |
| First push (remote was ABSENT; created by this push, no force) | `git push origin HEAD:refs/heads/arena/33eb9825-agrisence` → `* [new branch]`, verified remote == `d469dc0…` |
| Evidence commit (this packet + regression artifacts + reports) | see candidate report §6 / final `git log` |
| Final remote verification | `git ls-remote --heads origin refs/heads/arena/33eb9825-agrisence` matches local HEAD |

## 6. Handover notes for the next A2 checkpoint

- Test seams that proved stable and reusable: `tests_disease/parallel_s4/helpers.py`
  (canned raw, sandbox registries, fake adapter), `sandbox_model_registry` with `extra_files`
  for artifact copies (note: tomato weights file is `models/tomato/v1/best_finetuned_model.pth`).
- Contract facts discovered during CP02 that supersede older notes: rule_5 authority fields live
  under `rule_5.details`; `common.OK` serializes as `suitable_per_available`; mapping
  `result_type` is the mapping `kind` (`disease`/`healthy`); `specialist_confirmation=True` for
  non-healthy kinds means "confirmation still required"; low-confidence route guidance on the
  synthetic fixture is `inconclusive` (<0.60); `PredictionContractError`/`RegistryError`/
  `ComponentError` surface as 503 with the exact `str(exc)` while generic exceptions get the
  fixed `Model inference failed…` message; `ComponentError` is NOT typed as
  `DiseaseComponentUnavailable` (SCR-A2-01).
- Evidence logs are force-added (`*.log` is gitignored repo-wide) — keep using
  `git add -f` for `docs/M3/parallel/A2/evidence/raw/*.log` only.
- Every future relevant process still needs a fresh exclusive `AGRISENSE_DB_PATH`
  (`env -u AGRISENCE_DB_PATH` first; never set the wrong var to an empty string — that failed
  attempt is preserved in `evidence/raw/db-proof.log`).
