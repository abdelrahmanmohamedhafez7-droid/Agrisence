# P3-04-R2 — Publication readback

| Item | Value |
| --- | --- |
| Publication ref | `refs/heads/parallel/p3-engineering-gui` |
| Prior remote tip | `6b3ba17734614eee4793861cd3528a8637f32942` |
| Published commit | `3303bfb3f01ec82f5f1a4f51f2c8d429739cb289` |
| Tree | `30178e6b8da6ae986004cbf268e8b6bb8214e079` |
| Parent | `6b3ba17734614eee4793861cd3528a8637f32942` |
| Remote readback | `3303bfb3f01ec82f5f1a4f51f2c8d429739cb289	refs/heads/parallel/p3-engineering-gui` |

## Verification

* `git ls-remote` before and after push showed the expected transition
  `6b3ba17..3303bfb`; the readback matches the local commit.
* The structural validator reports **41/41 checks passed** for the published
  tree, including manifest entry digests, manifest completeness (the manifest
  excludes itself) and committed-delta scope against the immutable base.
* `git diff --name-only ad0ee98d..3303bfb` contains only paths under
  `docs/M3/parallel/P3-engineering-gui/` and `engineering_gui/`; no shared
  backend source was touched.
* The worktree was clean at publication; no generated dependency tree or
  Playwright artifact was committed.

## Post-publication state

* `REAL_BROWSER_EXECUTION=NOT_RUN`; the blocker is recorded in
  `06_REAL_BROWSER_BLOCKER.md` and is not converted into an acceptance claim.
* `lane_accepted=false`, `project_accepted=false`, `production_ready=false`,
  `physical_commissioning_performed=false`, `readOnlyBackendActivated=false`.
