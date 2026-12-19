"""GC-G04 bounded alerts and notifications candidate.

G04 is a **consumer**. It owns exactly one durable store, one lifecycle, one outbox and one
indicator-intent contract, and it consumes -- never re-derives -- G02's durable handoff facts and
G03's scoped read-only receipt/inference projection. It does not schedule, does not capture, does
not run models and does not talk to a device.

Nothing here is accepted: this is a bounded engineering candidate under
`G04_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW`, with `PHYSICAL_ENABLEMENT=FALSE`.
"""
