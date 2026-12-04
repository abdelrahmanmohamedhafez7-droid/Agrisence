# D05 — independent worker lifecycle · D06 — scoped read contract

## Part A — D05 worker lifecycle

### A.1 What exists to attach to

`api/app.py` has **no** `on_event`, **no** `lifespan`, and no scheduler
(`grep -rln "threading.Thread|BackgroundTasks|asyncio.create_task|scheduler|lifespan"`
over non-test backend source returns only `iot/f02_b23_executor.py`, which is frozen
B4 code and not a general worker). There is therefore no existing lifecycle to reuse:
the startup boundary is a genuine new integration point.

### A.2 Proposed lifecycle

| Aspect | Design |
|---|---|
| Startup boundary | A single explicit entry point, `F02CWorker.start()`, called from the application bootstrap. Not from module import (import must stay side-effect free, as F03/`attest_application` established). |
| Recovery initialization | First cycle is a normal cycle. There is no replay cursor to restore (D04 §6), so "recovery" is indistinguishable from "evaluation". |
| Scheduling policy | Fixed-interval loop with a monotonic sleep, or on-demand `evaluate_once()` for tests. Interval is policy (**D08-D9**). |
| Evaluation cycle | `read evidence → project → one transaction` (D04 §5) |
| Ownership / lease | None proposed (D04 §4, **D08-D8**) |
| Shutdown / cancellation | `stop()` sets an event; the loop finishes the current transaction and exits. A cycle is never abandoned mid-transaction: `BEGIN IMMEDIATE` guarantees rollback on abandonment, and the loop checks the stop flag **between** transactions only. |
| Failure handling | A cycle exception is caught, recorded in `f02c_evaluation_cycle` as `outcome='failed'` with `reason_code`, and the loop continues after the interval. The worker never dies silently and never spins. |
| Restart / reconciliation | No-op by construction (D04 §6) |
| Health / degraded reporting | `outcome` + `finished_at_utc` age of the newest cycle row. A stale cycle is *itself* observable, which is how a dead worker is detected. |
| DB unavailable | Cycle refuses (`outcome='refused'`), worker stays alive, retries next interval. It does **not** cache projection in memory and does **not** serve stale in-memory state to readers. |
| Authority unavailable | Same as DB unavailable — fails closed to `UNKNOWN`, never to a permissive default |

### A.3 Separation from G02

This is deliberately **not** a scheduler framework. It has one job, one interval, one
transaction shape. G02 (`§6.7`) owns durable general scheduling for climate windows,
soil rules, capture jobs, backoff and dedup. Nothing here is designed to be extended
into that. If G02 later needs to absorb this, it can — the worker has no proprietary
mechanism to unwind.

### A.4 Independence from clients

The worker reads only durable tables. It has no dependency on Flutter, on Swagger, on
any HTTP request, or on the API process being up. Verified:
`grep -rlinE "flutter|swagger"` over `iot/ api/ services/` returns exactly one hit —
`api/app.py:71`, a comment about CORS *origins* for Flutter Web. There is no Flutter
code, no generated client and no Swagger-UI dependency in the backend. Requiring
nothing of a client is a weaker claim than requiring no client to exist, and the
weaker claim is the true one.
Acceptance requires demonstrating a nonempty projection produced with the API process
and all clients stopped (D07 matrix row 19).

### A.5 Carried-forward shared-tooling qualifications

From Section 5 of the Central decision, applying to any future F02-C live campaign:

1. Live server execution is **not** demonstrated by any prior acceptance; F02-C must
   not claim it either unless actually performed.
2. The isolated copy+sidecar inspection established the observed WAL-only case only.
   A worker that runs continuously while writers are active must establish its own
   quiescence or coherent-snapshot authority before certification — the F03 probe is
   **not** sufficient authority for an arbitrary concurrent workload.
3. Synthetic fixture declarations are not measured application-path observations.
4. Retained-descriptor identity refusal does not generalise to every handshake case.

