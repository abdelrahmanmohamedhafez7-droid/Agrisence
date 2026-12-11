# R2-R2 focused attempt 05 — STOPPED at preflight, preserved

Candidate `6be8e2a19d02eddd997986fab14a096fdde9025f`, tree `c71edc80c890caa036a52405cce9331ea43b45fc`.

Result: pytest exit 1 — 4 collected, **3 passed**, 1 failed, 6.97 s.
`G06`, `G02` and `G04` passed again. `G03C` failed at *broker startup*, before the experiment ran:

```
a7h/acl_preflight.py:28: raise UnsafeACL("ACL differs from finite synthetic baseline")
```

## This was my error, and it was a safety refusal working correctly

In attempt 04 I concluded the observer principal could not read `a7/trusted/#`, and fixed it by
appending `topic read a7/trusted/#` for that principal to the subject ACL. That was wrong in two
ways:

* The finite synthetic ACL baseline is a **preflight invariant**. Amendments to it are exactly what
  `UnsafeACL` exists to reject, and the correct response to that refusal is to change the instrument,
  not the baseline. I did not weaken or bypass the check; the run stopped and the check stands.
* Even on its own terms the change was unnecessary.

## The correct instrument was already in the run

The receiver's journal records, for every inbound delivery, the wire `retain` flag
(`observed.retain`), the exact payload digest and length, the `MessageExpiryInterval` property, and
the receiver's own decision. `synth-principal-boundary` is the *only* principal with read on
`a7/trusted/#`, so the mandatory receiver is not merely an acceptable instrument for reading the
retained store — it is the only one, and the selected profile already provides as many fresh receiver
instances as an experiment needs.

That is a stronger instrument than a raw observer: retained store state and application decisions now
come from the same accepted component, in the same journal, with the measured authority intact.

## Correction applied for the next attempt

* The ACL amendment and the `extra_acl_lines` plumbing are removed. The finite baseline is byte-for-byte
  the accepted text again, and `UnsafeACL` must keep passing.
* Early retained availability is read by a **fresh mandatory receiver started after the publish**
  (`r1-r2r2-expiry-early`), which receives the retained value immediately with `retain=True`.
* The late read uses a second fresh receiver (`r1-r2r2-expiry-late`); it must first receive the
  retained comparison value as a positive control, and only then is bounded absence on the expiring
  topic interpreted.
* Every retained delivery observed is also asserted to be refused at
  `trusted_context.transport_policy_retain`, so the retained-inbound refusal policy is shown
  unchanged at each read rather than only at the first.

Absence continues to be admitted only alongside a positive control from the same instrument.
No assertion was weakened. The environment survived; no reconstruction allowance was consumed.
