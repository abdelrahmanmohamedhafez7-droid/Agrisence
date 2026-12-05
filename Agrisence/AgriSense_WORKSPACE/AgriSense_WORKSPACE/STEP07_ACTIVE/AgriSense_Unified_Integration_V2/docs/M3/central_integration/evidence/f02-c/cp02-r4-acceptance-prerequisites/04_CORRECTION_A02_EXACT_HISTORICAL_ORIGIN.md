# A02 — exact historical origin

**Requirement:** `EXACT_HISTORICAL_ORIGIN`
**Status:** `PASS`
**Insertion point:** `iot/f02c_read.py::_historical_entitlement`
**Control file:** `tests/test_f02c_r4_acceptance.py` (4 tests, prefix `test_A02_`)
**Schema extension:** `f02c_channel_freshness.last_known_boot_id`, `.last_known_sequence`

## The defect

R3/A1 correctly recognised that the retained `last_known_*` value may originate in a
*different* observation than the current selection, and correctly resolved an originating
event to authorize against. But it resolved that origin by joining on a timestamp:

```sql
FROM f02c_channel_freshness f
JOIN iot_observation o ON o.mode=f.mode AND o.environment=f.environment
  AND o.node_id=f.node_id AND o.channel_id=f.channel_id
  AND o.observed_at_utc=f.last_known_observed_at_utc     -- <-- equality on an instant
JOIN iot_event e ON e.mode=o.mode AND ... AND e.sequence=o.sequence
WHERE f.mode=? AND ...
```

then took `fetchone()`.

`observed_at_utc` is not unique. The wire timestamp is whole-second or coarser, and two
accepted observations of one channel can legitimately share an instant — a device that
reports at 1 Hz will produce them routinely, and a replay or a re-boot inside the same
second produces them deterministically. When two observations match, `fetchone()` returns
whichever row the scan yields first. The function then performed its authority comparison
against **that** event's identity.

The result: an unrelated observation that is currently authorized could authorize the
retained value of a *different, invalidated* origin. The answer was well-formed, cited a
real event, and was wrong.

## The correction

Two changes, both minimum necessary.

### 1. The projection records which observation produced the retained value

`f02c_channel_freshness` gains `last_known_boot_id` and `last_known_sequence`, written by
the same worker cycle that writes `last_known_*`. The identity is taken directly from the
`MeasurementCandidate` that the selection already carries (`known.boot_id`,
`known.sequence`) — it is not reconstructed.

This mirrors the convention the accepted `f02c_device_claim` table already uses
(`source_boot_id`, `source_sequence`), so it is not a new idea introduced here.

### 2. The origin is resolved exactly, and ambiguity is refused

- **When the origin identity is recorded**, it identifies the observation by its real key.
  The stored value and unit are additionally compared with that observation; a
  disagreement means the origin is not established and nothing is disclosed.
- **When it is not recorded** (an older projection), the instant is used only to establish
  *uniqueness*. Exactly one match resolves; **two or more is `HISTORICAL_ORIGIN_AMBIGUOUS`
  and is refused**. A timestamp match is never used to *choose* an origin.

The originating event's own authority comparison is unchanged (session, boot, credential
version, binding revision against current authority), and the originating channel must
still hold the frozen-ingress telemetry authority, so a retired channel has no present read
entitlement however current its event's session happens to be.

The immutable `iot_observation` rows are never deleted by any refusal.

## Schema extension — scope

`SCHEMA_VERSION` 3 → 4 is shared with A04 (see
`06_CORRECTION_A04_DURABLE_POLICY_IDENTITY.md`). Both changes land in one version rather
than two, because `validate_extension` compares the stored DDL and the marker together:
an intermediate version would exist only to be immediately superseded.

The extension is created **only** by `ManagedSimulation.install_f02c_extension()`. No
production path calls it, no accepted table is altered, and the `iot_*` inventory is
untouched. This is a disposable-simulation-database change in the exact sense Central
authorized.

## Discriminating control

Both observations carry the **same** `observed_at_utc` and **different** values (21.5 and
31.5) and **different** originating event identities (`e-old`, `e-new`). This is the shape
the timestamp join cannot distinguish.

| Test | What it proves |
|---|---|
| `test_A02_equal_source_instants_resolve_the_exact_origin` | with equal instants the retained value names its own origin (`b1`/`1`, 31.5), not whichever row sorted first |
| `test_A02_ambiguous_origin_is_refused_not_guessed` | origin columns cleared → two matches → `HISTORICAL_ORIGIN_AMBIGUOUS`, no value |
| `test_A02_unrelated_authorized_observation_does_not_authorize_invalid_origin` | origin invalidated via the registry; an unrelated authorized observation sharing the instant must not authorize it; both observation rows survive |
| `test_A02_authorized_unambiguous_history_still_works` | positive control: unambiguous authorized history is still disclosed |

### Measured discrimination

```
corrected code          : 4 passed
pre-correction code     : 1 failed
                          test_A02_ambiguous_origin_is_refused_not_guessed
                          AssertionError: assert {'observed_at_utc': '2026-12-04T00:00:00+00:00',
                                                 'normalized_value': 31.5,
                                                 'normalized_unit': '°C'} is None
```

Against the original code the ambiguous case **disclosed `31.5`** — the retained value —
by picking one of two equally-matching origins. Against the corrected code it is refused.
That is the whole requirement: not "the answer is plausible" but "the answer names the
observation that produced it, or it is withheld".

## What this correction does not do

- It does not infer an origin from a value, a receipt instant or a sequence ordering.
- It does not delete or rewrite immutable history on a refusal.
- It does not grant historical access by a caller-held Boolean: `scope.historical` remains
  necessary but not sufficient.
