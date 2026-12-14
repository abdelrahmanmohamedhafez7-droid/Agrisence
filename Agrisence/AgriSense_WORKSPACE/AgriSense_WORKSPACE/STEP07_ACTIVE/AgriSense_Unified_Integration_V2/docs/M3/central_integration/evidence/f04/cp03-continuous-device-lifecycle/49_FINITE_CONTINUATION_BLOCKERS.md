# Finite continuation — remaining blockers, not acceptance

Entry 45eca19; incremental candidate at this checkpoint remains incomplete. No
canonical runtime, app preview, physical actuation, merge or deployment occurred.

* SC01: durable deployment and gateway-environment expectations are independent of
  content; a rehashed foreign-deployment payload is refused. A rehashed payload and
  digest do not prove resistance to coordinated tampering with all durable state.
  Revalidate issuance body identity and immutable session correspondence against the
  accepted owner, and add causally targeted tamper and expiry negatives.
* SC02: fixture version 2 is broker-observed through normal F01 validation, but it is
  not a durable domain-owner version. Correlate the original run and a stop using the
  actual owner and its version history. Frozen F01 pump stop parameters are `{}`;
  F03 accepts optional `stop_operation_id`/`stop_operation_version`/`stop_reason`.
  Passing those F03-only keys unchanged to F01 is not a compatible stop wire.
* SC03: the raw-outcome mapping correction is narrow. F01 operation evidence carries
  no outcome, yet `f03_connected.admit_connected_operation_evidence` currently writes
  `outcome='completed'`; do not claim this as a device-reported outcome. Live gateway
  reconciliation passes `message.kind='operation_evidence'`, whereas the schema
  stores that evidence as a `result` row; reconcile selection must preserve that
  distinction and legacy exact replay while not inventing completion or qualification.
* SC04: existing OE fixtures at `test_f04_operation_evidence_connected.py` derive
  delivered volume from reservation and manually drive domain lifecycle transitions;
  these are not independent synthetic measurement or the requested end-to-end proof.
  Replace neither with invented evidence. The accepted contract needs a demonstrable
  device-simulator source of measured volume/duration, real event instants and a
  durable-owner version predicate. Existing receipt selection picks earliest measuring
  row across differing observations; resolve contradictory pre-confirmation evidence
  without arbitrary choice. Establish post-confirmation accounting/restart stability.
* SC05: real trusted broker wrong-direction refusal and causal in-memory transport
  direction-gate mutation are recorded in 47; final population regression remains.
* SC_T01-T12 mapping, qualified connected lifecycle, conflict/replay matrix, original
  stop, F03/F04 full regression, historical 382-node conservation and final frozen
  candidate results are not established. P4 is not modified or reopened. Central
  engineering acceptance remains false.
