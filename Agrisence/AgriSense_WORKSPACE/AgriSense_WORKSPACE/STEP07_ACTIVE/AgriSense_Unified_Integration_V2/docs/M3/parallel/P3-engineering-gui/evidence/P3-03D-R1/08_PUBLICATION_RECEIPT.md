# P3-03D-R1 — Publication receipt

**Recorded:** 2026-12-12

## Publication

- Content commit: `d26b5902ccd969d3f2b26b82214be8a75f465183`
- Tree: `36930339f5d6f7afcc047961636e826b02cb0d6b`
- Parent: `570e2a451b1bdb0187058a96ad389cd7c1e5a288`
- Range: `570e2a45..d26b590` (one normal fast-forward commit)
- Ref written: `refs/heads/parallel/p3-engineering-gui`
- Mode: normal fast-forward; no merge commit, no force-push, no tag, no PR.

## Authenticated readback

- `git ls-remote --heads origin refs/heads/parallel/p3-engineering-gui` returned
  `d26b5902ccd969d3f2b26b82214be8a75f465183`.
- Fetched remote tree `36930339f5d6f7afcc047961636e826b02cb0d6b` equals the local
  HEAD tree.
- `git rev-list --count 570e2a45..HEAD` = 1; ancestry is a single fast-forward.
- The manifest was regenerated after the receipt was authored; it excludes
  itself and re-hashes every other delivery and UI file with root-relative
  paths (74 delivery + 58 UI entries). `validate_p3_01_r1.py` reports 41/41 checks, exit 0.

## Verification carried by this commit

- `node --test tests/*.mjs`: 117 registered, 114 passed, 0 failed, 3 skipped,
  0 blocked.
- `validate_p3_01_r1.py`: 41/41 checks, exit 0.
- Browser static gates: `npm ci`, `node --check` on both browser files, config
  module load and `playwright test --list` (50 tests) all passed. Browser
  execution remains `NOT_RUN`; no rendering, responsive-geometry or
  accessibility result is claimed.
