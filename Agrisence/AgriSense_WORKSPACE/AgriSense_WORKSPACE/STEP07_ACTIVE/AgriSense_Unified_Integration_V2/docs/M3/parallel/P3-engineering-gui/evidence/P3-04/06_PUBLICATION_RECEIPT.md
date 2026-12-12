# P3-04 — Publication receipt

**Recorded:** 2026-12-12

## Publication

- Content commit: `7e8c92190f409651216225da6aef4ed3596ebd63`
- Tree: `0d0f669b8e60cbcb9e950daaf25e5cdcdc738990`
- Parent: `f8cb3a447fa8086727149727534630a431661169`
- Range: `f8cb3a4..7e8c921` (one normal fast-forward commit)
- Ref written: `refs/heads/parallel/p3-engineering-gui`
- Mode: normal fast-forward; no merge commit, no force-push, no tag, no PR.

## Authenticated readback

- `git ls-remote --heads origin refs/heads/parallel/p3-engineering-gui` returned
  `7e8c92190f409651216225da6aef4ed3596ebd63`.
- The fetched remote tree equals the local HEAD tree.
- `git rev-list --count f8cb3a4..HEAD` = 1; ancestry is a single fast-forward.
- The manifest was regenerated after this receipt was authored; it excludes
  itself and re-hashes every other delivery and UI file with root-relative
  paths (83 delivery + 63 UI entries). `validate_p3_01_r1.py` reports 41/41
  checks, exit 0.

## Verification carried by this commit

- `node --test tests/*.mjs`: 123 registered, 120 passed, 0 failed, 3 skipped,
  0 blocked.
- Standalone extraction: same counts; static-server smoke returned 200 for
  `index.html` and `src/main.js`, and 404 for a missing file, `.git/config`
  and `../package.json`.
- Browser static gates: `npm ci`, `node --check` on every `.mjs`, config module
  load and `playwright test --list` (50 discovered) passed. Browser execution
  remains `NOT_RUN`; no rendering or accessibility result is claimed.
