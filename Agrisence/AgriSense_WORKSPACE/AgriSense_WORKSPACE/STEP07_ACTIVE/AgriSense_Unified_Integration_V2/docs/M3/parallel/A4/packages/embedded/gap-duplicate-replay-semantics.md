# Gap / Duplicate / Replay Semantics — Embedded Consumer Rules (A4-03)

Status: REFERENCE_OFFLINE_ONLY. Source-honest note first: at the frozen R12
baseline there is NO dedicated F01 gap-detection module. The accepted
structural authority for ordering fields is `iot/f01_contracts.py` (sequence
integer domain, direction/stream/kind binding, no negotiation). The
repository's gap/duplicate/disposition vocabulary is defined in the F02
schema projection `iot/f02_schema.py` (table `iot_sequence_gap`, ingestion
dispositions `accepted|duplicate|conflict|gap_quarantined|out_of_order|
rejected`). This file defines only A4-side consumer rules that reuse those
authorities read-only; it invents no second detector and no new vocabulary.

## 1. Authorities (read-only reuse)

| Authority | Path (frozen baseline `d57dfd05…`) | Role |
|---|---|---|
| F01 structural validator | `iot/f01_contracts.py` | `sequence`/`binding_revision` integer domain (0 ≤ n ≤ 2⁵³−1), direction/stream/kind binding, explicit version selection, deployment identity |
| F02 schema projection | `iot/f02_schema.py` | `iot_sequence_gap` table (stream ∈ telemetry/heartbeat, first_missing/last_missing), ingestion disposition enum |
| F01 vector suites | `contracts/f01/vectors/v1/vectors.json`, `.../v2/vectors.json` | Accepted accept/reject expectations incl. malformed/unsafe integer and version cases |
| REST freshness precedent | `api/unified_workflow.py` (cycle buffer <6 / age >600 s ⇒ 409; stale weather never screened as current) | Consumer-side freshness discipline precedent |

## 2. Duplicate semantics (`event_id`)

- `event_id` is the contract-level idempotency key. A message whose
  `event_id` was already processed for the same (`node_id`, `boot_id`,
  `stream`) is a duplicate: acknowledge at contract level, do NOT re-apply
  side effects (no double irrigation, no double vent move, no double
  accounting entry). Disposition vocabulary: `duplicate` (F02 projection).
- Duplicates are expected under at-least-once retry; they are not errors.
  Display policy: mark "duplicate suppressed"; the first occurrence stays
  authoritative.
- Cross-boot reuse of an `event_id` is NOT a duplicate: `boot_id` partitions
  the idempotency scope.

## 3. Replay semantics (`sequence` + `boot_id` + `binding_revision`)

- Within one (`node_id`, `boot_id`, `stream`), `sequence` is expected to
  increase. A `sequence` ≤ the last accepted for that scope is a replay or
  late duplicate: do not re-apply; do not lower the high-water mark.
  Disposition vocabulary: `out_of_order` / `duplicate` (F02 projection).
- A new `boot_id` resets the sequence domain. Consumers must scope sequence
  state by `boot_id`, never globally by node.
- `binding_revision` changes re-bind the logical resource (e.g., an A/B
  pump/vent swap). A command issued under revision N must not be satisfied by
  a result under revision N−1 after rebind; conflicting evidence is
  disposition `conflict` (F02 projection).
- Replaying a command outside its freshness window is security-relevant. The
  R12 precedent is the trusted-adapter/REST discipline (cycle buffer <6 or
  age >600 s ⇒ 409; client claims never stand in for freshness evidence).
  The embedded consumer must not extend windows on its own.

## 4. Gap semantics

- A jump from `sequence_last_accepted + 1 … sequence_observed` with
  `sequence_observed > sequence_last_accepted + 1` is a gap. The repository
  models this as `iot_sequence_gap` (stream, first_missing, last_missing) with
  disposition `gap_quarantined` (F02 projection). The consumer MUST surface
  the gap as `degraded` data quality for the affected stream and MUST NOT
  interpolate missing readings into telemetry displays or water accounting.
- Gaps in the `command` stream are operationally serious: an unacknowledged
  command range means the consumer cannot claim any physical effect for the
  missing commands — and at R12 there is no physical effect at all
  (`physical_pump_command:false`, `actuation_enabled:false`).
- Gap detection is per stream kind: telemetry gaps do not taint heartbeat
  liveness, and heartbeat gaps do not taint telemetry ordering.

## 5. Stale vs unknown vs failed (consumer state vocabulary)

| Condition | Consumer state | Rationale |
|---|---|---|
| Last reading older than the fixed-hardware cadence, no gap | `stale` | Cadence breach without loss |
| Gap detected in stream | `degraded` + gap marker (`gap_quarantined`) | Known missing range |
| No heartbeat for the node within the liveness window | `unknown` | Liveness lost; do not show a last value as current |
| `quality=failed` on a reading or `result` failure status | `failed` | Explicit failure signal from the contract |

These map onto the A4-02 Flutter state vocabulary (`unknown`, `failed`,
`degraded`, …) so the embedded and app lanes disagree nowhere.

## 6. A4-added probes (synthetic, evidence-logged)

`conformance/tools/run_f01_reference_checks.py` part 3 adds clearly-labeled
synthetic probes (duplicate JSON keys, unsafe integer 2⁵³+1, NaN, naive
timestamp, cross-version selection, deployment mismatch, oversized document,
invalid UTF-8). They exercise parser boundaries around the same rules above;
results are recorded in `evidence/a4-03/f01-reference-check-results.json` and
are NOT repository vectors.

## 7. Known limitation (recorded, not hidden)

F01 at R12 validates structure only; ordering enforcement across messages is
NOT implemented inside `f01_contracts.py` (no high-water-mark state). The
consumer-side rules in sections 2–4 are the A4 integration discipline layered
on top, and any backend-side ordering enforcement would be a future change
request (currently NONE filed — A4 does not require it for preparation).
