# Simulation receiver increment — partial, gates remain closed

This increment adds an explicitly provisioned SQLite-backed simulation receiver and
`MainNodeSimulator.receive_pump_command` local seam. It is not subscribed to MQTT,
does not authenticate transport origin, does not operate hardware, and is not a
complete lifecycle or authorization fence. Existing host issue and transport stop
refusals are unchanged. No F01/F02, firmware, P4 or protocol changes are made.

The receiver validates actual F01 v3 downlink bytes, target node/boot/session/binding,
deployment, pump resource and absolute expiry. In one SQLite IMMEDIATE transaction it
checks an active exact operation identity and a newer stop version before changing the
synthetic pump state; records accepted command digests and correlated F01 ack/result
bytes atomically; refuses conflicting identities and stale command sequences; prevents
operation ID reuse; replays saved evidence without re-execution; and preserves state on
ordinary reopen. A missing store, schema or changed boot/session/binding fails closed;
replacement/recovery is not implemented. `create=True` is an external trusted initial
provisioning action, not an automatic restart fallback. Protection and clock high-water
are evaluated on receiver/snapshot/protective-fail calls: **no autonomous timer or
process-independent actuator deadline exists**, so this is not a qualified protective
timeout. Store deletion/rollback by an adversary and trusted time/source authentication
are outside this increment. Returned synthetic evidence is not measured flow or water.

Version correspondence was checked against the actual owner-admission fixture: the
original persisted F03 run is issued before owner acknowledge/start transitions; owner
transitions increment version, and the running owner stop version is greater than the
issued run version. The focused test receives the actual persisted F03 run wire and a
locally constructed F03-projected stop with that admitted version. It proves this
fixture's correspondence, not connected delivery, general lineage, or authorization at
send. Stop wire parameters remain `{}`. The device's greater-than predicate is not a
substitute for the owner's exact current-version check or authenticated publication.

## Evidence and limits

- `junit-device-receiver-final.xml`: 90 passed, 2 skipped; both skips require missing
  Mosquitto and explicitly do not count as connected tests. Includes 22 device tests,
  existing main-node, owner admission/lineage/binding and transport guard controls.
- `junit-device-mutation-active-target.xml`: removing active operation identity check
  causes the delayed stop A / active run B test to fail by stopping B.
- `junit-device-mutation-replay.xml`: disabling durable replay lookup causes the
  restart duplicate test to fail; the remaining sequence predicate refuses it, so this
  mutation demonstrates loss of replay behavior, not duplicate execution. An earlier
  digest mutation was also blocked by the independent stored-identity predicate; its
  failed control receipt was superseded rather than presented as a duplicate effect.
- `junit-device-fence-version.xml` preserves the initial version-fixture failure
  (incorrect test attribute); corrected in final. Other initial/control receipts preserve
  earlier runs. No tests or receipt are represented as broker delivery.

DEV-F01–F14 are **not qualified as a complete named matrix**. Protective timeout,
restart/session migration and authentication need further work. Full host fence,
R01–R08, OWNER-T01–T10, STOP-01–08, MQTT end-to-end, independent measurement and
exactly-one debit, OE03/OE10, compatibility and superseded lineage, SC01–SC05, A5/A6,
full historical regressions and final acceptance remain pending. P4 embedded delta:
future hardware must independently implement and qualify exact active-operation identity,
replay, expiry, authenticated session/binding and autonomous protection under the frozen
wire; this Python simulator does not establish embedded conformance. No P4 files changed.
