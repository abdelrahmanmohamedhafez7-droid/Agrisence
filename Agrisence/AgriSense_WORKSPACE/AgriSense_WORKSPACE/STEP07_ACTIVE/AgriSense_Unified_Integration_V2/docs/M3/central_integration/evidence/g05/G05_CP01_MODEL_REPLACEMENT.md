# CP01 — model replacement lifecycle (MOD-01, MOD-02)

`services/g05/models.py::run_cp01()` · 11 controls, 10 executed, 1 environment-blocked.

## Registered candidate (reviewed, synthetic, never a release)

| field | value |
| --- | --- |
| key / version | `g05-cand-1` / `g05-model-candidate-1.0.0` |
| weights sha256 | `d0346e69a93472cb112336b1462619b6590e5395df3ed265fd0f6b83a42a9b09` |
| implementation sha256 | `1783edd33c26d153…` |
| release status | `development_only_unvalidated`, `scientific_accuracy_checked: false` |
| adapter | `python_plugin_v1` (the shipped plugin adapter) |

## Registry before → after

| | active | registry sha256 |
| --- | --- | --- |
| before | `v1` | `293a96280fc05aacbd3383640ad7ff40878654a10c75a8c222a1ef42f6b2bab8` |
| after | `g05-cand-1` | `bf00bd2e8fadf3b5c81b933bbe0786fa0e52045828ae4c34f3d3222e767bcfe6` |

## Activation and rollback (MOD-02)

* `activate` → `status: technical_smoke_passed`, `active_after: g05-cand-1`,
  `restart_required: true`, routed prediction recorded its own registry key and version.
* rollback **is** re-activation of an immutable version: `active_after_rollback: g05-cand-1` after
  a second candidate was active and routed (`routed_after_rollback == active_after_rollback`).
* the client envelope keeps the same key set across versions (`envelope_keys_identical: true`);
  ten keys, identical for both candidates.

## Refusals (verbatim boundaries, not paraphrases)

| control | boundary |
| --- | --- |
| escaping weights path | `ReleaseError: weights must be under models/cucumber/g05-escape/` |
| duplicate registration | `ReleaseError: … already registered; never overwrite versions in place` |
| declared image shape | `ValueError: input image shape does not match the declared preprocessing` |
| out-of-contract class | `PredictionContractError: Unexpected cucumber prediction class: 'diseased'` |
| corrupted artifact | `ReleaseError: Checksum mismatch for weights` |
| referenced artifact removal | no removal API exists (`lifecycle_exposes_removal_api: false`); deleting `weights.bin` is detected (`Missing artifact`) and reversible — `artifact_restored_sha256` matches |

## Environment-blocked (carried to the closure register)

`shipped_runtime_unavailable` → `environment-blocked`, `ModuleNotFoundError: No module named 'torch'`,
`registry_unchanged: true`. The shipped cucumber artifacts (`models/cucumber/v1/bestmodel.pt`) are not
present and torch/ultralytics are not installed, so **real inference over the shipped weights was not
executed**. That is why MOD-01 is recorded `partial` and the campaign never counts a registry-only
demonstration as routing.
