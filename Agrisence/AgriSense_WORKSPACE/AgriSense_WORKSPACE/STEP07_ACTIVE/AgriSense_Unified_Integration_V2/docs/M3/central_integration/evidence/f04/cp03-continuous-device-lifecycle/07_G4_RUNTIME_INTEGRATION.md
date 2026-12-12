# G4 — Runtime Integration Corrections, Pump Lifecycle, Degraded Observations

**Gate:** G4 of F04 CP03 — continuous device lifecycle
**Status:** `GATE_PASSED` — C1–C5 closed, pump lifecycle and degraded observations implemented
**Basis:** New Central Engineering's five concrete source findings against the published runtime.

> Development checkpoint. `DEVELOPMENT_CHECKPOINT=G4`, `PHASE_COMPLETED=false`,
> `CENTRAL_ENGINEERING_ACCEPTED=false`, `FULL_RUNTIME_QUALIFICATION_PENDING=true`,
> `G5_G8_REMAINING=true`.

---

## 1. Environment

The session survived; nothing was rebuilt.

| Component | Identity |
|---|---|
| CPython | 3.12.12 |
| SQLite | 3.50.4 |
| OpenSSL | 3.0.20 |
| zlib | 1.3.1 |
| Mosquitto | 2.0.23 (source build) |
| Paho MQTT | 2.1.0 (isolated venv) |

`_ctypes` remains **absent**. Runtime label unchanged: `SUPPLEMENTARY_RECONSTRUCTED_RUNTIME`.
Canonical qualification is still not established and is **not** claimed by this gate.

## 2. The five corrections, as measured

Each was verified against the source before being changed. None was hypothetical.

### C1 — receipt routing (**confirmed defect**)

`ContinuousRuntime._pump_ingress` branched on `delivery_kind == 'receipt'`.

Measured facts:

- `iot/f04_transport.py:84` — `INBOUND_DELIVERY_KINDS = ('telemetry', 'heartbeat', 'ack', 'result')`.
- `iot/f01_contracts.py:581` — the full kind set is `telemetry, heartbeat, command, ack,
  result, capture_request, capture_status, image_upload, image_receipt`
  (+ `operation_evidence` on v3). **There is no `receipt` kind.**
- `iot/f04_mqtt_adapter.py:613` — `delivery_kind = deliver_on or 'telemetry'`.

So the receipt branch was **unreachable in production**, and every ACK silently took the
ingress path. Fixed by routing on the transport's own constant:

```
telemetry, heartbeat -> Gateway.ingest
ack, result          -> Gateway.admit_receipt
anything else        -> refused as unsupported_delivery_kind, never guessed
```

`_INBOUND_KINDS = frozenset(INBOUND_DELIVERY_KINDS)` — taken from the transport rather
than restated, so a local copy cannot drift from the boundary it describes.

### C2 — outcome classification (**confirmed defect**)

`admit_receipt` returns `acknowledged` (an ACK) or `recorded` (a result), plus
`reconciliation_required`. It never returns `accepted`. Measured from
`iot/f04_gateway.py:636`.

The full gateway vocabulary is `accepted, acknowledged, recorded, refused, possibly_sent,
reconciliation_required`. The runtime now classifies in that vocabulary and the counters
keep the claims apart:

| Counter | Means |
|---|---|
| `ingress_admitted` / `ingress_refused` / `ingress_duplicate` | F02 ingress |
| `receipts_acknowledged` | the device says it received the command |
| `receipts_recorded` | the device reported a result |
| `receipts_uncertain` | possibly-sent; never retried blindly |
| `reconciliation_required` | the ordering boundary saw authority move |

A transport acceptance is not a device ACK, and an ACK is not domain completion. The
counter set makes it impossible to report one as the other.

### C3 — trusted configuration by omission (**confirmed defect**)

The check was `config = getattr(transport, '_config', None); if config is not None:` —
so a look-alike transport with no `_config` **skipped the trusted-forwarding requirement
entirely**. Absence of configuration is now a refusal, not an exemption:
`the integrated runtime requires a transport that declares its trusted forwarding
configuration … absence of configuration is not an exemption from that requirement`.

