# Additive supersession of the previous expiry causal claim (do not edit the original)

Target artifact (preserved unchanged, A7-REC-01):

```
development/r2_r1_bounded_residual_correction/corrective_execution/evidence/g03_expiry.json
```

Central disposition applied here:

```
R2_G03C_EXPIRY_CAUSAL_VERIFICATION = NOT_ESTABLISHED
```

## 1. What the original artifact claimed

It reported `classification: EXPIRY_CAUSAL_VERIFICATION_ESTABLISHED` with
`causal_isolation_achieved: true`, on the basis that the expiring class was delivered early, was
absent for a late receiver, and a non-expiring control was present.

## 2. Why that claim does not hold

Retained state is stored **per topic**, and the adapter rewrites the published topic to
`trusted_prefix + topic`. The experiment published a *later* retained value to the same rewritten
topic before starting the late observer. Therefore the late absence had (at least) two possible
causes:

1. the expiring value lapsed under `MQTT_PROP_MESSAGE_EXPIRY_INTERVAL`; or
2. the expiring value was **replaced** in the retained store by the subsequent publish.

The recorded evidence cannot distinguish these, because no early observation demonstrated that the
*expiring* value was itself present in the retained store, and no no-overwrite record exists between
its publication and the late observation. A boolean "expired class not seen late" is compatible with
simple replacement.

The original artifact's own `source_basis.consequence` field actually describes this mechanism
("a later publish to the same topic supersedes the earlier expiring one before expiry can be observed
as absence") — the artifact documented the flaw and then asserted causality anyway.

## 3. What is withdrawn, and what is retained

Withdrawn (claim only, not data):

```
EXPIRY_CAUSAL_VERIFICATION_ESTABLISHED   ->  SUPERSEDED, NOT ESTABLISHED (see the new control)
```

Retained as correct, bounded observations in that same artifact:

* the expiring payload's raw SHA-256 and length;
* `message_expiry_interval = 3` as recorded;
* early transport delivery of the expiring class was refused by the application at
  `trusted_context.transport_policy_retain` (the retained-inbound refusal policy);
* a late observer saw a retained value with a different digest.

## 4. What replaces it

A new, separately attributable control (`A7-R2R2-G03C`) establishes the causal claim properly, in a
fresh evidence directory, with: an early observer that proves genuine retained availability of the
*expiring* value before expiry, an equivalent non-expiring comparison on an independent authorized
topic with its own early retained proof, an explicit no-overwrite publication history on the expiring
topic, a late observer whose subscription readiness is recorded, and a late non-retained sentinel
admitted by that same late observer. See
`focused_execution/A7-R2R2-G03C_CAUSAL_EXPIRY.md`.

If the replacement experiment also cannot establish causal isolation, it must publish precise
source-derived non-applicability instead of a pass. No policy is weakened to obtain one.
