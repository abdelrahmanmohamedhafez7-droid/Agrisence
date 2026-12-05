# D02 — Six separate identities

**Status:** `DESIGN_ONLY`

The single most consequential decision in F03's identity model is that these are **six
different things** and must never collapse into one:

| # | Identity | Answers | Never answers |
|---|---|---|---|
| 1 | `DEVICE_IDENTITY` | which physical/logical device should act | what it should do |
| 2 | `RESOURCE_IDENTITY` | which resource the action affects | which device acts |
| 3 | `COMMAND_IDENTITY` | which transmission of intent this is | whether it succeeded |
| 4 | `OPERATION_IDENTITY` | which business operation the command serves | which device |
| 5 | `ACKNOWLEDGEMENT_IDENTITY` | which receipt of a command this is | that anything moved |
| 6 | `RESULT_EVIDENCE_IDENTITY` | which measurement claims an outcome | that the outcome is true |

The collapse that must be prevented is `command == operation == resource == device`. Each
collapse is available, convenient, and wrong for a different reason:

- `command == operation` loses the ability to re-issue a command for one operation (retry,
  re-dispatch, a second device) while keeping the operation's accounting single.
- `operation == resource` makes a multi-resource operation impossible and makes a pump and
  a window share an identity.
- `resource == device` means a device replacement silently changes the resource, so history
  and ledger rows detach from the plot they belong to.
- `ack == result` is the failure D03 exists to prevent.

---

## 1. Resource identity — fixed by existing contracts

Not a design choice. These are measured from the accepted code
(`services/pump_simulation.py:153`, `services/vent_contracts.py:124`) and are the only
identities F03 may use:

```
PUMP_RESOURCE   = v1:["farm","plot"]
WINDOW_A        = vent_v1:["farm","plot","a"]
WINDOW_B        = vent_v1:["farm","plot","b"]
```

Three constraints follow, and each is a prohibition rather than a preference:

**(a) No windowless default.** `vent_resource_key(farm, plot, None)` returns
`vent_v1:["farm","plot"]` — the *legacy* lane, which "never claims a physical window"
(`vent_contracts.py:124` docstring). For F03, a vent command that does not name `"a"` or
`"b"` is **refused**, not defaulted to the legacy lane and not defaulted to a window.
`validate_window` already refuses unknown/empty values rather than defaulting; F03 must
refuse *absence* with the same firmness. This is the one place the design deliberately
differs from the existing helper's permissiveness: the helper permits `None` for migrated
records that genuinely predate windows, and that permission must not be inherited by a new
command path.

**(b) Window A and window B are independent.** `vent_v1:["farm","plot","a"]` and
`vent_v1:["farm","plot","b"]` are distinct resource identities with distinct state
versions (`state_version_for`). A command for A says nothing about B — neither its desired
state, nor its acknowledgement, nor its position. A partial-window failure is a normal
outcome, not an inconsistency to be resolved by inference.

**(c) Identity is scope-only.** `resource_key` is explicit that the canonical identity is
`(farm, plot)` "ONLY — never crop, medium, method, environment, stage or any other
descriptive metadata". F03 must not invent a richer resource key; a key that changes when a
crop stage changes would detach ledger history from its plot.

---

## 2. Device identity

`DEVICE_IDENTITY` is the enrolled node (`iot_node.node_id`), optionally narrowed by
`channel_id` where a device exposes several channels. It is established by F02-C
enrollment and authority, not by anything the command carries.

Two rules:

- A command record names the **expected device** as a server-resolved value. The device
  identifier arriving from the network is not a claim about which device was authorized.
- Device replacement changes `DEVICE_IDENTITY` for future commands and does **not** change
  `RESOURCE_IDENTITY` for past ledger rows. A replaced device inherits the resource, never
  the command history of its predecessor.

**Relationship between the two:** many-to-many, resolved by the accepted
`iot_resource_binding` table, which already constrains
`resource_key='vent_v1:' || json_array(farm_key, plot_key, window_id)` and
`resource_key = 'v1:' || json_array(farm_key, plot_key)`, with
`window_id IN ('a','b')` for windows and `'-'` for the pump. F03 reuses that binding; it
does not invent a second mapping.

---

## 3. Command identity

`COMMAND_IDENTITY` = `command_id` from the accepted F01 `Command`. It is minted by the
server, unique per transmission intent, and is what `CommandAck` and `CommandResult` echo
back along with `command_sha256`.

- A **retry** of the same command reuses `command_id` (idempotent redelivery).
- A **re-issue** after failure for the same operation is a **new** `command_id`.
- `command_sha256` is the integrity binding: an ACK or result whose `command_sha256` does
  not match the stored command is refused, not reconciled.

This is why `command_id` cannot equal `operation_id`: the whole retry model depends on one
operation having several transmissions.

---

## 4. Operation identity

`OPERATION_IDENTITY` = `operation_id` (+ `operation_version`) from F01 `Command`, referring
to the domain service's own operation — `VentSimulation.create_operation` returns an
operation, and the pump lifecycle has its own. F03 **references** that operation; it does
not duplicate the domain state machine.

`operation_version` is not decorative: it is how a *superseding* command for the same
operation is distinguished from a duplicate of the current one.

---

## 5. Acknowledgement identity

`ACKNOWLEDGEMENT_IDENTITY` identifies one *receipt*, not one command. The device may ACK
multiple times (retransmission, reconnect, restart). The ledger therefore stores ACKs as
append-only rows keyed by their own identity and correlates them to `COMMAND_IDENTITY`;
it never stores "the ACK" as a mutable field that a duplicate can overwrite into apparent
newness.

`CommandAck.status` is device-reported and is **evidence of receipt**, never of movement.

---

## 6. Result evidence identity

`RESULT_EVIDENCE_IDENTITY` identifies the evidence artefact — the `CommandResult` /
`CommandResultV3` payload, with its own `observed_at`, `evidence` source and quality, and
(for the pump) `calibration_provenance`.

The separation from ACK is the audit value: a result is a *separate* message with its own
identity, so "the device said it received the command" and "the device reported moving" are
never the same row and can never be conflated by an update. Whether the result is *true* is
D03's problem, not D02's; identity separation only guarantees the question can still be
asked.

---

## 7. What F03 must NOT do

- No new wire protocol. It binds to `f01-msg/3.0` structures only.
- No new resource-key vocabulary. It uses `v1:[…]` and `vent_v1:[…]` exactly.
- No windowless default anywhere in a command path.
- No identity minted from a timestamp, a sequence, or a hash of descriptive metadata.
- No client-supplied identity treated as authoritative: `command_id` is server-minted, and
  an inbound `command_id` is matched against stored state, never trusted on its own.
- No merging of ACK and result into one "status" column.