`integrated_gateway(...)` in the shared harness gives `enforce_preflight` a **secure**
default, so the G3 development seam has to be typed deliberately.

### C4 — outbox wiring (**confirmed defect**)

`_drain` called an injected callback. It now drives the accepted boundaries directly:
`Gateway.claim_next` → `Gateway.dispatch_claimed`, which is the same durable F03 route
the accepted F03 tests use. No second outbox, no second ledger.

**Receipt source identity** was `observed_topic.rsplit('/', 1)[-1]` — a
device-influenced string. It now derives from server-owned provenance only (the
forwarded topic the broker plugin assigned, the authenticated principal ref, the
credential version, the environment), and **refuses** when that provenance is absent
rather than falling back to the topic.

A latent defect was found here: `dispatch_claimed` returns a **dict**, not an object.
The first implementation read it with `getattr(outcome, 'dispatched', False)`, which
silently yielded `None` for every field — so a real dispatch was counted as a refusal.
Corrected to read the documented contract, and a non-dict return is now a hard
`RuntimeFailed` rather than a silent misclassification.

### C5 — degraded observations (**confirmed defect**)

`states_from` filled every absent channel with a nominal default. That is legitimate for
an explicitly *nominal* scenario constructor and a fabrication for a sensor that is
missing, stale, invalid or self-contradictory.

New `DegradedObservation` in `iot/f04_main_node.py`:

| Situation | Representation |
|---|---|
| channel **missing** | omitted from the frame (14 readings), never defaulted |
| channel **stale** | carries its last value with quality `stale` |
| channel **invalid** | quality `fault`, and a value is **refused** alongside a fault |
| channels **conflicting** | both marked `unknown`; neither is chosen |

`NOMINAL` and `states_from` are preserved untouched as the explicit nominal path.
Substitution is opt-in via `nominal_for_unspecified=True`, visible at the call site.
F01's vocabulary (`ok, good, fault, stale, unknown`) is enforced; an invented quality is
refused.

## 3. Results

```
tests/test_f04_lifecycle_corrections.py   17 passed
tests/test_f04_pump_lifecycle.py           5 passed
tests/test_f04_continuous_runtime.py       6 passed
tests/test_f04_main_node.py                9 passed
                                          ─────────
                                          38 passed in 122.49 s   (broker environment)
```

Default database **absent** after every run; **0** surviving mosquitto processes.

### Historical populations — preserved, not relabelled

| Set | Result |
|---|---|
| F04 isolated (11 pre-existing modules) | **153 passed**, 18 skipped — identical to the published figure |
| G1 trust consumption + broker-to-F02 chain | 11 passed (broker) |
| G1 trust consumption, isolated | 5 passed, 5 skipped (broker-dependent) |

The 18 skips are broker-dependent controls that correctly refuse to report green without
a broker. They are counted as skips, never as passes.

## 4. Mutation matrix — 17 mutants, 17 killed

Run through `/home/user/recovery/mutate.py`, which enforces the hygiene rules the G3
incident taught:

- the working source is compared to a recorded pristine sha256 **before** mutating, and
  the run aborts if they differ;
- every edit must match exactly once, so a partly-applied mutation cannot score;
- the **imported** module's `__file__` is printed, so a mutation to a file that is not
  the one imported cannot score;
- restoration is verified by sha256;
- a syntax or collection failure is **discarded**, never counted as a kill.

| # | Mutation | Killed by |
|---|---|---|
| M-C1-1 | `'receipt'` restored to the receipt-kind set | G4_d |
| M-C1-2 | unknown kind routed to ingress instead of refused | G4_e |
| M-C2-1 | receipt success tested against `'accepted'` (the original defect) | G4_a |
| M-C2-2 | duplicate ingest counted as a refusal | G4_b |
| M-C2-3 | uncertain receipt folded into refusal | G4_c |
| M-C3-1 | missing transport config treated as an exemption (the original defect) | G4_f |
| M-C3-2 | trusted-prefix check dropped | G4_g |
| M-C3-3 | forwarding made optional again | G4_h |
| M-C4-1 | source id sliced from the delivery topic (the original defect) | G4_i |
| M-C4-2 | principal identity dropped from the source id | G4_i |
| M-C4-3 | missing provenance falls back to the topic | G4_j |
| M-C5-1 | missing channel silently takes the nominal value | G4_k |
| M-C5-2 | degraded channel keeps a healthy quality | G4_m2 |
| M-C5-3 | faulted channel allowed to carry a value | G4_m2 |
| M-C5-4 | invented quality accepted | G4_m2 |
| M-C5-5 | conflicting channels silently resolve to one | G4_l |
| M-C5-6 | empty frame emitted | G4_m |

