# CP02A Transfer & Central Publication Instructions

## Target & Anchor

- **Target Ref:** `refs/heads/parallel/p2-flutter-handoff`
- **Target Base Entry (`EXPECTED_ENTRY`):** `28b9fabcc47a5a9cc627799a7107b39a89ba6f87` (`tree 8c7f1b325b70daea41f97ee0cd56acf8e950b557`, parent `89832b6a0c685fc0198ac3f81f751c877b470bd2`)
- **Arena Sandbox Branch:** `arena/3d1e2a32-agrisence` (branched from `89832b6a0c685fc0198ac3f81f751c877b470bd2`; cannot switch branches or push directly to `refs/heads/parallel/p2-flutter-handoff`)

## How the Owner Transfers the Verified Patch

1. Download the complete Diff patch from the Arena Diff viewer (do not create a PR or push an unrelated Arena branch).
2. Because `arena/3d1e2a32-agrisence` is anchored at `89832b6a0c685fc0198ac3f81f751c877b470bd2` while `refs/heads/parallel/p2-flutter-handoff` already contains CP01-R4 at `28b9fabcc47a5a9cc627799a7107b39a89ba6f87`, Independent Central should either:
   - Apply the Arena Diff patch on a clean checkout of `89832b6a0c685fc0198ac3f81f751c877b470bd2` (producing the exact final CP02A tree), then create a commit with parent `28b9fabcc47a5a9cc627799a7107b39a89ba6f87` (`git commit-tree` / cherry-pick / `git diff 28b9fabcc..tree`), OR
   - Diff the resulting tree against `28b9fabcc47a5a9cc627799a7107b39a89ba6f87` (`evidence/cp02a/transfer-inventory.json`) and apply onto `28b9fabcc47a5a9cc627799a7107b39a89ba6f87`.
3. Verify `evidence/cp01/*`, `evidence/cp01-r4/*`, `contracts/openapi-current.json`, `schemas/current/*`, and `fixtures/current/*` remain byte-for-byte identical to `28b9fabcc47a5a9cc627799a7107b39a89ba6f87`.

## Post-Apply Verification for Independent Central

```bash
P2_ROOT="Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P2-flutter"
python3 "$P2_ROOT/conformance/validate_cp02a.py"
pytest "$P2_ROOT/conformance/test_cp01_r4_conformance.py" "$P2_ROOT/conformance/test_cp02a_conformance.py" -v
```
