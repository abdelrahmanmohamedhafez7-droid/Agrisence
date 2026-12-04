# D02 — device liveness and channel freshness contract

## 1. The distinction this milestone exists to enforce

Two different questions, two different authorities, two different state communities:

| | Device **liveness** | Channel **freshness** |
|---|---|---|
| Question | Is this node's server-observed session currently producing accepted evidence? | Is this channel's latest eligible observation still within its approved window? |
| Authority | Server receipt evidence | Server receipt evidence, per channel |
| Scope | node | node + channel (+ tenant/farm/plot) |
| Evidence | accepted `iot_event` receipts for that node | accepted `iot_observation` receipts for that channel |
| Vocabulary | `ONLINE` `DEGRADED` `OFFLINE` `UNKNOWN` | `FRESH` `STALE` `UNAVAILABLE` `UNKNOWN` |

A node can be `ONLINE` with a `STALE` channel (it is reporting, but that channel's
sensor is silent or produces only unsupported values). A node can be `OFFLINE` with
channels whose last values are still within their freshness window — the last
observation does not become invalid because the device stopped reporting, but it
must not be presented as *current* either. Collapsing these two into one column is
the defect this design refuses to make.

## 2. Device-claimed state is never the projection

`iot_heartbeat.status` (`online/degraded/offline/unknown`, `iot/f02_schema.py:170`) and
`iot_observation.quality` (`ok/good/fault/stale/unknown`) are **device claims**
stored as immutable history. They are *evidence about what the device said*, not
evidence about server-observed liveness.

Rule: the projection MAY record the most recent claimed value as a separate,
clearly-named field for display (`last_claimed_status`), and MUST NOT use it to
compute liveness. A device that claims `offline` while still delivering accepted
telemetry is `ONLINE`; a device that claims `online` while silent is not.

## 3. `UNKNOWN` is a first-class state, not an error

`UNKNOWN` means: the server has never had eligible evidence for this subject, or the
applicable threshold policy is not approved. It is the **initial** state and must be
representable, persistable and readable. It is not the absence of a row.

`UNAVAILABLE` (channels only) means: evidence exists but the channel is structurally
incapable of a current eligible value — `normalization_status='unsupported'`, or the
channel is `raw_only` with no eligible normalized value. That is different from
`STALE` (a value existed and aged out) and from `UNKNOWN` (never had one).

## 4. Liveness evidence and transition rules

Definitions used below (thresholds are policy — see §8 and D08):

- `T_liveness_online` — maximum receipt age for `ONLINE`.
- `T_liveness_degraded` — maximum receipt age for `DEGRADED` (≥ `T_liveness_online`).
- `now()` — `WORKER_EVALUATION_TIMESTAMP`, from the trusted clock seam.

Evidence considered: accepted receipts only. `duplicate`, `conflict`,
`gap_quarantined`, `out_of_order` and `rejected` attempts are **not** liveness
evidence — they prove the node contacted the server, but the accepted-event rule is
stricter and already the accepted contract (B4).

### State transition table — liveness

| From | Condition (evaluated in order) | To | Reason code |
|---|---|---|---|
| any | no accepted receipt ever for this node | `UNKNOWN` | `NO_ACCEPTED_EVIDENCE` |
| any | threshold policy unapproved | `UNKNOWN` | `THRESHOLD_POLICY_UNAPPROVED` |
| any | node `lifecycle` ∉ `active` | `UNKNOWN` | `AUTHORITY_NOT_ACTIVE` |
| any | latest accepted receipt age ≤ `T_online` | `ONLINE` | `RECENT_ACCEPTED_EVIDENCE` |
| any | age ≤ `T_degraded` | `DEGRADED` | `EVIDENCE_AGING` |
| any | age > `T_degraded` | `OFFLINE` | `EVIDENCE_EXPIRED` |
| any | receipt `received_at_utc` > `now()` + grace | *(not OFFLINE)* | `CLOCK_INCONSISTENT` → `UNKNOWN` |

`DEGRADED` exists for exactly one purpose: to express "evidence is aging but not yet
expired" without asserting `OFFLINE`. If Central declines a degraded band
(`T_degraded == T_online`), the table remains valid with the band empty — the state is
retained in the vocabulary so it need not be added later.

