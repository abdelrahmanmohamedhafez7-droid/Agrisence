# §16 Closure Packet — F02-C CP02-R1 Finite Closeout

Central accepted bounded CP02 progress and withheld F02-C final acceptance. This
packet answers the six numbered correction items in order and states, per item, what
was actually executed rather than what was intended.

Entry identity: `52c6f818260f8d87f91ed4045b1cee478a1947d0` (tree `9feae64d`).

## Scope discipline

No design was restarted, no F02-C module was replaced, no F03 work was begun. The
five `iot/f02c_*.py` modules and the `f02_managed_database.py` admission gate were
corrected in place. The accepted B4 ingress/executor, `api/app.py`, the production
threshold surface, F01, and the calibration path were not modified — see
§Changed-path inventory.

## C01 — evidence eligibility is per current chain

**Contract.** Evidence is eligible only under the *current* deployment, tenant, node,
credential version, session, boot, binding revision and message kind. A superseded
session's fresh receipt can never make a new session `ONLINE`. Old evidence stays
immutable history. Enrolled-with-no-active-session is distinguished from
active-eligible, and absence of a session is never permissive. The channel predicate
covers plot, grant, and disabled/removed/revoked/superseded withdrawal, and never
treats a previous projection row as proof of present eligibility.

**Implementation.** `NodeAuthority.eligible_for_evidence` is the conjunction
`deployment ∧ tenant ∧ enrolled ∧ session ∧ boot ∧ credential ∧ binding`; heartbeat
evidence additionally requires an active `iot_node_grant` of kind `heartbeat_node`.
`eligible_node_liveness_evidence` matches `iot_event` on the current `session_id`,
`boot_id`, `credential_version` and `binding_revision`. `ChannelSubject.eligible` is
`enabled revision ∧ active grant ∧ active plot`, and `withdraw_absent_subjects` marks
any subject that has left the inventory `UNAVAILABLE/SUBJECT_NO_LONGER_CURRENT`
in place, preserving the row.

**Controls (10, driven through the real registry/session API and frozen B4 ingress,
not hand-fabricated rows).** Includes superseded-session evidence cannot revive a
node; enrolled-without-session is not eligible; heartbeat without a node grant is not
eligible; revoked grant, disabled revision and removed channel are each refused; a
channel that leaves the subject inventory is withdrawn in place rather than left
current; historical rows survive withdrawal. Control `test_C01_removed_channel...`
deliberately uses a *binding re-activation that drops the channel*, because merely
revoking a grant leaves the channel present-but-ineligible and therefore does not
exercise the withdrawal path at all.

## C02 — internal read revalidates within one snapshot

**Contract.** The read revalidates current authority inside one consistent snapshot:
explicit trusted scope, exact mode and environment, tenant visibility, resource
scope, and session/binding/credential/grant. Refusal does not disclose. Historical
and currently-usable values are distinguished. A multi-plot node does not invent a
plot, and a plot-restricted caller is never broadened.

**Implementation.** `f02c_read.py` re-derives `node_authority` and
`_authority_disposition` on the reading connection rather than trusting the stored
projection row. A stale projection is labelled `STALE_PROJECTION` with the value
withheld. `physical_state` is always `NOT_DETERMINED`; the HTTP contract remains
`DEFERRED_TO_G01`.

**Decisive control.** Build the projection, revoke authority, then read **before**
the next worker cycle: the stored row is now wrong, so a read that trusted it would
return a value. It returns no value and labels the projection stale
(`test_C02_revocation_before_next_cycle`).

## C03 — clock regression yields zero grace

**Contract.** A backward clock produces exactly zero grace, an explicit `UNKNOWN`
with an anomaly, a preserved durable high-water mark and the actual measured instant,
no improvement or refresh from the regressed clock, no clamping to a boundary,
legitimate recovery when the clock returns, and a restart that keeps the high-water.

