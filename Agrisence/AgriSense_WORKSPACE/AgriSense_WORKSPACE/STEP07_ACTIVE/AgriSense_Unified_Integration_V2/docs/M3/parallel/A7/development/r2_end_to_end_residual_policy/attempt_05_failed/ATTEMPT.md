# R2 focused attempt 05 — failed, preserved

Candidate `3062024e544a08f8d4ffb2e371e6a91eff2d547d`, tree `478d1a680b5d9d21e55d1bf845c5d21337826d3c`,
parent `165607cd0b715e4fe966a027c57ff7404f5a2b27`; clean worktree. Run root `/tmp/a7cp01-run.U3EbChEF`.
18 passed / 2 failed (18 PASS, 2 FAIL controls). **`A7-R2-E` now passes in full**, including the
retain refusal, the adversarially-observed late-subscriber absence and the explicit
resubscription before the expiry sentinel.

Two findings:

1. `A7-R2-D:identity` — `rebuild(..., deployment={...})` replaces the *content object* with a
   non-schema `deployment` key, so F01 reports `content: missing or unknown fields`. Offline probe
   against the pinned validator shows the accepted model is `mode`/`environment` as separate
   content fields (both spellings validated: `mode=simulation, environment=a7-synth-env` is valid,
   `lab-sim` is a `deployment mismatch`). Control-authoring error, no policy ambiguity.
2. `A7-R2-D:lifecycle` — `superseded_session_after_mqtt_reconnect` PUBACK 16: after the explicit
   control-channel `reconnect` the receiver again has **no subscription**, so delivery cannot
   happen. Second independent confirmation of the attempt-04 finding; the control needs an
   explicit resubscribe with its own recorded observation.
