# A04 — durable effective policy identity

**Requirement:** `DURABLE_POLICY_IDENTITY`
**Status:** `PASS`
**Insertion point:** `iot/f02c_contracts.py` + `f02c_policy_registry` (new table)
**Control file:** `tests/test_f02c_r4_acceptance.py` (3 tests, prefix `test_A04_`)
**Option chosen:** **(1) reviewed immutable durable id/version → configuration mapping**

## The defect

R3/D bound each `(policy_id, version)` to one effective-configuration digest in order to
stop two threshold sets from being attributed to one identity. The binding was:

```python
_REGISTERED_POLICY_DIGESTS = {
    (SYNTHETIC_POLICY_ID, 1): '25ed7cc43fe5633f9761626136abe924ca7b7b5a6b6935bf62b6c76862c1842d',
}
REGISTERED_POLICY_DIGESTS = MappingProxyType(_REGISTERED_POLICY_DIGESTS)
```

`MappingProxyType` makes the view read-only to callers, which is why it reads like a
registry. It is not one. It is a **mutable module-level dict**, and the guarantee it
provides is process-local:

- `register_policy_identity()` mutates `_REGISTERED_POLICY_DIGESTS` in the running
  interpreter. Nothing durable records the adoption. A second process — or the same
  process restarted — starts with only whatever that build's source file pins.
- Nothing in the database disagrees with a drift, because the database was never told what
  the identity meant. The worker wrote `policy_id` and `policy_version` into
  `f02c_node_liveness`, so a drifted projection carried a *correct-looking* identity.
- An identity created at run time on one host simply does not exist on another. Two hosts
  could enforce different thresholds under one identity and both be internally consistent.

This was measured, not argued — see "Measured discrimination" below.

## The correction

The binding is now durable, in a table that is part of the F02-C extension:

```sql
CREATE TABLE f02c_policy_registry (
  policy_id TEXT NOT NULL CHECK(...),
  version INTEGER NOT NULL CHECK(...),
  configuration_digest TEXT NOT NULL CHECK(length(configuration_digest)=64 AND ... NOT GLOB '*[^0-9a-f]*'),
  qualification TEXT NOT NULL CHECK(qualification IN ('synthetic_simulation')),
  approved INTEGER NOT NULL CHECK(approved IN (0,1)),
  registered_at_utc TEXT NOT NULL,
  PRIMARY KEY (policy_id, version)          -- one identity, one configuration
)
```

`PRIMARY KEY (policy_id, version)` is the mechanism: a second registration for an existing
identity is refused by the database, not by convention.

Three pieces connect it:

1. **Seeded atomically at install.** `install_extension` inserts the reviewed synthetic
   identity in the *same transaction* as the DDL and the version marker. A database either
   has the extension with its identities adopted, or has none of it.
2. **`register_policy_identity_durable(conn, policy, registered_at_utc)`** adopts a new
   identity with a plain `INSERT`; conflicting configurations are refused here and by the
   primary key.
3. **`verify_policy_identity_durable(conn, policy)`** re-reads the durable digest and
   compares it with the configuration about to be enforced, including qualification and
   approval. The worker calls it **on every cycle, before the cycle's transaction opens**.

### Why the check runs on its own lease

The first implementation placed the verification inside the cycle's `BEGIN IMMEDIATE`.
That is wrong in a way worth recording: raising there is caught by the cycle's
`except BaseException`, which rolls back — but the outer handler *returns the summary*
while still inside the `with ManagedSimulation(...)` block, so the lease's `__exit__` sees
an exception active and marks runtime ownership uncertain. The next lease on that
directory then fails with `ProvisioningError: runtime ownership interrupted or malformed`.

Reporting "wrong thresholds" must not corrupt the database's ownership state. The check
therefore runs on its own short-lived lease before the cycle begins, and a refusal debits
nothing.

### Pin versus authority

`_REGISTERED_POLICY_DIGESTS` remains as the **reviewable seed**: the only place a
synthetic identity's effective configuration is stated in source. It is now a *pin*, not
the authority.

- If this build pins an identity, a configuration disagreeing with the pin is refused, so
  the pinned identity can never drift from what the code says.
- If this build does not pin an identity, **the durable row decides** — which is what makes
  identities created at run time registrable without editing source.

This distinction is load-bearing for the control below, and it is the honest description:
a source-level constant pins one build; only durable state constrains *two*.

## The required distinct-process control

`test_A04_distinct_process_cannot_acquire_conflicting_thresholds`:

1. This process adopts `f02c-r4-site-calibrated/1` **durably**, with `channel_seconds={'*': 300}`.
   The identity is deliberately **absent from the in-code seed**, so no source-level pin
   can be the reason for any outcome.
2. A genuinely separate `sys.executable` interpreter — started after the first has exited,
   sharing no memory — presents the *same* identity with `{'*': 999}`.
3. It must print `REFUSED`, from the durable row alone.
4. The same separate interpreter presenting `{'*': 300}` must print `ACCEPTED`, proving the
   control refuses the *conflict* and not the identity.

### Measured discrimination

```
corrected code                       : REFUSED / ACCEPTED   (test passes)
verification reduced to a no-op      : ACCEPTED  for the conflicting case
                                       → test_A04_distinct_process_cannot_acquire_conflicting_thresholds FAILED
```

That is the exact failure Central asked to be excluded: **a second process acquired
conflicting thresholds under one durable identity**. With the durable check it cannot.

Additional controls:

| Test | What it proves |
|---|---|
| `test_A04_registration_is_durable_not_process_local` | the identity→digest binding is a database row |
| `test_A04_conflicting_configuration_under_one_identity_is_refused` | an impostor cannot overwrite an adopted identity; the stored digest is unchanged afterwards |

## Fixture changes forced by the correction

Three retained fixtures had to change because the correction deliberately changes what is
authoritative. None weakens an assertion; each is recorded here in full.

| File | Change | Why |
|---|---|---|
| `test_f02c_projection.py::test_extension_is_five_objects_in_its_own_namespace` | expects six tables, and additionally asserts the seeded registry row | the extension genuinely has a sixth table now; the test's *purpose* (a disjoint, additive `f02c_*` namespace with an exact inventory) is preserved and strengthened |
| `test_f02c_projection.py::test_policy_change_permits_transition_on_unchanged_evidence` | registers v2 durably instead of in-process | an in-process registration is exactly what A04 stops being sufficient; the test's purpose (changed thresholds need a new identity) is unchanged |
| `test_f02c_closeout.py::test_R04_older_projection_does_not_survive_a_policy_change` | same, for its `f02c-synthetic-tighter/1` | same reason |
| `test_f02c_r3_boundary.py::test_D1_unregistered_identity_is_refused` | now asserts refusal by `verify_policy_identity_durable` | the refusal moved from a process-local dict to the durable registry, which is the stronger place for it |

`test_D1_registry_is_read_only_to_callers` was left untouched and still passes: the
`MappingProxyType` view is genuinely immutable, which is why it was mistaken for a registry
in the first place.

## What this correction does not do

- It introduces no production thresholds. The only registered identity is
  `f02c-synthetic-simulation/1`, explicitly `qualification='synthetic_simulation'`; any
  other identity in these tests is a disposable test fixture, not authority.
- It does not make the registry an approval workflow. `approved` and `qualification` are
  recorded so a durable row cannot silently change character; who may register an identity
  is a G01 concern.
- It does not claim the policy is correct — only that its identity cannot acquire a second
  meaning.
