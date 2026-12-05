# D04 — Ledger, inbox and outbox

**Status:** `DESIGN_ONLY` — no table, no function, no migration is created by this document

This is the smallest durable structure that satisfies F03's stated needs (D01 §3) without
duplicating the domain state machines or claiming a guarantee the host cannot provide.

---

## 1. Recommended host

**Recommendation: a separate SQLite database file, owned by F03, alongside — not inside —
the accepted `GreenhouseStore` and F02-C extension.**

| Option | Verdict | Reason |
|---|---|---|
| Extend `GreenhouseStore` | **rejected** | authorized scope explicitly excludes `GreenhouseStore` changes; and a command ledger has a different retention and vacuum profile than the irrigation ledger |
| Extend the F02-C extension | **rejected** | `f02c_*` is a *projection* namespace, disposable and rebuildable by re-running worker cycles. A command ledger is not rebuildable: losing it loses the record of what was authorized. Mixing a disposable namespace with a durable one is how an operator ends up dropping the wrong table |
| **Separate SQLite file, F03-owned** | **recommended** | independent retention, independent backup, explicit lifetime; can be moved to a server database later without touching domain code |
| Same file, separate `f03_*` namespace | acceptable fallback | only if the operator insists on one file; then the no-cross-atomicity rule below becomes *within-file* coordination, which is easier but still not free |

The recommendation is deliberately *not* "a new server". SQLite local simulation policy is
the accepted storage decision, and F03 does not have authority to propose a PostgreSQL
migration.

---

## 2. **No cross-database atomicity — this is a hard limit**

**F03 does not claim, and must not be designed as if, a command can be recorded and a
domain operation changed in one atomic transaction.** They live in different databases.
SQLite's `ATTACH` does not give cross-database atomicity under WAL without a hot journal
protocol that this project has not adopted and does not need.

Stated as an invariant:

> There is no instant at which "the command was authorized" and "the domain operation was
> created" are both durably true or both durably false.

The design therefore uses **ordered, recoverable steps with an explicit recipient state**,
not a distributed transaction:

1. **Domain first.** Call the domain (`VentSimulation.create_operation` /
   pump equivalent). It returns an operation identity, or refuses. This is the authority
   decision; it must happen in the domain's own transaction.
2. **Ledger second.** If and only if the domain returned an operation, write the ledger row
   that *references* it. This is a second, independent commit.
3. **The gap is a real state.** A crash between (1) and (2) leaves a domain operation with
   no ledger row. That is detectable (`domain operation with no referencing ledger row`)
   and is reconciled in D05 — it is **not** silently repaired by inventing a ledger row
   whose authorization cannot be proven.

The reverse order would be worse: a ledger row claiming authorization for an operation the
domain never created is a fabricated authority record.

**A consequence worth stating plainly:** because there is no cross-database atomicity, F03
cannot promise that every authorized command has a ledger row. It can promise that every
ledger row is safe, and that orphans are found.

---

## 3. No duplicate irreversible effects

The asymmetry that makes this tractable: **recording is idempotent, acting is not.**

| Effect | Reversible? | Protection |
|---|---|---|
| writing a ledger row | yes (keyed) | primary key on command identity |
| writing an outbox intent | yes (keyed) | unique `(command_id, attempt_no)` |
| writing an inbox receipt | yes (keyed) | primary key on receipt identity |
| transmitting a command | **no** | must be guarded by the outbox state, not by hope |
| moving a window / running a pump | **no** | the domain's own interlocks; F03 never actuates |

F03's rule: **a command may be transmitted more than once; an irreversible physical effect
may not be caused twice by that duplication.** These are reconciled by requiring the
*device* to be idempotent on `command_id` (the contract already carries it, along with
`command_sha256`), and by the receiver refusing a `command_id` it has already executed.

This is why D02 separates `command_id` from `operation_id`: a re-transmission is
distinguishable from a re-issue, so the device can deduplicate the former while obeying the
latter.

---

## 4. Smallest schema

Four tables. Nothing below is created by this checkpoint.

### 4.1 `f03_command_ledger` — the authority record

| Column | Purpose |
|---|---|
| `command_id` | PK part; server-minted, from F01 `Command` |
| `operation_id`, `operation_version` | reference to the domain operation |
| `device_id` | expected device (`DEVICE_IDENTITY`) |
| `resource_type`, `resource_key` | `pump`/`window` + the exact `v1:`/`vent_v1:` identity |
| `intent`, `parameters_json` | typed intent, e.g. `window_state` + `{"desired_state":"open"}` |
| `expires_at_utc` | from `Command.expires_at`; D05 makes this binding |
| `authorized_at_utc`, `authority_session_id`, `authority_boot_id`, `authority_binding_revision` | **who** authorized it, in the F02-C sense |
| `disposition` | `DESIRED`/`AUTHORIZED`/`EXPIRED`/`REFUSED`/`CANCELLED` — the server-side half of D03 |
| `command_sha256` | integrity binding for ACK/result matching |

PK `(command_id)`. The authority columns are not decoration: without them a ledger row is
an assertion that *someone* authorized something, which is the failure mode A02 was
corrected for.

### 4.2 `f03_command_outbox` — delivery intent

| Column | Purpose |
|---|---|
| `command_id`, `attempt_no` | PK `(command_id, attempt_no)` — natural idempotency |
| `state` | `PENDING`/`CLAIMED`/`SENT`/`ABANDONED` |
| `claimed_at_utc`, `sent_at_utc` | crash-window evidence |
| `failure_reason` | bounded code |

`SENT` means *handed to the transport*, nothing more. It is not ACK and not delivery.

### 4.3 `f03_operation_inbox` — idempotent ingest

| Column | Purpose |
|---|---|
| `receipt_id` | PK; the `ACKNOWLEDGEMENT_IDENTITY` or `RESULT_EVIDENCE_IDENTITY` |
| `kind` | `ack` / `result` |
| `command_id`, `command_sha256` | correlation + integrity |
| `payload_json`, `received_at_utc` | the evidence as received |
| `applied` | whether it advanced ledger state |

A redelivered receipt hits the PK and is discarded without re-applying. This is the QoS1
duplicate defence; it does not require the transport to be reliable, only to not reorder
*within* a command (D05).

### 4.4 `f03_dispatch_attempt` — history

Append-only, one row per dispatch decision including *refusals* (expired, superseded,
unknown resource state). A refusal that is not recorded looks, after the fact, exactly like
an attempt that was never made.

---

## 5. Explicitly not proposed

- **No production table.** All four are simulation-scoped, like the F02-C extension.
- **No migration of existing data.** The ledger starts empty; there is no back-fill of
  historical operations, because their authorization evidence no longer exists and
  synthesizing it would be fabrication.
- **No second state authority.** The domain services remain the state authority for
  operations; the ledger is the authority for *commands*. Where they meet, the domain wins.
- **No `GreenhouseStore` change**, no `services/*` change, no F01 contract change.
- **No new public route.** Command submission is `simulation-only` and trusted-caller-only
  (D06).
