# R2-R2 focused attempt 06 — failed, preserved

Candidate `bbc98b67577cccd5e74a1eae9379fc0ac55951e8`, tree `596c6383fef93a0cf3b5d04f7fd1b1624bbfd87c`.

Result: pytest exit 1 — 4 collected, **3 passed**, 1 failed, 13.73 s.
`G06`, `G02`, `G04` passed again. `G03C` failed at the early retained read.

## This time the instrument was right and my comparison was wrong

The ACL baseline was restored and accepted (no `UnsafeACL`). The fresh receiver
`r1-r2r2-expiry-early` connected, was SUBACKed on `a7/trusted/#`, and the broker sent it the retained
value immediately:

```
Sending PUBLISH to a7-boundary-r1-r2r2-expiry-early (d0, q1, r1, m1,
  'a7/trusted/a7/v1/synth-tenant-vectors/sim-main-1/telemetry', ... (1011 bytes))
Received PUBACK from a7-boundary-r1-r2r2-expiry-early (Mid: 1, RC:0)
```

The receiver journaled it as `record=message` with `observed.retain=true` — so the retained store can
be read this way, and the previous attempt's "absence" was indeed an instrument problem.

The control still failed because I compared the **wrong digest domain**. The receiver records:

* `observed.payload_sha256 = 50f4b58d…`, `observed.payload_len = 1011` — the accepted *envelope*
* `raw_sha256 = 05874609…`, `raw_len = 538` — the recovered F01 payload

My predicate matched the 538-byte F01 digest `d_exp` against `observed.payload_sha256`, i.e. a raw
digest against an envelope field. It could never match, even though the broker had done exactly what
the experiment required. This is the same digest-domain confusion as the §9 reconciliation, in a new
place.

## Correction

`_retained_from_receiver` now matches `raw_sha256`/`raw_len` (the payload domain the experiment's own
digests live in) and asserts the length in the same domain. The evidence summary reports both domains
explicitly — `envelope_sha256`/`envelope_len` and `raw_sha256`/`raw_len` — so the distinction is
visible in the published record instead of being implicit. Bounded absence uses the same raw domain.

Positive controls are unchanged and remain mandatory: the late receiver must first receive the
retained comparison value, and every retained delivery is still asserted to be refused at
`trusted_context.transport_policy_retain`.

No assertion was weakened. The environment survived; no reconstruction allowance was consumed.
