# Residual E - matrix, reconciliation and temporal source corrections

Central's condition was that the **source** of the matrix, reconciliation and temporal artifacts had to
change, and that emitted field values be verified. Camera TLS assertions do not substitute for any of
it: a TLS check says nothing about whether a topic field holds the right topic.

## E1 - originating vs rewritten receiver are two facts

One `topic` field was previously read as both the originating topic and the trusted receiver's topic.
That made a rewrite indistinguishable from no rewrite, and let a single value satisfy both columns.

Now `r2r2_matrix` and `r2r1_reconcile` emit `ACTUAL_ORIGINATING_SOURCE_TOPIC`,
`ACTUAL_REWRITTEN_TRUSTED_RECEIVER_TOPIC` and `ACTUAL_TOPIC_REWRITE_WITNESSED` separately, and
`ACTUAL_EXPERIMENTAL_TOPIC` is retained only as an alias of the receiver value it always held.

Where an experiment did not record an originating topic the field is `None`. That matters: deriving
the origin from the receiver would manufacture exactly the rewrite evidence the field exists to check.
The real evidence does support the distinction - across the A7 journals, 526 message records carry
both topics, **493 of them differ** and 33 are identical, so the rewrite is witnessable and is not
assumed:

```
a7/v1/synth-tenant-vectors/sim-main-1/telemetry
  -> a7/trusted/a7/v1/synth-tenant-vectors/sim-main-1/telemetry
```

## E2 - canonical upload transport is HTTPS; MQTT image upload is an adverse probe

`CANONICAL_IMAGE_UPLOAD_TRANSPORT = CAMERA_HTTPS_UPLOAD` and
`MQTT_IMAGE_UPLOAD = ADVERSE_CAPABILITY_PROBE` are emitted as separate fields on **every** row, so no
reader has to remember which name applied to which observation. The two names never coincide.

## E3 - range and syntax verdicts are independent

The real correction here is that the two verdicts must not inherit each other's evidence:

| validator reason | syntax verdict | range verdict |
| --- | --- | --- |
| `sent_at: invalid or UTC-unrepresentable timestamp` | `NOT_ESTABLISHED` | `INVALID` |
| `sent_at: timestamp with explicit offset required` | `INVALID` | `NOT_ESTABLISHED` |
| unrelated field rejection | `NOT_ESTABLISHED` | `NOT_ESTABLISHED` |

`UTC_REPRESENTABLE_RANGE = INVALID` and
`TIMESTAMP_SYNTAX_INVALIDITY = NOT_ESTABLISHED_BY_RANGE_REJECTION_ALONE` are stated on every row and
in the summary. Before this correction a range rejection was reported as `syntax=INVALID`, which
silently converted one finding into another - the exact inference the checkpoint forbids.

## E5 - the populations are preserved

51 vector identities in the reconciled matrix and 54 temporal rows, both read from the accepted
artifacts and asserted, not described.

## Evidence

`e_field_level_controls.json` - 8 controls, all passing. Each drives the real module functions and
inspects the value they produce; a helper that exists but is never called, or a field populated from
the wrong observation, fails these.

## Qualification

The F01 authorities cannot be loaded in this session (`rfc8785` was part of the runtime and no runtime
may be reconstructed), so the full matrix and temporal artifacts were not regenerated. What is
verified is the field-level behaviour of the changed source plus the preserved populations in the
accepted artifacts. Regeneration is a runtime-dependent step and remains `NOT_RUN`.
