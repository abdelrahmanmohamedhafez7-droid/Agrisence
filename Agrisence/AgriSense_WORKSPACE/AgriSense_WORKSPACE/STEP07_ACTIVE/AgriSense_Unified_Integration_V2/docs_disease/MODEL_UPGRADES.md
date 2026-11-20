**V1.3 updated workflow**: See `MODEL_SWAP_V1_3_GUIDE_AR.md` for the implemented model lifecycle CLI and `INTEGRATION_READINESS_V1_3.md` for gate status. Keep model versions immutable and use draft `agrisense/guidance_v1_2.json` for current Rule 5 mappings; do not overwrite upstream `vendor/rules/guidance.json`.

# Safely replace / upgrade Cucumber or Tomato Model

**Do not** replace V1 files in-place. Preserve V1 for rollback and reproducibility.

1. Copy the new version's original inference package to `models/<crop>/v2/` (or other unique version). Preserve its true class order, preprocessing, checkpoints and decision policy. For tomato, new architecture/transform require adapting `TomatoAdapter` or implementing a version-specific adapter, not pretending all models are EfficientNet-B0.
2. Compute SHA-256 for every model weight/detector. On Windows: `Get-FileHash -Algorithm SHA256 <file>`. Update `model_registry.json` under `models.<crop>.v2` with file paths (relative), digest, `classes`, output confidence unit and model version, and preprocessing description.
3. If a new cucumber pipeline changes its original `inference.py`, validate with its own package tests before adding it to `CucumberAdapter`. Existing V1 code uses selective YOLO ROI: do not silently remove/change it.
4. Check `GET /api/v1/guidance/coverage`. New classes must be explicitly mapped to Rule 5 via a reviewed versioned guidance overlay (current draft in `agrisense/guidance_v1_2.json`). All newly added guidance starts unreviewed until approved.
5. Smoke-test both original and new model versions with known validation cases and regressions; confirm calibration, image contract, missing/unknown cases and absence of silent fallback. Run all tests.
6. Only then change `active.<crop>` from `v1` to `v2`. The service should be **restarted** after switching version/config to clear cached model instances.
7. Flutter keeps same endpoint and JSON keys; optionally request `model_version=v1` for rollback. If new output capabilities are added, preserve old contract or introduce `/api/v2`.

Important: For cucumber the registry class names must exactly equal the frozen policy and checkpoint. For tomato the order of `class_names.json` is the model output order. Do not alphabetically reorder. Altering image preprocessing may alter model behavior even with unchanged weights; preserve same pipeline until retested.