**Implementation.** The cycle detects `now < clock_high_water`, writes
`UNKNOWN/CLOCK_REGRESSION`, and *does not* advance the high-water. The policy object
is validated and then frozen (`MappingProxyType` on `channel_seconds`, so the mapping
cannot be mutated in place), identity is bound to the effective configuration via
`configuration_digest`, and the schedule is validated (`0.05 ≤ interval ≤ 86400` s,
`1 ≤ max_cycles ≤ 1_000_000`). Policy selection is explicit: without
`--synthetic-policy` the projection reports `THRESHOLD_POLICY_UNAPPROVED` rather than
silently adopting a default.

**Controls.** Backward clock *combined with newly accepted evidence* (the hard case,
because fresh evidence would otherwise justify a refresh) stays `UNKNOWN`; the
anomaly is visible to readers; the high-water survives a process restart; recovery
restores normal evaluation.

## C04 — four separate quantities, and no chronology from device strings

**Contract.** `LATEST_APPLICABLE_MEASUREMENT_ATTEMPT`,
`LATEST_ELIGIBLE_USABLE_MEASUREMENT`, `HISTORICAL_LAST_KNOWN_VALUE` and
`CURRENT_VALUE_AVAILABILITY` are separate. A newer unusable attempt must not leave an
older value presented as current. Device quality may withhold but never grant
usability. A delayed historical sample must not overwrite a newer eligible one, and
an old ineligible sample must not destroy a newer valid one. Source-time-at-receipt,
source-age-at-evaluation and receipt-age-at-evaluation are distinguished. Only parsed
UTC is used; ambiguity is refused rather than guessed; no cross-boot chronology is
inferred from sequence or boot strings. The real originating `event_id`, the
observation id and the profile identity/version are retained, and `boot_id:sequence`
is never presented as an `event_id`.

**Implementation.** `derive_freshness` orders by parsed source instants with a stable
tiebreak, returns `selected=None` when the newest attempt is unusable, and emits
`AMBIGUOUS_MEASUREMENT_ORDER` rather than resolving ambiguity. Device claims carry
`session_id` and `credential_version` and are invalidated with the session; the
nullable-key uniqueness defect was fixed in schema v2.

**Controls.** Newer-unusable-attempt, device-quality-withholds-only, delayed
historical, old-ineligible-preserves-newer, ambiguity refusal, provenance retention.

## C05 — extension admission before any workload mutation

**Contract.** F02-C evaluation requires existing managed ownership, a runtime
profile, and B2.3 history validation; the F02-C extension must be admitted exactly
when present or required; legitimately-never-installed stays compatible; a database
that vanished at a required boundary is *not* "never installed"; there is no wildcard
exemption; and validation happens **before** workload mutation.

**Implementation.** `ManagedSimulation.extension_connection(*, require_extension=True)`
is the single gate: it takes the owned connection first (profile, thread, process and
uncertain-commit checks) and only then calls `extension_present()` and
`validate_extension(required=True)`. The installer uses `require_extension=False`;
the worker uses `require_b23=True`. Both the install path and the workload path
therefore share one admission point.

**Controls.** Additive install and repeat; legacy schema unaffected; malformed and
partial extension refused; required-absence refused; no predictable-refusal wedge; a
mid-transaction failure rolls back fully; a genuine SQLite COMMIT refusal is
distinguished from a clean-close validation failure; uncertain commit/ownership;
clean-close reopen; nonempty distinct-process restart; competing refusal followed by
a later clean acquisition.

## C06 — attributable execution of the final candidate

**Processes versus attempts.** CP02's phrasing conflated two quantities. They are
different and are reported separately here.

The autonomy probe launched **9 processes** and observed **12 cycle attempts**:

| Phase | Processes | Attempts | Result |
|---|---|---|---|
| A. one process, three unattended cycles | 1 | 3 | 3 completed |
| B. two independent one-shot processes | 2 | 2 | 2 completed |
| C. six concurrent processes racing one lease | 6 | 7 | 2 completed, 5 refused |
| **Total** | **9** | **12** | 7 durable cycles |

Seven durable cycles from nine processes and twelve attempts. The earlier statement
"seven processes" was wrong in both directions and is retracted. There is no claim
that seven independent processes were launched.

