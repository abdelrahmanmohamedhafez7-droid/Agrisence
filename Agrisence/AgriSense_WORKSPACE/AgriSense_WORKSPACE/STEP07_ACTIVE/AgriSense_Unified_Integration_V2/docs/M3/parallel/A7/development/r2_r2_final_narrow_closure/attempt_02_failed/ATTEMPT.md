# R2-R2 focused attempt 02 — failed, preserved

Candidate `8cbc5a7d8d46d8ea715dcf0d23359de07b6efc39`, tree `8b1d4f3e50e706132ee4255c6046bdc1dc2b4b52`.

Result: pytest exit 1 — 4 collected, **1 passed**, 3 failed, 10.71 s.

## The one real substantive advance

`A7-R2R2-G06` **PASSED**. Six camera-principal down-stream vectors were published by the actual
camera principal `synth-principal-vec-cam`, each denied with PUBACK 135, each absent at an active
validated observer, and the permitted positive (`image_upload`, the one stream the accepted registry
actually authorizes for this principal) reached the boundary. That is the second live requirement,
established. See `controls.json`.

## Three defects

1. `A7-R2R2-G03C` — the early retained-availability probe returned nothing. Cause: I subscribed the
   raw observer with the *device* principal, but the frame the broker retains is the adapter-rewritten
   envelope on `a7/trusted/...`, which the device principal has no ACL to read. The retained value was
   very likely present and simply unreadable by that client. Fixed by probing with
   `synth-principal-observer`, which holds `topic read a7/#` in the accepted ACL.
2. `A7-R2R2-G02` — the three structural rows emitted `ACTUAL_EXPERIMENTAL_TOPIC = None`. Cause: this
   run deliberately does not repeat the accepted structural-ingress experiment, so there was no G01
   control record in this run at all, and my emitter only read *this* run's controls. The rows had no
   observation to cite. Fixed by reading the previous checkpoint's **published** G01/G01b evidence and
   attributing it to `96c705ef`, which is what "reuse, do not repeat" requires.
3. `A7-R2R2-G04` — my population assertion assumed `command` was the sole unselected vector. Measured
   truth: `command` is not a canonical vector at all; the three unselected members of the 54-row
   inventory are `legacy_v2_compatible`, `legacy_v2_pump_result` and `v3_requires_explicit_selection`.
   Fixed by asserting the measured set.

Additionally found and fixed while diagnosing: the preserved evidence lives directly under
`corrective_execution/`, not in a nested `evidence/` subdirectory, and a hard-coded `parents[N]` index
was replaced by walking up to the A7 root.

No policy assertion was weakened. No accepted experiment was repeated. The environment survived, so no
reconstruction allowance was consumed.
