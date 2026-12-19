# G06-S02 — exact qualification runbook

**Directive:** GC-G06-S01 → hands off to GC-G06-S02.
**Document class:** procedure. It specifies *how* G06 is to be qualified; it qualifies nothing by itself.

G06-S01 executed the journeys, the autonomy and both boundary corrections on the host that exists here and
stopped at the boundary of what that host can honestly support. G06-S02 is therefore **not** more
engineering in this sandbox: it is the same candidate, re-executed **on a qualified environment**, plus the
canonical G03 A06 qualification and the model-dependent MOD items that this host cannot reach.

Nothing in this runbook may be replaced by a fixture, a synthetic scope, an `--allow-findings` flag, or a
"true" returned by a stub. If a step cannot be done as written, the step is **not done** and the checkpoint
says so.

---

## 0. Entry conditions — a host that is allowed to qualify

Every row must hold **before** step 1 runs. Values are measured, not assumed.

| # | Condition | Why | How to check |
| --- | --- | --- | --- |
| E1 | Canonical P1 runtime **and** broker present at their canonical paths (`/home/user/p1s17-runtime`, `/home/user/p1s17-broker`) with their pinned entry/contract identity | the pinned A06 identity cannot be reconstructed from receipts | `ls -d /home/user/p1s17-*`; entry `f2b79f45…`, contract `52ac9491…` |
| E2 | The interpreter the runtime pins (`python3.12`) resolves **inside** that runtime | 3.11.x is not the canonical runtime | `/home/user/p1s17-runtime/bin/python3.12 -V` |
| E3 | Model dependencies importable in the executing interpreter: `torch`, `numpy`, `ultralytics`, `cv2`, `jsonschema` | real inference, real image path, schema validation | `python -c "import torch, numpy, ultralytics, cv2, jsonschema"` |
| E4 | Shipped scientific weights present with their registered digests | a registration without the shipped weights is not a MOD-01 closure | registry digest check against `config/core_component_registry.json` |
| E5 | Free space ≥ 15 GiB **and** the C08 wheel-install gate headroom (11 GiB) | the cold-recovery pipeline's own documented gates | `df -B1` |
| E6 | A camera/capture source, or an explicitly authorized capture artifact with provenance | the disease branch and camera/alert correspondence need a real capture | G03 capture path |
| E7 | A trusted internal adapter credential provisioned for this environment (`AGRISENCE_TRUSTED_ADAPTER_TOKEN`) | the six-reading climate cycle has no door without it | `POST /api/v1/readings` must accept the adapter, not a user session |
| E8 | An authorized push provider credential (APNs/FCM) for the recipient set under test | delivery is the only thing that turns a claim into a notification | `AlertLifecycle` provider configuration |
| E9 | Physical transport enabled **only** if physical enablement is explicitly authorized for this run | `PHYSICAL_ENABLEMENT=FALSE` is the standing boundary | must stay `FALSE` unless the owner authorizes otherwise |

**Current state of this sandbox against E1–E9 (measured 2026-12-17):** E1 fails, E2 fails, E3 fails
(`torch`/`numpy`/`ultralytics`/`cv2`/`jsonschema` all `ModuleNotFoundError`), E4 fails (no weights),
E5 **passes** (17.6 GiB free), E6–E8 fail (no camera, no adapter token, no provider). That is why G06-S02
cannot run here, and why no further P1 recovery was attempted on these conditions.

---

## 1. Step 1 — environment verification (must be recorded, not assumed)

```bash
LANE=/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
cd "$LANE"
/home/user/p1s17-runtime/bin/python3.12 -B scripts/g03/verify_qualification_environment.py
```

**Pass condition:** the written record shows a genuine qualified payload present (route A) — not a
reconstruction, not a receipt set. A record that shows route A absent **stops the runbook here**; S02 does
not proceed on "route B might work".

## 2. Step 2 — canonical A06 qualification (G03)

```bash
cd "$LANE"
/home/user/p1s17-runtime/bin/python3.12 -B scripts/g03/run_a06_qualification.py
```

**Pass condition:** `verdict == "A06_NATIVE_QUALIFIED"` written to
`docs/M3/central_integration/evidence/g03/`, exit code 0, with the JUnit XML of every suite it ran beside
it. **`--allow-findings` is forbidden for this step**: a record that admits findings is not a qualification.

On success: `G03_CANONICAL_A06` may move from `OPEN_ENVIRONMENT_BLOCKED` to `QUALIFIED`, and only then may
`G03_ACCEPTED` be reconsidered — by Central, with this record as the input.

## 3. Step 3 — S02 lifecycle and A6 reconciliation (G03)

```bash
cd "$LANE"
/home/user/p1s17-runtime/bin/python3.12 -B scripts/g03/run_s02_qualification.py
/home/user/p1s17-runtime/bin/python3.12 -B scripts/g03/run_s02r1_reconciliation.py
```

**Pass condition:** both write records with no unexplained new exclusion, and the reconciliation reports the
operations the campaign performed — `undeclared_observed == []` at the environment's population, with the
pin reported explicitly if it moves.

## 4. Step 4 — the remaining MOD items (the three that were not closed here)

Only these three are still open, and each opens for exactly one reason:

