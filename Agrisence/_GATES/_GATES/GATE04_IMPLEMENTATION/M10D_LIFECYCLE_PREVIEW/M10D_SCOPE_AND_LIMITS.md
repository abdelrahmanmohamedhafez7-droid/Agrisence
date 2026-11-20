# M10D Boundary — Read-only Scoped Lifecycle Projection

Scope: 5-part identity, six current scoped readings, current M10B in-memory no-op ACK.

Outputs: lifecycle_phase, ack_state, scoped snapshot SHA/sequence, matching status, explicit all-false execution/persistence flags.

Safety: No read of M10A history (status `not_queried`); no decision history writes (`not_recorded`); no agronomic evaluation; no remote simulator, no hardware; no receipt token exposure.

`noop_observed` proves only a correlated local deterministic no-op ACK, **not** a real irrigation simulation, planting clearance, or validated agronomic outcome.

`no_event_or_expired` does not prove that no event ever existed; the registry is ephemeral. `snapshot_superseded` explicitly invalidates old ACK for a new snapshot.

Full lifecycle persistence, decision event history, and external simulator integration are future stages requiring distinct contracts, source review, and acceptance tests.
