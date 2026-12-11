# Residual A - authority separation, write scope, per-file authority inventory

Scope: the finite corrective changes Central assigned for Residual A. R1/R2 remain CLOSED_PRESERVED
and are not reopened here; the full 99-node population and the historical fault matrix are not re-run.

| Sub-residual | What was wrong | What now holds |
| --- | --- | --- |
| A1 | `STRAY_REF` named the **approved** publication branch, and `STRAY_REF_CURRENT` was an import-time remote probe, so the expected authority silently redefined itself to whatever the ref held. | Three immutable literals - `APPROVED_PUBLICATION_REF`, `STRAY_REFERENCE`, `STRAY_CONTAINMENT_HEAD` - with no derivation between them. Freshness is a separate observation via `observe_ref_head()`, which returns `(sha, why)`; a failed observation can never compare equal. Containment is the exact head, never an ancestry question. |
| A2 | `check_write_scope` validated the assignment string only. A commit to the production backend kept the string valid. | The assignment root must be the literal A7 root by whole path components, **and** the complete changed-path inventory relative to the common baseline must lie inside it. The inventory unions committed, worktree, index, untracked and ignored paths, NUL-delimited, from a pinned working directory so the result does not depend on the caller. |
| A3 | No per-file authority inventory bound to the candidate; writable A7 source and read-only canonical authorities were indistinguishable. | `check_authority_inventory` emits per-file role, byte count and SHA-256 read from the committed candidate, refuses an inventory that would describe a different head/tree, pins the three read-only external authorities to their accepted digests, and refuses a pin-set that is not exactly the required population. |
| A4 | Refusal controls were not exercised through the real gate. | Ten controls drive the real `EntryGate`/`Assignment`, each changing exactly one property, each asserting a specific reason code, each paired with a positive sibling that must be *accepted*. |

## Evidence in this directory

* `a_refusal_controls.json` - every control with its expected and observed reason code, plus the two
  positive siblings.
* `authority_inventory.json` - the accepted per-file inventory bound to `717fe749...`, 1595 writable
  A7 source files and 3 read-only external authorities.
* `RESIDUAL_A_CLOSURE.json` - the closure record, including what is still open.

## Qualification

No runtime exists in this session (1/1 consumed, 0 additional authorised), so nothing here claims a
runtime-dependent result. These are source changes plus host-only controls; Central's source-only
fallback applies and every runtime-dependent control remains `NOT_RUN` with the cause named.