### Terminality

No state is terminal. Every state is recomputed from durable evidence on each
evaluation cycle. There is no "transition" in the imperative sense; there is a
purely functional `project(evidence, now, policy) -> state`. This makes idempotency
and restart recovery fall out of the design rather than requiring defence.

## 5. Channel freshness

Per channel, evidence = accepted `iot_observation` rows for that
`(node, channel_id)`.

### State transition table — channel freshness

| From | Condition (in order) | To | Reason code |
|---|---|---|---|
| any | no accepted observation ever | `UNKNOWN` | `NO_ACCEPTED_EVIDENCE` |
| any | threshold policy unapproved | `UNKNOWN` | `THRESHOLD_POLICY_UNAPPROVED` |
| any | channel grant revoked or binding superseded | `UNAVAILABLE` | `AUTHORITY_NOT_ACTIVE` |
| any | `normalization_status='unsupported'` | `UNAVAILABLE` | `NORMALIZATION_UNSUPPORTED` |
| any | `normalization_status='raw_only'` | `UNAVAILABLE` | `NO_ELIGIBLE_VALUE` |
| any | latest eligible observation age ≤ `T_channel` | `FRESH` | `RECENT_ELIGIBLE_MEASUREMENT` |
| any | age > `T_channel` | `STALE` | `MEASUREMENT_EXPIRED` |

`T_channel` is **per measurement type**, not global; policy in D08.

### Which observation is "latest eligible"

The eligibility predicate is the accepted B4 contract, reused verbatim:
`normalization_status='supported'` AND `normalized_value IS NOT NULL` AND the row
passed current binding/grant resolution. Ordering is defined in D03 §3.

## 6. Explicit non-inferences

- `OFFLINE` means "the server has no sufficiently recent accepted evidence from this
  node". It does **not** mean the pump stopped, the window closed, the fan failed, or
  the equipment is physically idle.
- `STALE` means "the last eligible value is older than the approved window". It does
  not invalidate the historical value, which remains immutable and readable with its
  own timestamp.
- No state in this contract may be consumed by F03/F04 to justify a physical action.
  Those milestones own their own evidence requirements.

This is enforced structurally: the projection carries no physical/actuation fields,
and downstream cannot read a `pump_running` from it because no such field exists.

## 7. Reboot, session and binding effect

| Event | Source of truth | Effect on projection |
|---|---|---|
| New `boot_id` (`Sessions.start_boot`) | `iot_boot` one-active index | Prior boot's evidence still counts for liveness age; cursors reset. Projection recomputes; no special case needed. |
| Session `revoked` | `iot_session.state` | Node → `UNKNOWN` (`AUTHORITY_NOT_ACTIVE`) on next cycle |
| Binding superseded | `iot_binding_revision` + `iot_one_active_binding` | Channel → `UNAVAILABLE`; stale revisions are not eligible |
| Node `lifecycle` non-active | `iot_node.lifecycle` | Node → `UNKNOWN`; channels → `UNAVAILABLE` |
| Duplicate submission | `IngressOutcome.disposition='duplicate'` | **No refresh.** Duplicate writes no new event, so no new `received_at_utc` exists to refresh from. This is already structurally true in B4; F02-C inherits it rather than re-implementing it. |

## 8. Missing numerical policy (explicit)

No approved threshold exists anywhere in the repository. Verified:
`grep -rniE "offline_after|stale_after|freshness_seconds|OFFLINE_|STALE_"` over
non-test source returns only weather-provider constants, which are **outdoor weather
data staleness**, a different domain and not transferable.

D8 in the master plan keeps `TRUSTED_PRODUCTION_CRITERIA` empty
(`rules/nutrition_assessment.py:165`), i.e. scientific/operational thresholds are
unapproved by policy.

Therefore this document deliberately contains **no number**. Until Central approves
thresholds, every subject projects `UNKNOWN` with
`reason='THRESHOLD_POLICY_UNAPPROVED'`. That is the fail-closed behaviour and it is
not a placeholder: it is the correct answer to "is this device online?" when no
approved window defines "online".

Bounded alternatives with justification are in `07-CENTRAL-DECISION-TABLE.md` D2–D4.
