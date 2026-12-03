# R2 focused attempt 03 — failed, preserved

Candidate `800644d3d2bfb1da37afc3796f827dfc76d0265d`, tree `84a654f0ced87fb6f7ab90dc9e47c596fba578f1`,
parent `82de24f7e30f694889449b564fb91301d0294625`; clean worktree. Run root `/tmp/a7cp01-run.xNseBYlT`.

Result: pytest exit 1, 17 passed / 3 failed (17 PASS, 3 FAIL controls).

Three findings, all reader/authoring errors on my side; no new policy gap, no admitted
prohibited message:

1. `A7-R2-D:identity` — carrying node C's canonical payload to node B's topic can never reach the
   claim stage: the accepted v3 schema pins `deployment`, and nodes A/B use `a7-synth-env` while
   nodes C/`sim-*` use `a7-synth-env`/`lab-sim`. F01 correctly rejects first with
   `deployment mismatch` (journal). The wrong-principal case therefore needs a same-deployment
   node claim.
2. `A7-R2-D:lifecycle` — canonical `ack` bytes were replayed onto the telemetry topic and were
   refused by `stream_capability` ("payload stream 'ack' does not match source topic stream
   'telemetry'"). That is an additional, genuine stage observation (topic/stream binding) and is
   carried into R2-A, not treated as a pass.
3. `A7-R2-E` — the live sentinel PUBACK returned reason **16** ("no matching subscribers"), not 0.
   The original device topic has no subscriber because the adapter consumes the message and
   republishes it into the trusted namespace. Delivery is what proves liveness, and the control
   should tolerate reason 16 while still asserting delivery.
