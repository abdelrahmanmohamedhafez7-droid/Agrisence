# CP03 Batch 2 — both window lanes through the same seam

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

**Entry HEAD** `be8b7efdb02cd13ed889ae67170eaf338006cd24`

---

## 1. The structural difference from the pump path, stated plainly

The pump domain has an accepted **preparation** seam: `f03_prepare` writes a durable
intent naming an operation, so correlating a pump command only **reads** it. The vent
domain has none. Its accepted adapter creates the operation when the command is
performed.

That means a window correlation **is a domain effect**, and pretending otherwise would
be the exact conflation Central refused. It is now recorded as such:

* `CorrelationRecord.domain_effect` is `True` for a window correlation and `False` for
  a pump correlation;
* `Gateway.dispatch_claimed` returns `correlation_had_domain_effect` so a caller cannot
  read "correlated" and assume "nothing happened in the domain".

The operation is created on the command's **own** recorded `desired_state`, with the
derived correlation event id as its idempotency key, so a replayed correlation resolves
the same operation rather than creating a second one.

## 2. What was genuinely driven, and what is still not claimed

`reconcile_window` walks the vent service's real five-step machine:

```
awaiting_ack --acknowledge--> acknowledged --movement_start--> moving
             --result_pending--> result_pending --confirm--> confirmed
```

Every step is the service's own method on the operation's own current version. The
confirmed position is the **command's** recorded `desired_state` — never a binding
default and never a coordinator guess — and the evidence is stamped
`provenance='synthetic_fixture'`, because there is no limit switch on this inventory.

`result.physical_position_confirmed` is `False` on every return path. The seam does not
claim a measured position, and a test asserts that against the persisted confirm event
rather than against our own prose.

## 3. Four real defects found while doing this, each fixed at its cause

| Symptom | Cause | Fix |
|---|---|---|
| every window dispatch refused `domain_correlation_refused` | the coordinator's vent calls took the ISO string `_now()`, but the vent service takes a `datetime` | `_now_dt()` / `_as_dt()` used explicitly at every vent call site |
| ACK reconciliation returned `acknowledgement_already_recorded, status='expired'` while the persisted row said `awaiting_ack` | `project_operation` defaults `now` to the **real** clock, and the vent `status` is a lazily computed field — a noon scenario read at wall-clock time looks 30 s+ past its acknowledgement deadline | readers take the reconcile instant explicitly |
| confirm produced `failed` / `result_not_ok` | `window_domain` defaulted `reported_quality='uncertain'`, and the service refuses to confirm anything but `ok` | quality is stated by the binding; a weaker caller still gets an honest `failed` |
| confirm produced `failed` / `evidence timestamp is in the future` | the device attested wall-clock time while the scenario ran at its daytime instant | the scenario clock is shared by the device, so the attested instant is the scenario instant |

No gate was loosened for any of these. The vent controller's Rule 3 daytime requirement,
the vent service's state machine and its evidence rules are all untouched and still able
to refuse.

## 4. Results

| Run | Result |
|---|---|
| `tests/test_f04_domain_reconciliation.py` (R1–R5, both lanes parametrized) | **6 passed** in 267.20 s |
| regression incl. window connected / dual window / runtime routing | **95 passed** in 525.35 s |

Protected paths verified pristine by `git diff --stat HEAD`: `iot/f03_domain.py`,
`iot/f03_outbox.py`, `iot/f03_ledger.py`, `iot/f03_prepare.py`, `iot/f04_runtime.py`,
`iot/f04_mqtt_adapter.py`, `iot/f04_main_node.py`, `iot/f04_camera_node.py`,
`services/pump_simulation.py`, `services/vent_simulation.py`.

## 5. Not established by Batch 2

The C01/C04 residuals (runtime duplicate-counter projection, malformed-message
containment, lost ACK/result/in-flight restart) and the A5/A6 discharges remain.