| MOD | Status carried from G05 | What closes it | Evidence required |
| --- | --- | --- | --- |
| MOD-01 | `partial` — blocked `shipped_runtime_unavailable` | register/activate a real candidate on the **shipped** runtime, rejecting a wrong digest/feature/class/shape/runtime while the active version and history stay unchanged, then execute **real inference over the shipped crop weights** | the MOD-01 controls re-run on the qualified runtime with `real inference` recorded, plus the registry before/after digests |
| MOD-02 | `executed-synthetic-scope` — not executed: inference with the shipped scientific weights on real imagery | compatible candidate activation with **real routing** on real imagery, rollback with an identical client envelope, and the actual version recorded | routed class + routed version from a real image, not a synthetic scope |
| MOD-06 | `executed-synthetic-scope` — not executed: ingestion from real hardware | suspend an optional sensor and omit a required one **through real ingestion**: independent components continue, dependent ones are explicitly unavailable, no fake data | the ingestion boundary trace, the unavailable verdicts, and the absence of substituted values |

Acceptance rule: a MOD item is closed only when its row above is satisfied by an executed control with real
inputs. Real inference is **not** inferred from a passing synthetic scope.

## 5. Step 5 — G06 replay on the qualified environment

Run the whole G06 evidence set unchanged, on the qualified host:

```bash
cd "$LANE"
PYTHONPATH="$LANE:$LANE/tests" /home/user/p1s17-runtime/bin/python3.12 -B -m pytest -p no:cacheprovider \
  tests/g06 -q
```

Then re-run the specific controls whose *outcome class* must change on a qualified host (same tests, real
dependencies now present):

| Control | Today | On a qualified host |
| --- | --- | --- |
| `test_a_missing_climate_model_is_unavailable_rather_than_substituted` | asserts the model is **unavailable** | must still assert that the missing-model path refuses; the *real* cycle is then exercised by step 5.1 |
| `test_the_climate_cycle_is_never_reported_as_having_predicted` | refuses to claim a prediction | must pass with a real cycle, still claiming no prediction without six cadenced readings |
| `test_the_disease_branch_is_reported_as_awaiting_a_real_image` | no image | with a real capture, the branch must produce a prediction whose evidence is the capture receipt |
| `test_the_readings_ingress_is_not_reachable_from_a_user_session` | adapter token absent | still refuses a user session; the adapter path is exercised in 5.1 |
| `test_all_six_journeys_execute_through_the_product_entry_point` | `real_model_inference = 0` | `real_model_inference` must be > 0 for the journeys that have a model, and every claim must trace to a real capture/receipt |
| CP02/CP04 alert and autonomy controls | `provider_unavailable` | with E8 satisfied, delivery records are real; without it, `provider_unavailable` must still be reported |

### 5.1 The doors that are closed here

1. **Six-reading climate cycle.** With E7 in place, drive six cadenced readings through
   `POST /api/v1/readings` as the trusted adapter (never as a user session) and re-run J6. Pass condition:
   `environment_monitoring.status` shows an executed cycle, and every value in it traces to an accepted
   reading.
2. **Real capture → camera receipt → alert correspondence.** With E6, capture through G03's real path and
   verify the alert's evidence is the capture receipt (digest and stage), not a label.
3. **Push delivery.** With E8, a claim inside its absolute bound is delivered exactly once, and a claim past
   the bound is settled (never delivered). If E8 is absent, nothing is claimed.

## 6. Step 6 — final integrated regression on the exact committed identity

```bash
cd "$LANE"
git -C /home/user/Agrisence rev-parse HEAD                 # record this SHA, unmodified during the run
PYTHONPATH="$LANE:$LANE/tests" /home/user/p1s17-runtime/bin/python3.12 -B -m pytest -p no:cacheprovider -q \
  tests/g01 tests/g02 tests/g03 tests/g04 tests/g05 tests/g06 \
  tests/test_core_lifecycle_unified.py tests/test_unified_workflow_phase3.py \
  tests/test_m3_c_workflow.py tests/test_api_smoke.py
```

Record, in the S02 evidence packet: exact command, interpreter version, commit SHA and tree, counts
(passed/failed/skipped/errors), duration, exit code, and database isolation notes.

**Honesty rules for this step:**

- Zero skipped tests that were not skipped before this candidate; every remaining skip is listed with its
  reason. No new `xfail`, no lowered tolerance, no deselect to obtain green.
- Any pre-existing failure is reported with the same command and its baseline comparison (here: the 14
  `tests/g03` failures at `tests/g03 → 14 failed, 102 passed`, caused by the absent model runtime; on a
  qualified host they must pass, and if any still fails it is a finding, not a flake).
- A run that is interrupted is reported as interrupted, never as a pass.

## 7. Step 7 — publication

1. Commit on `arena/92fe256e-agrisense`; ordinary **fast-forward** push only — no force, no ref deletion, no
   merge, no discarded commit.
2. Verify authenticated readback of `refs/heads/arena/92fe256e-agrisense` and of the second arena reference,
   and record both SHAs in the receipt.
3. Write `G06_S02_QUALIFICATION_RECEIPT.json` with: commit/tree, interpreter, A06 verdict and record digest,
   MOD-01/02/06 dispositions, the integrated regression counts, and the flags as they then stand.
4. Flags move **only** on the evidence above, and only for what the evidence covers. `GATE_SW_ACCEPTED`,
   `GATE_FULL_ACCEPTED` and `TERM1_ACCEPTED` require the other milestones too; G06 cannot set them alone.

## 8. Explicitly forbidden in S02

- Running any G06 control in a relaxed/synthetic mode and reporting it as product behaviour.
- `--allow-findings` on the A06 qualification, or any equivalent.
- Fabricating a capture, a reading, a sensor value or a model result to open a branch.
- Registering a model without the shipped weights and calling MOD-01 closed.
- Delivering through a double and calling it a notification.
- Re-attempting P1 recovery with `os.environ` left modified, or on a host that fails E1–E5.
- Marking any acceptance flag green on the strength of this runbook's *steps* rather than their *records*.
