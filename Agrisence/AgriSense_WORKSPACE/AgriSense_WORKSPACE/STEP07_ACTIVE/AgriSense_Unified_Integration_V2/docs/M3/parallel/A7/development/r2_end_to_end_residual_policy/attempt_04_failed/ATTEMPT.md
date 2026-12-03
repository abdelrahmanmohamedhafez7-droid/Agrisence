# R2 focused attempt 04 — failed, preserved

Candidate `165607cd0b715e4fe966a027c57ff7404f5a2b27`, tree `093c474c49dade3aa306c8c498d2c189f8b96729`,
parent `800644d3d2bfb1da37afc3796f827dfc76d0265d`; clean worktree. Run root `/tmp/a7cp01-run.uHJtA7hC`.
17 passed / 3 failed (17 PASS, 3 FAIL controls).

Three findings:

1. `A7-R2-D:identity` — the synthetic registry binds node B to channels/streams but the accepted
   canonical telemetry vector is scoped to `sim-main-1` (`lab-sim`). Substituting node A's claim
   with node B's deployment context therefore produces an F01 `content: missing or unknown fields`
   rejection, i.e. F01 is stricter and earlier than the claim stage. This is an ordering fact worth
   recording; the identity case must keep the accepted `sim-*` deployment.
2. `A7-R2-D:lifecycle` — control-authoring `NameError` (`observed` vs `outcomes`) after replayed
   canonical `ack`/`result` were successfully re-admitted on their own stream topics.
3. `A7-R2-E` — after the explicit MQTT reconnect the receiver had **no restored subscription**, so
   the expiry sentinel was never delivered although the publish was accepted (`reason_code 16`,
   "no matching subscribers"). Journal `journal_r1-r2e-retained.jsonl` shows only 3 messages and a
   `reconnect` record with no `subscribe` afterwards. This is a genuine accepted-route property of
   the receiver's `disconnect/reconnect` control path and is carried forward as an observation.
