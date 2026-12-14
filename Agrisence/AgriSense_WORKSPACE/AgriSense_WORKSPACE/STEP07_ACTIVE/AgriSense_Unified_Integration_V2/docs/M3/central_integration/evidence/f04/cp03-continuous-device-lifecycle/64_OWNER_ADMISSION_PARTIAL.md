# Transactional owner stop admission — partial, not dispatch authority

Entry 562eb6c4fd2b95cc6a979cf11e141cb934837e61. The allocation reset to shallow
base a3d19838 with the published files restored as worktree changes. All 4,825
tracked files were independently hash-compared with the fetched entry tree before
fast-forwarding the existing execution ref and rebuilding its index; only the two
untracked root recovery bundles remain. The earlier supplementary environment,
Mosquitto and plugin did not survive. A temporary Python 3.11 environment uses
pytest, paho-mqtt, rfc8785 and cryptography from PyPI; it is not canonical.

## Implemented bounded functional increment

PumpSimulation.authorize_stop and validate_stop_authorization resolve the F03 live
handle, original run link, issued wire, current issuance session/device/revision,
linked preparation and submission scope, and validate the exact target and expiry.
They re-read F03 under BEGIN IMMEDIATE on the pump-owner database, verify the
owner's persisted authorization, operation, creation event, resource, environment,
strict version and running state, and resolve replay or competing requests. They
persist authorization and an admission marker in the same owner transaction. No
network operation occurs under that transaction. Owner timeout and fail paths remain
usable and invalidate subsequent validation through the owner state/version check.
No cross-database atomicity is asserted. Neither this API nor its row permits MQTT
publication; both unconditional F04 stop refusals remain.

A separate owner-only additive `pump_stop_admissions` table binds the exact admitted
field digest to the authorization; its shape and FK are checked on store open. A lone
raw authorization row is not admission. This is not cryptographic resistance to a
party capable of coordinated manipulation of both trusted owner records and F03.
No event history, water formula or F03 schema was changed. Outstanding unresolved
rows are not automatically released on expiry.

## Controls and limitations

- `junit-owner-admission-focused.xml`: 112 passed, overlapping owner admission,
  storage, M3-D pump and vent migration controls.
- `junit-owner-admission-f03-focused.xml`: 31 passed, overlapping admission, prior
  owner race, submission and stop projection controls. Counts overlap and are not a
  final unique population.
- Actual two-thread independent PumpSimulation/GreenhouseStore owner transaction
  race admits exactly one competing request. F03's owned connection is thread-affine,
  so both real F03 lineage snapshots are checked on its owning thread before the
  SQLite race, and the race substitutes those snapshots at the F03 read seam. It is
  not a proof of simultaneous independent F03/owner transactions.
- Causal in-memory mutation removes owner conflict selection: one expected failure
  in `junit-owner-admission-conflict-mutation.xml` because both requests admitted.
- Setup-only `junit-owner-admission-fixture-failure.xml` records 11 errors (transport
  fixture lacked receive); `junit-owner-admission-preparation-failure.xml` records
  8 failures/3 passes from confusing domain environment with deployment environment.
  Both fixture/implementation issues were corrected; failures are retained.
- Controls cover replay/restart with a second store instance, stale/future and boolean
  versions, wrong target/run/event/device, missing linked preparation, expiry, direct
  row insertion without marker, conflicting request, changed session, safety fail,
  timeout and uncertainty retention. These are partial OWNER-T01–T06 evidence, not
  full acceptance or OWNER-T07–T10.

## Explicit integration blocker and remaining work

The focused fixture constructs a resolved F03 run link carrying the **creation**
event. The existing F04 coordinator normally records a distinct command correlation
(send) event in f03_domain_link; the present original-stop helper equates its event
to the requested target event. Thus the new owner check is intentionally not proven
usable with the normal F04 lifecycle. Reconcile these two durable identities without
relabeling an event, then prove normal issuance and recovery before enabling the gate.
Implement guarded command binding/state machine, owner/F03 revalidation at the actual
publication boundary, safety-preserving version fencing, uncertainty/recovery and
OWNER-T01–T10/STOP-01–08. Stop expiry must not release uncertain accounting.
Measurement lineage, OE03/OE10, connected MQTT lifecycle, exactly one debit,
A5 amendment and final SC/F03/F04/node/mutation regressions remain open. No canonical
runtime qualification, production deployment or physical actuation is claimed.
