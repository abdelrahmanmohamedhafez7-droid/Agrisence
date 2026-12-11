# Corrective focused attempt 02 — failed, preserved

Candidate `e8065bc16134e7c6ef5691439ce2974eb9cc9cea`, tree `1f70739c3772c6560dad4b251eb0f8aaa4629423`,
parent `5cd9312dbfa79743b5ffc89811baabe212582821`; clean worktree. Run root `<run_root>`.

Result: pytest exit 1 — 5 passed / 4 failed.

Corrections from attempt 01 confirmed effective:

* `A7-R2R1-G03A` now PASSES — publisher reconnect: current context admitted before and after,
  superseded session refused on both sides of the reconnect, authorized rotation admitted, previous
  session refused. Per-digest occurrence indexing was the actual fix.
* `A7-R2R1-G01`, `G01b`, `G03B`, `G03C` continue to pass.

Single remaining defect: `r2r1_temporal.summary()` read `r["CONTENT_PARSED"]`, a key that only
`sent_at_inventory()` produces. `temporal_inventory()` rows carry `STREAM_TEMPORAL_CLASS`
(`NO_CANONICAL_STREAM` for unparsable vectors) instead, so the four temporal-dependent controls and
the G02 emitter raised `KeyError`. Pure field-name mismatch in my own helper; no observation, policy
or assertion was affected and nothing was re-run to obtain a different result.
