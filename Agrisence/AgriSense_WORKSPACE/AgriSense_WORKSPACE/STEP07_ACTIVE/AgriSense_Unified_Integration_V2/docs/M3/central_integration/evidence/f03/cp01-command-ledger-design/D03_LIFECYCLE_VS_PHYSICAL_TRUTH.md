# D03 — Lifecycle vs physical truth

**Status:** `DESIGN_ONLY`

V4 §6.4 states the requirement in one line: *receipt != physical outcome; delivered volume
and position require qualified independent evidence.* This document makes the six-state
lifecycle explicit and states, for each state, what it does **not** establish.

---

## 1. The lifecycle

```
DESIRED ──▶ AUTHORIZED ──▶ ACKNOWLEDGED ──▶ RUNNING_OR_MOVING ──▶ CONFIRMED
   │             │               │                  │                 
   │             │               │                  └──▶ FAILED
   │             │               └──▶ UNKNOWN ──▶ (may become FAILED, never CONFIRMED by silence)
   │             └──▶ EXPIRED (see D05) | FAILED
   └──▶ (refused before authorization: no command exists)
```

Two terminal states (`CONFIRMED`, `FAILED`), one absorbing state (`UNKNOWN`), and one
non-advancing state (`EXPIRED`). `UNKNOWN` is not terminal in the sense that new evidence
may still resolve it — but it never advances *by itself*.

### State definitions and their limits

| State | Means | Does **not** mean |
|---|---|---|
| `DESIRED` | a desired end-state has been expressed (server-side intent) | that anything is authorized |
| `AUTHORIZED` | the server has authorized a specific command for a specific device/resource, with an expiry | that it was sent, or received |
| `ACKNOWLEDGED` | the device reported **receipt** of that command | that it moved, ran, or will succeed |
| `RUNNING_OR_MOVING` | the device reports the action underway | that it will complete |
| `CONFIRMED` | qualified **independent** evidence establishes the physical outcome | — |
| `FAILED` | qualified evidence establishes the outcome did not occur | that the resource is now in a different state |
| `UNKNOWN` | the evidence required to decide is absent, contradictory or stale | that nothing happened |

---

## 2. The four prohibitions

These are the reasons the lifecycle exists. Each is a place where a plausible inference is
wrong.

### 2.1 ACK ≠ completion

`CommandAck` carries `command_id`, `command_sha256` and `status`. It is a statement about
**receipt**. A perfectly valid ACK sequence ends at `ACKNOWLEDGED` and no further. A system
that treats ACK as completion will report a closed window that never moved, and — worse —
will clear the "unknown position" condition that should block the next command.

### 2.2 Offline ≠ stopped

`node_authority(...).eligible_for_evidence` being false, or a liveness projection being
`OFFLINE`, is a statement about **us** — our ability to observe. It says nothing about the
pump or the window. A pump may be running while we are offline; a window may be
mid-travel while we are offline. `OFFLINE` must never be rendered as `STOPPED` or
`CLOSED`, and this is already the accepted F02-C discipline (`physical_state =
'NOT_DETERMINED'`).

### 2.3 Window A and window B are independent

Each window has its own resource identity, its own state version and its own command
history (D02). A `CONFIRMED` for `vent_v1:[farm,plot,"a"]` establishes nothing about
`...["b"]`. Two windows mid-travel in opposite directions is not an inconsistency; it is
Tuesday.

A partial-window outcome — A `CONFIRMED`, B `UNKNOWN` — is a **normal** result and must be
representable without either window's state leaking into the other's.

### 2.4 Unknown stop position does not authorize an unsafe operation

If the last known state of a resource is `UNKNOWN`, it is not permitted to authorize an
operation that is only safe from a *known* starting position. Concretely:

- An `UNKNOWN` window position must not authorize a move that assumes the window is closed
  (or open).
- An `UNKNOWN` pump state must not authorize a run that assumes the pump is idle.

This is a **refusal**, not a warning, and it belongs to the domain (`assess_operation_safety`,
`vent_simulation.py:2618`) rather than to the ledger. F03 must surface the unknown state
faithfully so that the domain refusal is reachable; it must not launder `UNKNOWN` into a
default to make a command pass.

---

## 3. Relationship to the domain services' own statuses

F03 does not replace them. The existing vocabularies are different and are preserved:

**Pump** (`services/pump_simulation.py:67-68`):
```
NON_TERMINAL: command_created, command_acknowledged, simulated_running, awaiting_confirmation
TERMINAL:     confirmed, failed, cancelled
```

**Vent** (`services/vent_contracts.py:34`): 11 statuses
```
not_requested, proposed, blocked, awaiting_ack, acknowledged, moving,
result_pending, confirmed, expired, failed, cancelled
```

The ledger's lifecycle is a **coarser, cross-domain view** over these, not a competing one.
The mapping is intentionally lossy in one direction only — the domain status is always
recoverable from the domain's own tables, so the ledger never becomes the sole record of
what the domain decided. If the two ever disagree, the domain tables win, and that
disagreement is a defect to be reported rather than reconciled silently.

Two specific overlaps are **not** duplicated in the ledger:

- The vent lane's `blocked` is a domain safety verdict. F03 records that a command was
  refused and why, but the verdict itself stays in `assess_operation_safety`.
- The pump's `cancelled` is terminal and distinct from `failed`. The ledger preserves the
  distinction; "cancelled" is not a flavour of failure.

---

## 4. What "CONFIRMED" is allowed to mean

`CONFIRMED` requires **independent qualified evidence**, not a device assertion:

| Resource | Confirming evidence | Not confirming |
|---|---|---|
| Pump | `PumpResultEvidence` with `delivered_ml`, `flow_ml_per_min`, `calibration_provenance`, `synthetic` flag | ACK; a run without measured volume |
| Window | `WindowResultEvidence` with `reported_state`, `reported_quality`, `provenance` | ACK; a bare "done" |

The `synthetic` and `provenance` fields are load-bearing: a simulated result must stay
labelled simulated, and an unqualified provenance cannot promote a state to `CONFIRMED`.
This mirrors the accepted pump rule that simulated deliveries are permanently marked and
never written to the measured-water ledger.

**F03 does not weaken this.** If evidence is insufficient, the state is `UNKNOWN`, and
`UNKNOWN` blocks unsafe follow-up per §2.4.
