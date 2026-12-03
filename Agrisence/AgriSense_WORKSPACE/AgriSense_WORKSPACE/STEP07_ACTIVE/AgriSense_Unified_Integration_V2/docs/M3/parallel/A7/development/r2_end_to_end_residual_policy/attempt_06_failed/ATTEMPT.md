# R2 focused attempt 06 — failed, preserved

Candidate `7e4240abd40fb73bc4aa3f91a8a9866cc1356e66`, tree `b9d018e11be4da90240e7299481396e4de190c70`,
parent `3062024e544a08f8d4ffb2e371e6a91eff2d547d`; clean worktree. Run root `/tmp/a7cp01-run.togXNZL9`.
19 passed / 1 failed (19 PASS, 1 FAIL controls).

`A7-R2-D:identity` now reaches the claim stage correctly for all four constructed cases
(journal records, in order: accepted, F01 rejection for the omitted field, claim
`'synth-node-c'` vs `'sim-main-1'`, claim `'sim-main-1'` vs `'synth-node-b'`, claim
`'synth-node-c'` vs `'sim-main-1'`).

Single finding: the authenticated-but-unmapped principal case cannot be observed through the
boundary at all. Because the broker ACL is rendered from the same server-owned registry used to
resolve identity, `synth-principal-unknown` has no `topic write` rule and the broker refuses the
publish with PUBACK **0x87 (135, not authorized)**. That refusal is the correct selected-route
behaviour and the control must assert it at the broker, not expect a mapped-but-rejected delivery.
