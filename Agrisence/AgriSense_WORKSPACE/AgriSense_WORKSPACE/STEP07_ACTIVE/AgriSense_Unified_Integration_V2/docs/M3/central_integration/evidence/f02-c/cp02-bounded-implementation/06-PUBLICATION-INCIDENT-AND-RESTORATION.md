# Publication incident and restoration — CP02

Recorded because a concealment would be worse than the incident. Both defects below
were detected by verification, and both were repaired. Neither affected repository
content, frozen sources, or any other ref.

---

## Incident 1 — wrong ref target on a push (repaired)

**What happened.** The CP02 packet commit `a4a8162` was pushed with the destination
spelled `arena/b7904c38-agrisense` — the **forbidden duplicate** ref — instead of the
authorized `arena/b7904c38-agrisence`.

**Effect.** The duplicate ref moved from its recorded value
`91ff1cf386e38d273f0c7384ac6c4472c480eabb` to `a4a816241b57520cb152507e37d00e35122745b0`.
The authorized ref was still at `16e0c7ff…` (the CP02 candidate) and was correct.

**Repair.**

1. The duplicate ref was restored to exactly its recorded value with a
   compare-and-swap lease against the value it had moved to:

   ```
   git push --force-with-lease="refs/heads/arena/b7904c38-agrisense:a4a8162…" \
            origin 91ff1cf386e38d273f0c7384ac6c4472c480eabb:refs/heads/arena/b7904c38-agrisense
   + a4a8162...91ff1cf  (forced update)
   ```

2. The authorized ref was then advanced by **object id**, not by a typed ref name,
   with a lease pinned to `16e0c7ff…`:

   ```
   git push --force-with-lease="refs/heads/arena/b7904c38-agrisence:16e0c7ff…" \
            origin a4a8162…:refs/heads/arena/b7904c38-agrisence
   16e0c7f..a4a8162
   ```

**Final verified state** (`ls-remote`, after every operation):

```
refs/heads/arena/b7904c38-agrisence   a4a816241b57520cb152507e37d00e35122745b0
refs/heads/arena/b7904c38-agrisense   91ff1cf386e38d273f0c7384ac6c4472c480eabb
```

The duplicate ref is **byte-identical to its recorded value**. Branch spelling was
never normalised. No other ref was touched.

**Root cause.** The two spellings differ by one character and were typed literally in
the push command. The fix used variables and object ids so the destination could not
be mistyped, and pinned both operations with leases.

**Residual risk.** The duplicate ref was briefly non-canonical for the duration of
the wrong push. It has been restored, and this window is disclosed rather than
hidden. No force-push was applied to the authorized ref; its history is a clean
fast-forward from the CP01 entry.

---

## Incident 2 — manifest paths did not resolve (repaired before publication)

**What happened.** The first `MANIFEST.json` recorded paths relative to the backend
directory (`iot/f02c_contracts.py`), but the repository root is several directories
above it. Only `…/Agrisense/AgriSense_WORKSPACE/…`-prefixed paths exist in the tree.

**Effect.** All 16 entries failed to resolve, so the manifest was not independently
checkable. Detected by verifying each `path` with `git cat-file -e HEAD:<path>`
rather than by trusting the generator.

**Repair.** The manifest is generated against `git rev-parse --show-toplevel`, all
paths are repository-root-relative, and the verification step asserts that every path
resolves before publication. Post-fix result: **16/16 paths resolve, 16/16 byte sizes
and SHA-256 match the committed objects.**

---

## What these incidents did not affect

* No source file content changed as a result of either incident.
* Frozen B4 blobs remain `8d42790c…` / `0e5c803f…`.
* The CP01 packet was not modified.
* No protected or unrelated ref was touched.
