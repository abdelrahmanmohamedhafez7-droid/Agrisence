# R2-R2 focused attempt 07 — failed, preserved

Candidate `d63da2ac330a32c2a9d108999b7e5504bd372623`, tree `ef9f7518845f60aaf93cc4fc1157e251e0b1c4ce`.

Result: pytest exit 1 — 4 collected, **3 passed**, 1 failed, 14.79 s.
`G06`, `G02`, `G04` passed again. `G03C` progressed past the expiring-arm retained read and failed on
the comparison arm.

## Real progress

The digest-domain correction worked. The expiring value was read out of the retained store by the
fresh receiver `r1-r2r2-expiry-early` as a genuine retained delivery (`r1`, `observed.retain=true`,
matched on `raw_sha256`). For the first time in this sequence, the early-availability half of the
experiment is established by measurement rather than blocked by instrument error.

## Why the comparison arm failed

The comparison arm was read through `early_store`, which had been started *before* that publish —
so the broker delivered it as an ordinary **live** message with the retain flag clear:

```
Sending PUBLISH to a7-boundary-r1-r2r2-expiry-early (d0, q1, r0, m2, '…/heartbeat', ... (871 bytes))
```

`r0` is the tell. A live delivery cannot satisfy a predicate that requires `retain=true`, so the read
returned nothing. That is not a broker or policy finding; it is the same instrument error as before,
in the other arm, and it would have been invisible if I had relaxed the predicate.

## Correction

Both arms are now measured by the *same* instrument: a fresh mandatory receiver is started after that
arm's publication, so the broker can only serve the retained copy, and each receiver's subscription
readiness is asserted from its own journal first. The comparison arm gets its own assignment,
`r1-r2r2-expiry-comparison`. Symmetry between the arms is now structural rather than incidental —
using different instruments for the two arms was itself a threat to the comparison's validity.

The retained-inbound refusal policy is asserted on every retained read, in both arms, not just the
first.

No assertion was weakened. The environment survived; no reconstruction allowance was consumed.
