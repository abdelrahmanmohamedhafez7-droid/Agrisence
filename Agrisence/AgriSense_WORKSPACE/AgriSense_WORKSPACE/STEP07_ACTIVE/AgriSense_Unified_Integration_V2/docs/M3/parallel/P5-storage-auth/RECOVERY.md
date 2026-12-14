# P5 — RECOVERY (reproduce CP01/CP02 in a disposable environment)

**Checkpoint:** `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE` (CP01 preserved)
**Tested executable commit:** `1f196c7a6ac7d980f8934e506a9821d0319b3702`

This is a bounded reproduction recipe. It uses ONLY disposable `/tmp` state and the P5 lane
tests; it does not touch shared configuration or a production database.

## 1. Enter the backend root

```sh
cd Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
```

## 2. Rebuild the disposable test venv (not persisted)

```sh
python3 -m venv /tmp/p5venv
/tmp/p5venv/bin/pip install pytest==9.2.0 rfc8785==0.1.4
```

## 3. Run the CP01 harness tests

```sh
/tmp/p5venv/bin/python -B -m pytest tests/parallel/p5_storage_auth/ --collect-only -q   # expect 23
/tmp/p5venv/bin/python -B -m pytest tests/parallel/p5_storage_auth/ -q                  # expect 23 passed
```

## 4. Run the CP01 runner (writes a result JSON)

```sh
/tmp/p5venv/bin/python -B scripts/parallel/p5_storage_auth/run_cp01.py \
    --output /tmp/cp01_results.json
```

Expect `ok=true`; `f02.denials` length 9 all refused/state_unchanged; `f03.denials` length 8 all
refused/state_unchanged; `causal.pristine_positive_exit=0`, `causal.mutant_detected_exit=1`,
`causal.rebuilt_positive_exit=0`, `causal.mutant_committed=false`.

## 5. Existing-suite sanity (optional; not counted toward CP01)

```sh
for t in tests/test_f02_b2_2_registry.py tests/test_f02_b2_3_sessions.py \
         tests/test_f02_b2_managed_database.py tests/test_f03_cp02_isolated.py \
         tests/test_f03_b07_matrix.py; do
  /tmp/p5venv/bin/python -B -m pytest "$t" -q
done
```

## Notes

- All sandboxes are created under `/tmp` with mode `0700` and removed in `finally`.
- If a run is interrupted, remove any leftover `/tmp/p5-cp01-*` directories; the repository
  working tree must stay clean (`git status` should show only untracked lane docs/evidence until
  committed).
- The historical P1 qualified runtime is **not** reproduced here; see
  `evidence/CP01/10_environment-recovery-record.md`.

## CP02 note

CP02 adds `scripts/parallel/p5_storage_auth/cp02_*` and `tests/parallel/p5_storage_auth/test_cp02_*`.
Reproduce with:

```sh
/tmp/p5venv/bin/python -B -m pytest tests/parallel/p5_storage_auth/ -q
/tmp/p5venv/bin/python -B scripts/parallel/p5_storage_auth/run_cp02.py --output /tmp/cp02_results.json
```

Exact commands and results are in `evidence/CP02/` and the final CP02 report.
