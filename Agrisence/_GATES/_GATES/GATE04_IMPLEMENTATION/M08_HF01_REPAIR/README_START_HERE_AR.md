# AgriSense Gate04 — M08 HF01 (Narrow Repair)

**Status:** Local synthetic self-tests PASS. Windows regression and real-model smoke **NOT RUN** by author. Do not claim M08 acceptance until both pass on the user's Windows installation.

## Why this patch exists

The user's M08 test transcript showed `5 failed, 506 passed, 1 skipped, 1 warning` after the original M08 installer passed.

1. `services/decision_policy_m08.py`: if Rule4 was not requested, `rule4=None` and the original conditional assigned `raw=None`, then called `.get()` on it. HF01 changes exactly one assignment to use an empty dictionary for a skipped Rule4.
2. `tests/test_gate04_decision_policy_m08.py`: the V1 pre-plant regression compares two sequential real HTTP requests. Rule1 computes `metadata.age_seconds` from the wall clock; exact comparisons of that field are unsuitable. HF01 verifies that each age is numeric, nonnegative and appropriately increasing, then compares every other original output field exactly.

## What it changes

Only these project files:
- `services/decision_policy_m08.py`
- `tests/test_gate04_decision_policy_m08.py`
- `SHA256SUMS.txt` (updates the two affected hashes)

**Not changed:** `api/app.py`, `api/scoped_v2.py`, `services/decision_fusion.py`, climate/disease model binaries, Rule1/Rule2/Rule3/Rule4/Rule5, Step06 baseline, existing M08 backup folder, device transport.

The hotfix installer checks the original M08 payload hashes and the preserved M07 hashes before touching anything. It also requires the actual `GATE04_M08_WINDOWS_EVIDENCE.json` with FAIL and a matching Step07 project path. On unexpected changes it blocks. It takes a separate backup. A rollback is provided but should not be invoked without reviewing failure evidence.

## Windows PowerShell 5.1 procedure

1. Copy `AgriSense_STEP07_GATE04_M08_HF01_PATCH.zip` into `STEP07_ACTIVE\_GATES`.
2. Open the same `_GATES` directory in Explorer; type `powershell` in the address bar.
3. Execute the commands supplied with the ChatGPT reply. The sequence is: extract to `GATE04_IMPLEMENTATION\M08_HF01_REPAIR` (never overwrite); dry-run; install; Windows verify; real-model smoke only after successful Windows verify.
4. Share the PowerShell result and the resulting HF01 Windows/real-model evidence JSONs.

## Preflight and safety

- Run only in the offline/local Windows development project; stop the server if it is running.
- Do not turn on hardware/actuation.
- Do not run the original M08 install or original M08 verification after applying HF01: the original verifier deliberately pins the pre-hotfix hashes. Use the HF01 verifier.
- The real model smoke uses synthetic sensor/irrigation inputs, not physical devices; success proves software contract, not agronomic validation.

## Expected outputs

- `GATE04_M08_HF01_WINDOWS_EVIDENCE.json` — PASS only if all tests and static checks pass.
- `GATE04_M08_HF01_REAL_MODELS_WINDOWS_EVIDENCE.json` — PASS only if real cucumber and tomato climate artifacts complete the scoped smoke in the Windows environment.

After both pass, this closes **M08 HF01 preview acceptance**, not the whole Gate04.
