# R2 focused attempt 02 — failed, preserved

Candidate `82de24f7e30f694889449b564fb91301d0294625`, tree `5a234f5b967a12e4549e1e14bc4a02c121d03ca4`,
parent `52d6d63eabf0afadb083038cda0816fe3d08bf9b`; clean worktree. Run root `/tmp/a7cp01-run.vIaFtAH4`,
unshare -Urn namespace, same qualified runtime.

Result: pytest exit 1, 17 passed / 3 failed; 17 PASS, 3 FAIL controls.

Fixes confirmed effective: `A7-R2-B:matrix` and `A7-R2-B:live` (all 36 applicable vectors),
`A7-R2-A`, `A7-R2-C`, `A7-R2-F`, and the accepted R1/TLS neighbours all pass.

Three findings:

1. `A7-R2-D:identity` — the payload carried node C's claim on node B's authenticated topic, so
   F01 rejected it first for a **deployment mismatch** (the v3 schema pins the deployment string),
   never reaching the claim stage. Journal `journal_r1-r2d-identity.jsonl` shows
   `f01_validation | accepted F01 validation rejected: deployment mismatch`. Real ordering, no
   policy gap; the control needs a same-deployment peer claim.
2. `A7-R2-D:lifecycle` — after advancing the binding revision to 4 the control replayed
   unmodified canonical `ack`/`result` bytes, which correctly carry revision 3 and were therefore
   refused as stale (`binding_revision`). Honest consequence of the control's own state change,
   not a defect.
3. `A7-R2-E` — the late subscriber did **not** receive the retained message within 5 s. Journal
   `journal_r1-r2e-late.jsonl` has no retained delivery because the second retained publish was
   itself refused before the broker stored it. This is an adverse observation about retained
   storage/redelivery on the selected route, and it is carried forward as adverse rather than
   converted into a pass.