Concretely for F02-C: the worker **is** a concurrent writer, so qualification 2 bites.
The design mitigates it by keeping the worker's write a single short
`BEGIN IMMEDIATE` transaction and by requiring WAL-aware verification in any live
acceptance. It does not claim the F03 probe answers this.

## Part B — D06 scoped read contract

### B.1 The blocker, stated plainly

The backend has **no HTTP authentication**. `grep -c 'def verify|api_key|Bearer|HTTPBearer|Security('`
over `api/app.py` returns 0. The only protected route uses an HMAC trusted-adapter
token for one deployment secret. And the source is explicit that farm/plot is not an
authority:

> `api/app.py:391` — *"Farm/plot is a persistence/routing scope, not an authentication boundary."*

Therefore "ensure scoped authorization and tenant isolation" cannot be satisfied by
reusing an existing mechanism, because none exists. Two honest options:

| Option | Meaning | Consequence |
|---|---|---|
| **T1** | Serve status only on the existing trusted-adapter-token route | Reuses an accepted mechanism; single-deployment scope; no tenant separation |
| **T2** | Introduce a reviewed read principal + tenant scope resolver | Correct multi-tenant behaviour; new authority surface; larger review |

Recommendation: **T2**, but it is genuinely Central/owner policy because it introduces
a new authorization authority into the backend and G01 (`§6.7`) is where
users/roles/membership legitimately land. T1 is the bounded-scope fallback.
This is **D08-D6**, the highest-consequence decision in this packet.

### B.2 Proposed read shape (host- and transport-agnostic)

```
GET /api/v1/iot/status/{node_id}
{
  "node_id": "...",
  "scope": { "tenant_id": "...", "farm_key": "...", "plot_key": "..." },
  "liveness": {
    "state": "ONLINE" | "DEGRADED" | "OFFLINE" | "UNKNOWN",
    "reason_code": "...",
    "last_accepted_receipt_at_utc": "...",
    "evaluated_at_utc": "...",
    "last_claimed_status": { "value": "online", "at_utc": "...", "authority": "device_claim" }
  },
  "channels": [
    { "channel_id": "...", "measurement_type": "...",
      "freshness": "FRESH" | "STALE" | "UNAVAILABLE" | "UNKNOWN",
      "reason_code": "...",
      "last_eligible_observation_at_utc": "...",
      "last_normalized_value": 23.4, "last_normalized_unit": "degC",
      "evaluated_at_utc": "..." }
  ],
  "binding_revision": 7,
  "boot_id": "...",
  "policy": { "thresholds_approved": false, "policy_version": null }
}
```

Design constraints honoured:

- `last_claimed_status` is nested under `authority: "device_claim"` so it cannot be
  misread as the server verdict — the vocabulary collision in §2 of D02 is defused at
  the wire, not just in prose.
- `policy.thresholds_approved:false` is explicit. A consumer sees *why* everything is
  `UNKNOWN` instead of assuming the device is dead.
- Explicit `UNKNOWN`/`UNAVAILABLE` are normal values, not 404/500.
- No credentials, no principal internals, no credentials refs, no raw frames.
- `evaluated_at_utc` per subject lets a consumer detect a stale projection without
  trusting the client's clock.

### B.3 Scope enforcement

Whatever option is chosen, the read path must:

1. Resolve the caller's authorised tenant set **server-side** before touching the
   projection.
2. Filter `WHERE (mode, environment, tenant_id) IN authorised`, never from a
   client-supplied tenant.
3. Refuse (404-equivalent, not 403-with-detail) a node outside that set — the accepted
   ingress pattern already does exactly this: *"Anything missing, retired or
   contradictory is `not_authorized`, and the caller cannot tell which."*
   Reusing that disclosure discipline is deliberate.
4. Never accept farm/plot from the query string as authority. Farm/plot may narrow a
   result only after the tenant is resolved.

### B.4 No frontend authority

Neither Flutter nor the Engineering GUI may become the source of backend status. The
contract is one-way: the backend projects, clients render. No client-supplied
timestamp or state may refresh a projection — there is no write path on this contract
at all.

No frontend implementation is proposed or authorised here.
