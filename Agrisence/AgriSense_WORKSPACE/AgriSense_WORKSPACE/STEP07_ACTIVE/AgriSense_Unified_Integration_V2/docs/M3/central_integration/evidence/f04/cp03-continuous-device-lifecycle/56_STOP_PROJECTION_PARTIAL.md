# Stop projection — partial, F04 stop deliberately blocked

Entry 1089d60. `f03_wire.command_wire_parameters` is the one validated projection:
stop's internal correlation fields remain in the durable command and digest, while
F01 receives `{}`; unknown internal fields are refused. Build, F03 bind and F04
outbound correspondence use this same projection. The existing F03 original-run link
predicates were extracted into read-only `f03_domain.validate_original_stop_link`,
which the existing F03 adapter still calls; it does not transition by validation.

**Not a completed stop integration:** F04 currently refuses new stop issuance before
ledger submission and refuses dispatch of pre-existing stops. This temporary safety
gate prevents the newly buildable wire format from widening authority. The actual
ledger `submit` supersedes a live earlier operation version before dispatch; F04's
existing coordinator resolves pump preparations by request ID, not original stop
link. Enabling F04 stop without pre-submission target/scope/event/owner-version
validation would permit an invalid new stop to supersede its original run before it
was refused. The device must also compare the stop's wire operation identity to its
original run; the existing F03 legacy stop fixture uses a stop-local operation ID,
so it is not a device-side target proof. The safe next increment is the user-requested
read-only F04 owner-backed correlation before submission and again at dispatch,
including exact event replay and cross-store concurrency semantics, plus a real device
stop test. This checkpoint does not claim STOP-01–08 complete.

`junit-stop-bounded-regression.xml`: 139 passed (F04 connected lifecycle, projection,
F03 connected population). A focused run recorded 7 passes and 96 deselections.
These are not the requested final F03/F04 regression. SC03 and SC04 remain open.
The amended F03 connected file has a historical A5 pin; preserve that pin and record
this bounded authorized amendment rather than overwriting it. Source tested was the
worktree on 1089d60 before this checkpoint. No F01, F02, schema or P4 change.
