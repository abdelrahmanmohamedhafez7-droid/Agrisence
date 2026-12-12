# CP01-R4 Transfer & Central Publication Instructions

## Why a patch + transfer inventory is delivered

This CP01-R4 session executes on the fixed Arena branch `arena/3d1e2a32-agrisence`, branched from published CP01 entry `89832b6a0c685fc0198ac3f81f751c877b470bd2` on `refs/heads/parallel/p2-flutter-handoff`. Because this allocation must not switch branches, publish an extra Arena remote ref, or push directly to `refs/heads/parallel/p2-flutter-handoff`, Independent P2 Central applies the verified Arena Diff patch cleanly on top of `89832b6a0c685fc0198ac3f81f751c877b470bd2`.

## Preconditions before Central applies the patch

1. Confirm `refs/heads/parallel/p2-flutter-handoff` is at `89832b6a0c685fc0198ac3f81f751c877b470bd2` (`tree a9908afe9ba9d231e8e1aa1e240b98e36ac9a269`, parent `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`).
2. Confirm every path in the patch is strictly under `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P2-flutter/`.
3. Confirm `evidence/cp01/*`, `evidence/CP01-evidence.json`, `evidence/CP01-runtime-verification.md`, `contracts/openapi-current.json`, `schemas/current/*`, `SOURCE_PROVENANCE.json`, and `manifests/source-manifest.json` have zero diff against `89832b6a0c685fc0198ac3f81f751c877b470bd2`.

## Post-apply verification commands for Central

After applying the patch cleanly onto `89832b6a0c685fc0198ac3f81f751c877b470bd2`:

```bash
P2_ROOT="Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P2-flutter"
python3 "$P2_ROOT/conformance/validate_cp01_r4.py"
pytest "$P2_ROOT/conformance/test_cp01_r4_conformance.py" -v
```

When publishing to `refs/heads/parallel/p2-flutter-handoff`, commit cleanly and confirm `lane_accepted=false`, `project_accepted=false` remain unchanged until `INDEPENDENT_P2_CENTRAL_CP01_FINAL_REVIEW` completes.
