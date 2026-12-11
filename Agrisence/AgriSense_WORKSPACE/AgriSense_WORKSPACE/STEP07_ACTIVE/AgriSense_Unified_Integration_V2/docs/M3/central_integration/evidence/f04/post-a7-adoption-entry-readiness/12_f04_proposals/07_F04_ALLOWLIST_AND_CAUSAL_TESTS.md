# 07 — F04 implementation allowlist (proposal), schema posture, and causal tests

`F04_IMPLEMENTATION_AUTHORIZED=false`. Nothing in this document is code, and nothing in the
repository was changed. This is the allowlist Central would authorize.

## 7.1 Schema posture — the candidate already implements the required posture

Required posture: **REFUSE_INCOMPATIBLE_SCHEMA_NO_AUTOMATIC_MIGRATION.**

The candidate source already behaves exactly that way, and it is not a new decision:

```
iot/f03_contracts.py:53     SCHEMA_VERSION = 9
iot/f03_schema.py:998       if self.schema_version != SCHEMA_VERSION:
iot/f03_schema.py:999-1001      raise ... 'assignment schema_version ... is not the current ...'
iot/f03_schema.py:1146      def open_existing(root, *, expected_schema_version=SCHEMA_VERSION, ...)
iot/f03_schema.py:1199          validate(conn, expected_schema_version=...)
```

There is **no migration routine anywhere in `iot/`** — a database at any other version is refused,
not upgraded. F04 inherits this and must not add one. Confirmed by search: no `ALTER TABLE`
migration framework, no version-negotiating opener.

F03 went 8 → 9 at the historical candidate closeout (documented: "SCHEMA 8→9"). F04 adding durable
objects (gateway session, transport audit) therefore requires a **schema version bump and a written
refusal test**, not a migration.

## 7.2 Implementation allowlist

### ALLOWED — new files (F04 surface, no protected path)

| File | Responsibility | Must not |
|---|---|---|
| `iot/f04_gateway.py` | authenticated gateway: accept a transport envelope, resolve the principal through `f02_ingest._load_authority`, hand an accepted publication to the F03 connected boundary | originate identity; parse the application payload before F01 validation; accept a caller authority |
| `iot/f04_transport.py` | transport adapter interface + Mosquitto candidate binding (TLS, password auth, finite ACL) | assume the principal is trustworthy merely because TLS succeeded; declare SUBACK as read authorization |
| `iot/f04_principal.py` | **reuse of the A7 mechanism (b)**: broker-derived principal extraction, envelope/property modes, raw-bytes preservation | read a principal from payload/topic/property/client-id; parse the payload |
| `iot/f04_stages.py` | the 17-stage rejection vocabulary from A7 `trusted_context` (re-implemented against F02 durable state, not the synthetic registry) | keep any synthetic-authority shortcut |
| `tests/test_f04_*.py` | the control population listed in 7.3 | touch, weaken or skip an existing control |
| `docs/M3/f04/*.md` | evidence documents | claim results not executed |

### REQUIRES REVIEW BEFORE ANY CHANGE — frozen or protected

| Path | Blob | Rule |
|---|---|---|
| `iot/f02_ingest.py` | `8d42790c` | protected B4 — read-only; `_load_authority` is the authority entry point |
| `iot/f02_b23_executor.py` | `0e5c803f` | protected B4 — read-only |
| `iot/f02_b23_validation.py` | `2b903ade` | protected B4 — read-only |
| `iot/f02c_read.py` | `bd49046c` (accepted R5 `fee52a1a`) | frozen; A06 re-asserts it every run |
| `iot/f01_contracts.py` | `33b3d633` / sha `2798037d…` | frozen F01 validator |
| `contracts/f01/**` | v3 schema `5d3e43e9…`, vectors `2574c4c2…` | frozen |
| `iot/f03_*.py` (12 modules) | as at `c3beeee0` | accepted bounded; any change re-opens F03 acceptance |
| `services/vent_controller.py`, `services/vent_simulation.py` | as at `c3beeee0` | F04 consumes; see the `load_json` cwd predicate in 7.4 |

### FORBIDDEN

* `git merge` / cherry-pick of any A7 lineage; importing `a7h.*`; copying A7 source.
* Any branch creation, any push of F04 work from this packet.
* Writing `f03_*` tables directly; bypassing `require_live_owned_handle`.
* Replacing `DisabledESP32Adapter` with a real transport (`iot/adapters.py` states this
  explicitly and the hardware inventory is `RECORDED_NOT_COMMISSIONED`).
* Any actuator command, any physical actuation, any firmware assumption.
* Any schema migration.
* Any change to `rules/common.py:load_json()` inside this packet (it is a production change and
  needs its own review — see 7.4).

## 7.3 Proposed causal tests (each must fail when its guard is removed)

Proposal only. Selector names are the intended identities; the point of each is the mutation that
must be killed.

| # | Test | Mutation that must kill it |
|---|---|---|
| G1 | `test_G1_principal_comes_from_broker_not_payload` | payload claims a different `device_id`; the gateway must resolve the broker principal and refuse the mismatch |
| G2 | `test_G2_unsigned_principal_is_refused` | remove the principal check → an anonymous/TLS-only connection must not authorize |
| G3 | `test_G3_stale_binding_revision_refused` | delete the revision comparison in the F02 join |
| G4 | `test_G4_inactive_credential_refused` | drop the `active` predicate on `iot_credential_ref` |
| G5 | `test_G5_tenant_scope_never_caller_supplied` | pass a caller authority dict and confirm the refusal |
| G6 | `test_G6_f01_validated_before_domain_effect` | remove the F01 validation call; a malformed payload must not reach F03 |
| G7 | `test_G7_ack_is_not_a_domain_result` | make the ACK path write a success result |
| G8 | `test_G8_domain_unknown_is_not_retried` | convert `DOMAIN_OUTCOME_UNKNOWN` into a retry |
| G9 | `test_G9_schema_version_bump_refuses_old_db` | open a v9 database with the F04 opener → must refuse, not migrate |
| G10 | `test_G10_disabled_adapter_still_refuses` | re-enable a hardware adapter; must still refuse without commissioned hardware |

Gate: **no F04 merge until G1–G10 exist and each has a killed mutant**, mirroring the 6/6 discipline
this packet re-verified.

## 7.4 The two entry predicates this session actually discovered

1. **`rules/common.py:load_json()` resolves relative to the process cwd.** Any F04 harness that
   imports the F02/F03/services stack from a directory other than the backend root gets a *silent*
   `blocked` verdict with `reason=["profile/assessment unavailable: Profile file not found"]`.
   For an F04 gateway this is dangerous: a transport-level control could "pass" because the domain
   layer refused for an unrelated reason. F04 must either (a) `chdir` to the backend root in its
   harness, or (b) fix `load_json` to resolve against the package root. (b) is a production change
   and is **not authorized here**.
2. **Frozen-instant vs wall-clock.** The F03 test fixtures mix `datetime.now()` with a frozen `NOW`.
   Any F04 test that persists a `last_transition_at` must use one clock. The repository already
   contains `tests/_deterministic_clock.py` (the single ADDED file from A5_R1_Q02) — F04 should use
   it rather than `datetime.now()`.

## 7.5 Assessment of whether F04 can start

The gateway can be implemented and *unit-tested* against F02/F03 today, because the F01/F02/F03
surfaces are frozen, pinned, and provably unchanged. What cannot be done is any control that
requires **broker-authenticated delivery end to end**, because that requires standing up a Mosquitto
instance with the principal-forwarding plugin, which is an A7-adopted mechanism and a new build
dependency. That belongs to implementation stage, not to entry.
