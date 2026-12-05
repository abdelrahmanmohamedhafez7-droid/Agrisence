# Exact remaining interface blockers

## R1 — Cancellation does not release the reservation (SCOPED, not a defect in F03)

The accepted `cancel` transition moves the operation to `cancelled` and **does** release
`reservation_ml` (150.0 -> 0.0, measured), but leaves `reserved_dose_ml` at its creation value
(150.0 -> 150.0, measured). Two fields that both describe held volume therefore diverge after
cancellation.

Which field governs budget for a cancelled operation is a DOMAIN accounting decision. F03
asserts what the service does (`reserved_dose_ml` unchanged, `reservation_ml` released) and
claims nothing further — in particular it does not claim cancellation either returns or
retains budget.

**Needed:** a Central decision on whether `cancel` should release the reservation, or an
affirmed statement that reserved-but-cancelled volume is intentionally retained. **Owner:**
Central + domain service. **Cannot be closed inside F03** without changing accepted water
accounting, which is prohibited.

## R2 — Preparation has no expiry sweep

`f03_preparation_intent` rows can remain `prepared` indefinitely if a command is never
submitted. Nothing in F03 expires them, and this checkpoint deliberately does not add an
automatic reaper: automatic disposal of a possibly-dispatched intent is the blind cleanup the
brief forbids.

**Needed:** a reviewed reconciliation pass that cancels prepared-but-never-dispatched
operations against the domain's own state. Belongs to F04 or a later explicit checkpoint.

## R3 — Runtime authority remains simulation-only

The F03 local authority relation is a bounded simulation relation, not F02 transport
authorization. Real F02 authority integration is still a distinct F04 obligation. Nothing here
should be read as satisfying it.

## R4 — Qualified runtime acceptance still deferred

`QUALIFIED_RUNTIME_AVAILABLE=NO`; both canonical roots remain ABSENT. The runtime-identity
control **skips** by name and is not counted as a pass. No reconstruction was attempted and no
download retried. Final qualification must use the final corrected published candidate with
that control PASSING.

## R5 — F03-C disposal only covers the never-dispatched case

`cancel_prepared_operation` requires `command_created` or `command_acknowledged`. For a command
that may have been sent, started, or whose response was lost, no disposal path is provided by
design — the uncertainty must be retained. A reconciliation procedure for that case does not
exist yet.

## Not a blocker: connected stop

F03-B closed the stop interface using the pre-existing `transition`. No protected change was
required.
