# D08 — Decision table: only what is genuinely unresolved

**Status:** `DESIGN_ONLY`

This table contains **five** decisions. Everything else in the F03 design was fixed by the
master plans, by the accepted contracts, or by Central's own instructions — and re-asking
those would be noise. §3 lists what is already decided, so the difference is visible.

For each open decision: options, trade-offs, and a recommendation. **None is implemented.**
Each needs a decision before CP02; none blocks CP01 acceptance.

---

## D-1 — Ledger host: separate file, or `f03_*` namespace in one file?

| Option | Trade-off |
|---|---|
| **A. Separate SQLite file** (recommended) | independent retention/backup/vacuum; explicit lifetime; can move to a server DB later. Costs one more file to back up and one more connection |
| **B. `f03_*` namespace in the existing file** | one file to manage; no second connection. Cross-database coordination becomes within-file, but the disposable-projection and durable-ledger lifetimes are mixed — the failure mode is dropping the wrong table |

**Recommendation: A.** The lifetime difference is the deciding factor, not performance.
`f02c_*` is rebuildable by re-running a worker cycle; a command ledger is not.

**Either way**, the no-cross-database-atomicity rule (D04 §2) stands. Option B does not make
atomicity free, it only makes it cheaper — and adopting B would tempt an implementation into
claiming it. If B is chosen, that temptation must be explicitly refused in review.

---

## D-2 — Who mints `command_id`?

| Option | Trade-off |
|---|---|
| **Server mints, device echoes** (recommended) | the device cannot invent an identity; retry semantics are server-controlled; matches F01 `Command` where the server sends `command_id` |
| Device mints its own execution id | natural for devices, but makes a replay indistinguishable from a fresh command and puts identity control on the least trustworthy party |

**Recommendation: server mints; the device may mint a *separate* execution id if it needs
one.** The two must not be conflated — that is the same collapse D02 forbids, one level
down.

---

## D-3 — Where does expiry get its clock?

| Option | Trade-off |
|---|---|
| **Server clock at dispatch, device clock re-check** (recommended) | two independent clocks; no single point that a skew defeats; complexity is one comparison per side |
| Server clock only | simpler; a device offline past expiry needs the server to have abandoned first — which it will, but the device has no defence if a queue survives |
| Device clock only | unacceptable: the server would authorize commands it cannot reason about |

**Recommendation: both, with the server's authoritative for ledger state.** A discrepancy
is recorded, not resolved.

---

## D-4 — Retention of ledger rows

| Option | Trade-off |
|---|---|
| **Indefinite in simulation** (recommended for CP02) | trivial, auditable, no invented policy. Storage growth is a non-issue at simulation volume |
| Time-based purge | requires a retention period — **a production parameter this checkpoint is not authorized to invent** |
| Purge on confirmation | destroys the evidence that a command was ever issued, which is the ledger's purpose |

**Recommendation: indefinite, and treat retention as a G01/deployment decision when a real
policy exists.** Explicitly: **no retention duration is proposed**, because proposing one
would be inventing an operational parameter.

---

## D-5 — Reconciliation trigger

| Option | Trade-off |
|---|---|
| **On start-up, plus on transport reconnect** (recommended) | covers both crash recovery (D05 §4) and broker outage (D05 §6); the reconnect path is where abandon-before-dispatch ordering matters |
| Start-up only | leaves the reconnect case to per-dispatch checks; correct but the outage-abandon rule becomes implicit |
| Periodic sweep | needs a cadence — another invented parameter; and a sweep that overlaps a dispatch pass introduces the concurrency the design otherwise avoids |

**Recommendation: the two event-driven triggers, no periodic sweep**, for the same reason
D-4 refuses a retention period: a cadence is an operational parameter without an owner.

---

## 3. Already decided — **not** open for re-asking

Listed so it is clear these were settled upstream and are not being reopened:

| Settled | By |
|---|---|
| Six separate identities, no collapse | V4 §6.4 (device/resource separate; exact command/event correlation) |
| `pump v1:[farm,plot]`, windows `vent_v1:[farm,plot,"a"\|"b"]` | accepted `pump_simulation.resource_key`, `vent_contracts.vent_resource_key` |
| No windowless/legacy default | V4 §6.4 ("no legacy windowless default") |
| Reuse pump and vent state machines | V4 §6.4 |
| No new wire protocol | accepted F01 `f01-msg/3.0` |
| ACK ≠ completion; receipt ≠ physical outcome | V4 §6.4, and accepted F02-C `physical_state` |
| No cross-database atomicity claim | Central's instruction; reinforced by D04 §2 |
| No exactly-once claim | Central's instruction; D05 §3 |
| Simulation-only, G01 owns public auth | Central's instruction; D06 |
| No production tables, no migrations, no physical actuation | Central's instruction |
| F03 implementation not authorized | Central's decision; `F03_EXECUTABLE_SOURCE_CHANGES=0` |

---

## 4. What CP02 would need from a reviewer

Not a decision, but the gate: authorization to begin F03 implementation, and answers to
D-1 through D-5. Nothing in this package presupposes any particular answer — the design is
written so that **A** is recommended in each case without making the others incorrect,
except D-3's "device clock only", which is a genuine defect rather than a preference.
