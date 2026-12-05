# F03_INTEGRATED_LIFECYCLE_REUSE_GATE — correspondence

Finite pre-F04 entry gate. One supported simulation lifecycle boundary, exercised through a
normal command-consuming path. F03 general reimplementation was not performed; the full
connected lifecycle remains PENDING and F04 is NOT authorized.

## R1 — `CONSERVE_EXISTING_DOMAIN_ACCOUNTING`

Measured, not asserted (`r1_accounting_projection.txt`, `probe_r1_accounting.py`):

| point | `reserved_dose_ml` | `reservation_ml` | `delivered_ml` | `uncertain_ml` | status |
|---|---|---|---|---|---|
| before cancel | 150.0 | 150.0 | 0.0 | 0.0 | `command_created` |
| after cancel | 150.0 | **0.0** | 0.0 | **150.0** | `cancelled` |
| after repeat cancel | 150.0 | 0.0 | 0.0 | 150.0 | `cancelled` |
| after reopen (fresh instance) | 150.0 | 0.0 | 0.0 | 150.0 | `cancelled` |

The two fields are different and are not described by one sentence: the live hold
`reservation_ml` **is** released to 0, while `reserved_dose_ml` is **retained** at 150. The old
reservation moves into `uncertain_ml`. No budget-release rule was introduced; whether the
accepted service treats cancellation as freeing capacity is its property, not F03's, and is
not claimed. No physical delivery is claimed from uncertain volume, and uncertainty is never
zeroed to admit another request.

## I01 — owned handle, release ordering, trusted baseline

- `AdmittedLedger.close()` publishes the durable record **while the lease is held** and
  releases the lease **last**, in nested `finally` blocks. Control wraps the real lease and
  reads the record state at the instant of release, so the ordering is asserted rather than
  assumed.
- `provision()` writes a `provisioned` baseline as a **trusted initial-provisioning act**.
  Re-admission now **requires** a clean existing record: a missing record on a provisioned
  assignment is a refusal, where previously absence was treated as "fresh" — which made
  deleting the record a way to reset the baseline silently.
- An `interrupted` or `active`-while-lock-free record refuses with an uncertain-close reason.
  The record's `fingerprint` is compared to the recomputed total typed digest, so a same-count
  content rewrite is refused.
- A raw `admit()` handle confers **no** connected authority: it holds no lease, publishes
  nothing, and its writes surface as unowned mutation at the next admission.
- Independent-holder control: a separate interpreter attempting concurrent admission fails
  with `ownership already held`, and succeeds after a clean release.

Not claimed: protection against privileged or non-cooperating writers.

## I02 — durable preparation identity

- `mark_prepared_command_linked` previously **ignored `command_id`**. It now persists the
  consuming command and refuses a second command presenting the same request, while an exact
  replay of the same command stays idempotent. `f03_preparation_intent` gained `command_id`
  (SCHEMA_VERSION 7 → 8).
- `_prepared_result` swallowed **any** query exception as `None`, which fell back to
  `create_operation` and fabricated a second domain operation. Only an unambiguous row
  absence now means "not prepared"; a lookup failure refuses before effect, as does a
  non-usable state or a conflicting command link.
- Scope is verified from the **service record's own** `resource_key`/`environment`, not from
  the caller's request echoed back.
- `bind_issued_wire` now checks the wire **body** against the durable command — resource,
  operation id and version, intent, parameters, expiry, mode, environment. Previously only
  F01 structure and the addressed session/boot/node were checked, so a well-formed message
  describing a different operation could be bound. The frame's own content digest is an
  independent earlier layer; the control re-seals it so the durable-correspondence check is
  the one under test.

## I03 — bound `pump_stop` through the normal path

- `ConnectedIrrigationAdapter.send()` refused **all** `pump_stop`; the stop witnesses called
  `stop_correlated_operation` directly — a helper invocation, not a command-consuming path.
  A `pump_stop` now travels submission → claim → reservation → dispatch into the accepted
  service transition, resolving its target from the exact domain operation and version
  recorded on the command.
- No selection by status: a stop that does not name its target is refused before effect.
- Verified in the control: operation count unchanged, `simulated_running` →
  `awaiting_confirmation`, exactly one stop event, `delivered_ml == 0`, and the F03 link
  records the same operation the stop addressed.
- A stale target version refuses with no domain mutation.

## R2 — bounded residue reconciliation

`reconcile_abandoned_preparation` is deliberately narrow. Eligibility is **proven**, never
assumed: the intent is `prepared`, no durable command consumed the request, and the domain
operation is still in a prepared, unstarted state. Anything else returns
`reconciled: False` with a reason and changes nothing.

There is no timer, no periodic reaper, no deletion and no widened budget. The event identity
is derived from the request, so a repeated reconciliation asks about the **same** event.

## R5 — uncertainty preserved

`linked` residue, started operations, and possibly-started operations are **not** eligible.
The `linked` state is disqualifying on its own, independently of whether a command row is
found — measured as a separate control because the command-lookup guard otherwise masks it.
A safe unresolved refusal is the final disposition.
