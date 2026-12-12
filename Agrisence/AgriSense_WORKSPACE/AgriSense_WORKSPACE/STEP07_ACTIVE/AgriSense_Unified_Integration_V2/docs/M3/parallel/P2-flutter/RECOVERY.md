# P2 CP03 Recovery / Continuation

## Resume point

- **Checkpoint:** `P2_CP03_FINAL_TEAM_HANDOFF` on working branch `arena/39c0fe61-agrisence` (local, uncommitted, not published).
- **Entry:** `c8b497cc62f2949009dda33016fab433e2c6d77b` (tree `dc0941de09cac7f5a9473318f84e1e698b97c6ad`, parent `5c46450ba0bf8eeb2be87c9fb216b6837c97928c`).
- **Pinned backend base:** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857940bc8733b6db5336f855138c854a476c451`).
- **Entry evidence:** `evidence/cp03/entry-verification.json` (581 entry files, zero mismatches, zero out-of-scope paths).
- **Delta since entry:** `evidence/cp03/transfer-inventory.json`; package integrity `manifests/artifact-manifest.json`.
- **Plan of record:** `evidence/cp03/CHECKPOINT_REPORT.md`.

## Reproducible commands (run from this directory)

Environment: Python 3.10+ with `jsonschema` 4.25.1, `rfc3339-validator` and `pytest` 8.4.2. A virtualenv is fine. **A `jsonschema` install without `rfc3339-validator` breaks the mock**, not the package: the first timestamped response raises `KeyError: 'date-time'` inside `jsonschema._format`, the connection closes, and the HTTP suites report `RemoteDisconnected`. Install the extra before believing a red HTTP suite. No Dart or Flutter toolchain is needed or used — every Dart snippet is illustrative and labelled not compiled. No network egress is required; the mock binds loopback only.

```bash
python3 conformance/validate_cp03.py                 # 25 controls + 12 negative controls -> CP03_QUALIFIED
python3 conformance/validate_cp03.py --json evidence/cp03/qualification.json
python3 -m pytest conformance/test_cp03.py -q        # 6 tests, drives the validator's CLI
python3 conformance/build_contract_manifest.py --check   # sidecar + root mirror agreement
python3 conformance/package_cp03.py --check              # transfer inventory + artifact manifest agreement
python3 -m pytest -q conformance/test_cp02b_r2.py conformance/test_cp02b_r2a.py \
    conformance/test_cp02b_r2b.py conformance/test_cp02b_r3.py conformance/test_cp03.py
python3 conformance/journey_runner_cp02b_r2b.py          # 6 journeys, 12 lifecycles, 208 steps
python3 conformance/sample_contract_client.py --profile mock --journey all
```

Measured on this tree: 68 pytest passed / 0 failed, `CP03_QUALIFIED`, `PASS` (journey runner), 6 journeys 0 failed (sample client).

## If the package must be rebuilt after an edit

Order matters; violating it produces a self-inflicted integrity failure:

1. Re-run `python3 conformance/build_contract_manifest.py` if the contract surface changed, **then**
2. `python3 conformance/package_cp03.py` (writes `evidence/cp03/transfer-inventory.json` first, then the artifact manifest that hashes it), **then**
3. `python3 conformance/validate_cp03.py` and the pytest set.

`package_cp03.py` and `build_contract_manifest.py` both take `--check`; use it before declaring anything complete.

## Known traps

- **Entry identity:** the local clone does not contain a new upstream commit until `git fetch origin`. Fetch, verify the disk tree against the entry by blob SHA-1 (not only by `git status`), and only then reset. Never reset before the comparison.
- **`.venv` does not survive a session wipe.** Recreate it and install `jsonschema==4.25.1`, `rfc3339-validator`, `pytest==8.4.2`.
- **Run pytest from this directory with the virtualenv interpreter and `-p no:cacheprovider`.** A system `python3` cannot import `jsonschema`, and a run from `/tmp` resolves the package root incorrectly.
- **`/tmp` is not persisted.** The CP03 guide was assembled from scratch parts in `/tmp`; those parts no longer exist. Edit the guide in place. Re-assembling from `/tmp` would overwrite in-place edits if the scratch directory reappears with stale content.
- **Historical validators assert their own package identity.** CP02B-R3's structural guide and checkpoint controls follow the declared-supersession record (`evidence/cp03/superseded-guides.json`); do not delete that archive, and do not weaken the semantic controls that still run against the live package.
- **Do not re-add `PENDING` markers** to documents for work that was superseded; record supersession instead. Do not "fix" the historical R1B/CP01-R4 evidence failures — they assert prior package identity.
- **`G02-VENT-STATUS-V1` does not exist.** It was cited in an early guide draft and was removed. Only `G02-PUMP-INTENT-V1`, `G02-PUMP-STOP-V1` and `G02-VENT-INTENT-V1` exist for pumping and ventilation.

## Stop conditions

Stop and report a truthful partial checkpoint if: the entry commit cannot be verified; the artifact manifest cannot be regenerated in the order above; the validator reports `CP03_START_ERROR`; or any claim would require a Dart build, a staging execution, a production approval or a shared-source change. Do not start CP04, do not commit, do not push, and do not release anything to an external team.
