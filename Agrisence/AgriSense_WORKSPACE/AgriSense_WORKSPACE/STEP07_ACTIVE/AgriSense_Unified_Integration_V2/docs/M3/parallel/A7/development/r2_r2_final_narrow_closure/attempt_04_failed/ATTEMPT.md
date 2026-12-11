# R2-R2 focused attempt 04 — failed, preserved

Candidate `06864320b0fce2c3c37323f23b5fd94a853b0984`, tree `639aba7d9b27305734606bea496ab73d2fb86203`.

Result: pytest exit 1 — 4 collected, **3 passed**, 1 failed, 14.24 s.

Passes: `A7-R2R2-G06` (camera ACL), `A7-R2R2-G02` (emitted fields, 51 rows), `A7-R2R2-G04`
(temporal attribution). Only `A7-R2R2-G03C` fails.

The subject isolation from attempt 03 worked: this run has two distinct broker directories,
`subjects/g03c-expiry/brokers/…` and `subjects/g06-camera/brokers/…`, each with its own
non-destructive log.

## G03C defect: the probe principal cannot read the trusted prefix at all

The expiry broker log is complete and decisive. The retained publish succeeded
(`retain=1`, PUBACK rc0), the receiver got the live delivery, and the early observer connected and
was SUBACKed on `a7/trusted/a7/v1/synth-tenant-vectors/sim-main-1/telemetry`. The broker then sent
**nothing** to that observer, and no ACL denial appears — the subscription was accepted but the read
was not authorized.

Cause, from the subject's own ACL file: the accepted registry grants
`user synth-principal-observer` only `topic read a7/v1/#`. That principal has **no grant on
`a7/trusted/#`**, which is where the retained copy lives. Attempt 03's diagnosis ("use the observer
principal instead of the device principal") was necessary but not sufficient: the observer cannot see
the trusted prefix either. My earlier reading of `a7/#` in the fixture was wrong — it is `a7/v1/#`.

So the failure was an instrument-authority error, not a broker behaviour result. The previous
absence conclusion was therefore **not** informational, which is why this control has never been
allowed to pass on absence alone.

## Corrections applied (no assertion weakened)

1. Each subject broker now carries one study-scoped additive ACL line,
   `topic read a7/trusted/#` for `synth-principal-observer`, appended to that subject's own copy of
   the accepted ACL before the broker starts. The receiver, publisher and camera principals are
   untouched, so every refusal behaviour under test is unchanged. The addition is recorded in the
   control and in the published ACL artifact.
2. A **probe-visibility positive control** now runs before any absence is interpreted: the probe must
   demonstrably read a retained trusted-prefix value. If it cannot, the control fails with an
   explicit "uninterpretable" message instead of reporting expiry.
3. The **late observer never subscribed** in the previous code — it only called `wait_message`.
   "Absence" would have been read from a client that could not receive anything. It now subscribes,
   reads the comparison arm first as a positive control, and only then measures bounded absence.
4. `no_intervening_publish` was hard-coded `True`. It is now derived from the recorded publication
   list, so it asserts rather than asserts-by-construction.

The environment survived; no reconstruction allowance was consumed.