**B4 reconciliation.** CP02 reported `98` and described it as B4. It was a mixed
managed-database-plus-B4 aggregate, not the accepted B4 suite. The accepted B4
population is **110 nodes** (`cp01-r6-file-continuity-final-gate`). This closeout ran
the exact eight-module B4 population: **110 passed**, and the executed node-id set is
**identical** to the accepted set (0 missing, 0 extra). Raw pytest summary lines are
not treated as certification anywhere in this packet; `executions/nodes.json` records
the actual node ids.

**G02 logging obligation.** A database-unavailable failure must be reported on stdout
as a machine-readable record and must exit nonzero, and must never create a second
database. This was a real defect, not a documentation gap: the worker previously
raised an uncaught `sqlite3.OperationalError` (exit 1, traceback on stderr, empty
stdout). The precondition now converts it to a reported refusal:
`{"F02C_CYCLE": {..., "outcome": "refused", "reason": "DATABASE_UNAVAILABLE: ..."}}`
with exit 3, empty stderr, and no database created. Locked by
`test_C06_unavailable_database_is_reported_not_crashed`.

## Executed populations

| Population | Nodes | Result | Artifact |
|---|---|---|---|
| F02-C (`projection` 49 preserved + `closeout` 55 new) | 104 | passed | `executions/f02c.junit.xml` |
| Accepted B4, exact population | 110 | passed, node-identical | `executions/b4-exact.junit.xml` |
| Affected-surface regression (B1/B2/B3-1/B4/F02-C) | 933 | passed | `executions/regression.log` |
| Mutation battery | 23 mutants | 23 caught, 23 applied | `executions/mutation-battery.log` |


### Controls per item (measured, not estimated)

| Item | Functions | Executed nodes |
|---|---|---|
| C01 | 10 | 10 |
| C02 | 6 | 6 |
| C03 | 9 | 16 |
| C04 | 9 | 9 |
| C05 | 9 | 9 |
| C06 | 5 | 5 |
| **Total** | **48** | **55** |

Functions and executed nodes differ where a function is parametrised; the node count is what the JUnit records and is therefore the number that counts as executed.

## Mutation battery honesty

Each mutant must *apply* before its result means anything, so the battery asserts
that the target text is present and reports `SKIP` otherwise. Two defects were found
this way rather than being papered over:

- `M11` initially skipped because the target text did not match the source escaping.
  The entry was rebuilt from the source itself.
- `M14` initially **survived**, which exposed a real gap: the "removed channel" test
  revoked a grant, which the eligibility branch already handles, so the withdrawal
  path was never exercised. The control was rewritten to remove the channel from the
  subject inventory; `M14` is now caught.

A mutant is only counted as caught on an *assertion* failure in a named test; import
or collection errors are classified `BROKEN` and never accepted as proof.

## Changed-path inventory

Authorized, complete, versus entry `52c6f818`:

```
iot/f02_managed_database.py     +23   -1    admission gate
iot/f02c_contracts.py          +196  -42    policy, provenance, freshness
iot/f02c_read.py               +136  -33    revalidating internal read
iot/f02c_repository.py         +383 -168    authority, evidence, withdrawal
iot/f02c_schema.py              +12   -4    schema v2
iot/f02c_worker.py             +216 -156    cycles, clock, schedule, G02
tests/test_f02c_projection.py   +25  -11    aligned to v2 semantics
tests/test_f02c_closeout.py     new, 788 lines   C01–C06 controls
docs/.../cp02-r1-finite-closeout/  new    this packet and its artifacts
```

No frozen B4 file, no `api/app.py`, no F01 or calibration file.

## Retained qualifications

- No live server was executed; `PUBLIC_HTTP_ROUTE` stays `DEFERRED_TO_G01`.
- Synthetic fixtures are labelled synthetic and are not measured observations.
- The retained-descriptor refusal does not generalise beyond the case exercised.
- No physical operation, deployment, MQTT, command ledger or second writer database.
