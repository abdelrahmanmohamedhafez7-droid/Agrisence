# P3-02 — Publication receipt

**Recorded:** 2026-12-12
**Disposition:** `P3_02_PARTIAL_CHECKPOINT_PUBLISHED_WITH_ACTUAL_BLOCKER`

This receipt records the first authenticated publication of the P3-02 candidate.
It is written as a separate file because publication metadata is mutable: the
receipt describes the commit that carries the candidate, and the commit that
carries this receipt necessarily has a different SHA. No commit in this
checkpoint embeds its own SHA.

## 1. Published commit

| Item | Value |
|---|---|
| Published commit | `db44d24cf0d363a86d2210a990bdd5ad7c76d089` |
| Tree | `270b0bfb8f70a6a18927bb73ee99498b02dec6f8` |
| Immediate parent | `0b8f9c17e5c90bed00f4ff51e4ec4d19bae105ce` (P3-01/R1 tip) |
| Remote ref | `refs/heads/parallel/p3-engineering-gui` |
| Push form | normal fast-forward, `0b8f9c17..db44d24c` |
| Commits from entry | 1 |
| Commits from immutable base | 8 |

## 2. Readback performed after push

```
$ git ls-remote --heads origin refs/heads/parallel/p3-engineering-gui
db44d24cf0d363a86d2210a990bdd5ad7c76d089  refs/heads/parallel/p3-engineering-gui

$ git fetch origin refs/heads/parallel/p3-engineering-gui:refs/remotes/origin/p3pub
$ git rev-parse refs/remotes/origin/p3pub^{tree}
270b0bfb8f70a6a18927bb73ee99498b02dec6f8
$ git rev-parse refs/remotes/origin/p3pub^
0b8f9c17e5c90bed00f4ff51e4ec4d19bae105ce
$ git merge-base --is-ancestor ad0ee98d… refs/remotes/origin/p3pub   -> exit 0
$ git rev-list --count ad0ee98d…..refs/remotes/origin/p3pub        -> 8
$ git rev-list --count 0b8f9c17…..refs/remotes/origin/p3pub        -> 1
$ git ls-remote --heads origin | wc -l                               -> 30
$ git ls-remote --tags origin | wc -l                                -> 0
```

The local working tree was clean of unstaged changes at push time; the only
untracked entry was the parent directory marker whose contents were all staged.
Local `HEAD` equals the published tip.

## 3. Committed path scope

`git diff --name-only 0b8f9c17…p3pub` lists **70 files**, and every one is under
one of the two authorized roots:

* `engineering_gui/` — 44 files (HTML, four stylesheet layers, ES modules,
  fixtures, tests, `serve.mjs`, `package.json`, `README.md`,
  `config.example.json`).
* `docs/M3/parallel/P3-engineering-gui/` — 26 files (14 added, 12 modified):
  the P3-02 documents, the two P3-02 JSON contracts, edited P3-01 documents,
  `evidence/P3-01-R1/`, and the new `evidence/P3-02/` set.

No file outside those roots was added, deleted or modified. No backend file was
touched.

## 4. Manifest verification from published blobs

`HANDOFF_MANIFEST.json` was read from the published commit and every entry was
re-hashed with `git cat-file blob` against `refs/remotes/origin/p3pub`:

| Metric | Value |
|---|---|
| Delivery-root entries | 35 |
| `engineering_gui/` source entries | 44 |
| Total entries | 79 |
| Byte-size mismatches | 0 |
| SHA-256 mismatches | 0 |
| Manifest self-hash | excluded (self-reference is impossible) |
| Coverage | complete; the only unlisted file is the manifest itself |

## 5. Qualification recorded with this publication

| Area | Status |
|---|---|
| Shell implementation | Implemented; nine pages render in DOM-level tests |
| Package tests | 55/55 pass (`node --test tests/*.mjs`), exit 0 |
| Structural validator | 41/41 checks pass, exit 0 |
| Negative controls | 5/5 detected |
| Static server | index and module 200; missing path 404; traversal and dotfiles refused |
| Real browser | **NOT RUN** — no browser binary; Chromium download refused by the network allowlist |
| Assistive technology | not exercised |
| Backend connectivity | none; `READ_ONLY_BACKEND` disabled |
| Physical actuation | none; not authorized |

`lane_accepted`, `project_accepted`, `production_ready` and
`physical_commissioning_performed` are all **false**.