Confirmation of every restore (working source byte-identical to pristine):

```
f04_runtime.py     be57d82c4bee69d9afcfd75b88657d09cd27dfe8c2bc5447441ffc6cc34c9a8b
f04_main_node.py   84adfdad779e56b34f7a856575dc3ff7304a7adfbb638d7ece75033da54dca28
```

### Two calibration failures found and fixed

Both are recorded because they were **control defects that would have produced a false
mutation matrix**, not merely test bugs.

**(1) Five survivors on the first run.** `G4_b` asserted only on the classifier and never
on `RuntimeCounters.count_ingest`, leaving the duplicate branch unconstrained.
`G4_k`/`G4_l`/`G4_m` did not reach the guards they named. The controls were strengthened
rather than the mutants being dropped.

**(2) Guard masking.** `G4_m` wrapped construction *and* `.readings()` inside one
`pytest.raises`. The three `__post_init__` guards fired at construction — but when a
guard was removed, `.readings()` raised for an **unrelated** reason (an unspecified
channel) and the control still passed. The mutation was therefore "surviving" while the
control looked green. Fixed by asserting the **specific refusal message** per case and by
splitting out `G4_m2`, which asserts each `__post_init__` guard refuses on its own
construction. This is the same class of error as the G3 survivor: a control that passes
for a reason other than the one it names.

## 5. Pump lifecycle

Implemented through the accepted APIs, not around them: `prepare_pump_request` mints the
operation and its authority; `Gateway.issue_command` reads current F03 authority and
derives the wire frame; `claim_next`/`dispatch_claimed` drive the durable outbox.

| Control | Claim | Result |
|---|---|---|
| `G4_P1` | domain preparation → authority → command → outbox claim | PASS |
| `G4_P1b` | the same run reaches the wire; transmitted digest == durably bound issued wire | PASS |
| `G4_P5` | an expired command is refused and never records `SENT` | PASS |
| `G4_P6` | a consumed attempt cannot be claimed again | PASS |
| water | reserved > 0, delivered == 0 before execution; conservation holds | PASS |

**No test names its own runtime.** `authorized_runtime_s` comes from the value the pump
service persisted, read back through `service.get(...)`.

Water accounting is read from `PumpSimulation.accounting_for_resource` — the accepted
model. Nothing derives delivered litres from the `flow_pulses` counter.

Two capability gaps are recorded honestly rather than papered over:

- **P2 (authorized stop)** is not exercised here. `ConnectedIrrigationAdapter` supports
  `pump_stop` as a correlated transition, but driving it needs an operation already in
  the right state plus the stop-correlation keys. It is carried to the G4 remainder
  rather than claimed.
- **P3/P4 (low-water local refusal, flow fault)** require the domain's refusal paths to
  be driven from a device-side condition. Not claimed at this checkpoint.

## 6. Non-claims

- The pump is a **simulator**. No physical actuation occurred. `PHYSICAL_ACTUATION_AUTHORIZED=false`.
- Water is accounted by the accepted simulation model only. No delivered volume is
  inferred from uncalibrated flow pulses.
- A device ACK is not domain completion, and no control here treats it as such.
- The window/ventilation work (§6 of the packet) is **not** done at this checkpoint.
- Canonical runtime qualification is **not** established; results are
  `SUPPLEMENTARY_RECONSTRUCTED_RUNTIME` and must not be relabelled.
- No protection is claimed against arbitrary privileged same-interpreter modification.
