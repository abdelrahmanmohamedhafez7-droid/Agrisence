# Authority Flow and Linearization Boundary (C1)

## The two stores, and what each can answer

| Store | Owner | Answers |
|---|---|---|
| F02 managed simulation DB | `SimulationExecutor` / `f02_sessions` | *Is this principal currently an enrolled, active authority for this node/session?* |
| F03 command ledger | `f03_connected` / `f03_outbox` | *Which node/device/session/boot/binding was this command issued under, and is its wire still current?* |

Neither alone is sufficient. F03 can say a command belongs to node `n` and that a receipt's
digest matches; it cannot say who is currently speaking. F02 can say principal `P` is active
on node `n2`; it knows nothing about command `X`. CP01 trusted F03 alone, which is why an
identity with no authority over `n` was admitted.

## The corrected receipt path

```
TransportDelivery.principal_context          (transport-owned)
        │
        ├─ derive_f02_principal ─────────────► SyntheticPrincipal
        │
        ├─ F01.validate_message ─────────────► ValidatedMessage (frozen contract)
        │
        ├─ _receipt_routing_refusal ─────────► kind + server-owned topic correspondence
        │
        ├─ _revalidate_receipt_authority("pre_consumption")
        │     └─ SimulationExecutor.authorize_session
        │           └─ Sessions.authorize_session   [own managed transaction]
        │                 ├─ validate_boundary + validate_replay
        │                 ├─ principal → active credential → active node → tenant
        │                 │    → deployment → active binding (exactly one row)
        │                 └─ session → credential_version + binding_revision
        │     └─ snapshot must equal the ledger's expectation, field by field
        │
        ├─ f03_connected.admit_connected_receipt   [F03 consumption]
        │
        └─ _revalidate_receipt_authority("post_consumption")
              └─ snapshot B == snapshot A ? admit : refuse as superseded
```

## The linearization boundary, stated precisely

There is **no** cross-store transaction, and this design does not create one. The window
between the pre-consumption snapshot and F03 consumption is real and cannot be eliminated
from either store alone.

What is guaranteed:

1. **Before consumption**, the speaker must hold current F02 authority that agrees with the
   command's durable issue identity. An identity without it never reaches F03.
2. **After consumption**, the same check runs again. If authority moved in between, the
   receipt is reported **refused** with

   ```
   superseded_by_concurrent_change: true
   authority_linearization: "f02_moved_during_f03_consumption"
   applied_before_detection: <what F03 recorded>
   ```

3. The caller is never told an ACK succeeded when the two stores disagreed. The
   inconsistency is surfaced, not smoothed over.

This is *detect-and-refuse*, which is the strongest claim expressible without distributed
atomicity. It is deliberately not described as atomic.

**Proven by:** `test_C1_N6` (revocation injected exactly at F03 consumption) and
`test_C1_N6b` (a single-field drift between the two snapshots with the credential still
valid, so nothing but the comparison can refuse it).

## Refusal attribution

| Refusal | Stage | Meaning |
|---|---|---|
| `principal_not_derivable` | `principal` | the transport claim cannot be expressed as an F02 principal |
| `f01_validation_failed` | `structure` | not an acceptable F01 message |
| `delivery_kind_contradicts_message` | `bridge` | the channel contradicts the message kind |
| `topic_contradicts_message` | `bridge` | observed topic ≠ server-owned topic for this node |
| `no_durable_command` | `authority` | the receipt names no command the ledger knows |
| `f02_receipt_authority_refused` | `authority` | F02 refused the principal (inactive/revoked/superseded) |
| `receipt_<field>_not_the_command_<field>` | `authority` | F02 says current, ledger says otherwise |
| `receipt_<field>_not_current_in_f02` | `authority` | the message names authority F02 does not hold |
| `authority_changed_during_consumption` | `authority` | the two snapshots disagree |
| `connected_receipt_refused` | `domain` | F03 refused the receipt itself |

## What is not claimed

- No atomicity across F02 and F03.
- No cryptographic authentication: `AuthenticatedPrincipalContext` is a value; the
  simulation source is explicitly not network-authenticated, and a broker-labelled context
  is refused in CP01-R1 (see `CP02_PREPARATION_UPDATED.md` §2).
- No caller-supplied authority object is consulted anywhere on this path.
