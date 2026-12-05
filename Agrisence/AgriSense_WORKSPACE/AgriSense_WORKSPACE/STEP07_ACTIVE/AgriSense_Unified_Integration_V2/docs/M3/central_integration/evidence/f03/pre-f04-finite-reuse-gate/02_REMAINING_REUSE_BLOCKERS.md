# Remaining exact reuse blockers and recommendations

Nothing here is a request to re-open F03 architecture. Each item is a specific interface
that F04 needs and that does not exist today.

## B1 — Connected stop has no domain-correlation interface (BLOCKING)

`STOP_CONNECTED_UNSUPPORTED`. The F03 command's `operation_id` is F03's own submission
identity (`op-*`); the domain issues `sim-f03-*`. `PumpSimulation.transition(...)` requires
the domain id and the current domain version. A stop command therefore does not identify
which domain operation to stop, and deriving "the active operation on this resource" would
invent a correlation the command never carried.

**Needed:** either a durable F03→domain operation-identity correlation established *before*
a stop is dispatched, or an accepted service surface that stops by resource scope.
**Owner:** Central (interface decision). **Cannot be closed inside F03.**

## B2 — No read-only decision preview, so runtime can only be matched, not known (BLOCKING for arbitrary commands)

`PumpSimulation` exposes no public method returning the runtime a command *would* be
authorised for. `create_operation` derives it server-side and takes no runtime parameter,
correctly. So F03 can only supply a matching runtime when the caller independently computes
it from the same declared inputs using the accepted rule's arithmetic and rounding.

**Consequence today:** the fixtures do exactly that, from their own declared 150 ml ÷
105 ml/min, and this is disclosed in the test sources. **Consequence for F04:** a real
transport cannot construct an arbitrary pump command whose runtime is known in advance. The
mismatch is at least *refused* rather than silently substituted, so the failure mode is safe
— but it is still a failure mode.

**Needed:** a read-only decision preview in the accepted service, or an explicit decision
that F04 commands carry the *inputs* and let the service derive authority by reference.
**Owner:** Central + domain service. Adding such a surface is a protected-source change and
was therefore not attempted.

## B3 — Prepared-operation residue on runtime-authority disagreement (SCOPED WORK)

A refused runtime correspondence leaves a `command_created` operation record holding the
resource, and an honest retry with the corrected duration is refused for holding it. The
gate reports the mismatch under its own non-retryable reason rather than calling it a
transport refusal, so nothing false is claimed — but the residue has no disposal path.

**Needed:** a decision on cancellation/expiry/reconcile of a prepared record whose command
was never sent. **Owner:** Central. **Do not** make `RUNTIME_AUTHORITY_MISMATCH` retry-eligible
as a shortcut: that would automate a duplicate.

## B4 — F02 transport authority is still a bounded simulation relation (DEFERRED, as instructed)

F03's local authority is a bounded simulation relation, not F02 transport authorization. The
issuance snapshot now binds a command to the authority that issued it, which closes the
inheritance defect *within* that relation. Real F02 authority integration is F04 scope.

## B5 — Qualified runtime is still absent (UNCHANGED)

`QUALIFIED_RUNTIME_AVAILABLE=NO`. The runtime-identity control **skips** by name; a skip is
not a pass. No result in this gate is labelled qualified. No further reconstruction was
attempted and no download was retried.

## Recommendations

1. Decide B1 and B2 together: both are about F04 needing the domain's own authority
   *before* it acts. A read-only preview plus a scoped stop surface would close both.
2. Decide B3 before any F04 dispatch loop exists, so residue has a defined disposal path
   from the outset rather than being discovered under load.
3. Keep `RUNTIME_AUTHORITY_MISMATCH` out of `SAFE_RETRY_REASONS` permanently.
4. Do not treat the E01 fingerprint as tamper-proofing against a privileged writer. It
   detects between-session content change under the supported cooperating model, which is
   what was claimed and no more.
5. Resolve B5 before any qualification claim. The final qualification must use the final
   corrected published candidate with the runtime-identity control **passing**, not skipping.
