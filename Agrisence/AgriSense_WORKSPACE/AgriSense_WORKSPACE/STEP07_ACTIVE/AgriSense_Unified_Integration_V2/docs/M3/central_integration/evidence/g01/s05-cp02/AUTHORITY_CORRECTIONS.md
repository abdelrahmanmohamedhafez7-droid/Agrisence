# S05-CP02 — targeted identity and device-authority corrections

All reproduced defects are accepted. Each has a causal control plus a positive
control. The existing implementation was corrected in place; nothing was
replaced wholesale.

## I01 — cross-domain actor substitution

*Reproduced*: a real human actor copied with `domain="device"` passed
`require("identity:enroll")`.

*Correction*: `_authoritative_actor()` now rejects any actor whose domain is not
`human` **before** reconstructing anything. The domain is validated, never
normalized into a human grant. Enforced both in `require()` and inside
`protected_operation()`, so a refused operation leaves no mutation.

Controls: `test_i01_cross_domain_actor_is_refused` (positive control first, then
`device`, `system`, `internal`, `""`, `HUMAN`), `test_i01_cross_domain_actor_is_refused_inside_a_protected_operation`.

## I02 — fabricated actor could revoke a real session

*Reproduced*: a `VerifiedActor` with nonexistent identities and a claimed global
OWNER membership revoked a valid user's session.

*Correction*: `revoke_session()` now runs inside `_admitted_transaction()`, which
revalidates the actor authoritatively inside the same `BEGIN IMMEDIATE`
transaction as the mutation. Self-logout remains allowed without a farm scope;
revoking another principal requires the authoritative OWNER role. Audit
attribution uses the authoritative actor.

Controls: `test_i02_fabricated_actor_cannot_revoke_a_real_session`,
`test_i02_stale_actor_cannot_revoke`,
`test_i02_authorized_self_logout_and_owner_revocation_still_work`,
`test_i02_session_revocation_is_audited_with_the_authoritative_actor`.

## §3A — admission bound to the actual effect

`enroll_user()`, `register_device()` and `revoke_membership()` previously checked
permissions in one connection and mutated in another. All three now perform
admission and mutation in a single `protected_operation()` transaction, and
`revoke_session()` uses `_admitted_transaction()`. This is a real transactional
boundary, not a standalone ordering test: a refused operation commits nothing.

## §2 — sensor ingestion and buffer reset authority (demonstrated S04 gap)

*Demonstrated*: `POST /api/v1/readings`, `POST /api/v1/readings/batch` and
`DELETE /api/v1/readings` were classified `DEVICE_AUTHORITY` under the assumption
that the handler enforced a credential. It did not: `_ingest_reading()` and
`clear_readings()` mutated the scope buffer for any caller.

*Correction*: the three routes are reclassified `TRUSTED_INTERNAL_ENFORCED` and
the **middleware** now enforces the existing fail-closed internal-adapter
credential before the handler runs, so enforcement cannot be forgotten by a
handler. No new credential issuer was introduced. This is explicitly a trusted
*internal adapter* boundary, not a device principal: binding ingestion to the
F02/F04 device lifecycle is **not** done and is not claimed.

Controls: `test_sensor_ingestion_refuses_requests_without_internal_credentials`
(no header, human bearer token, wrong secret — all 403),
`test_refused_sensor_request_causes_no_buffer_mutation`,
`test_sensor_ingestion_is_closed_when_no_secret_is_configured`,
`test_sensor_ingestion_accepts_the_configured_internal_adapter` (positive).

## §3B — alternate device authority disabled

`register_device()` refused to be a second authority: the G01 device credential
table is **not** bound to the F02/F04 lifecycle, so the unqualified issuer is now
closed unless `AGRISENCE_G01_UNQUALIFIED_DEVICE_ISSUER=enabled` is set for host
qualification. `test_alternate_device_issuer_is_disabled_by_default` asserts no
device row can be created, and the human/device domain separation controls still
pass when the issuer is explicitly enabled for the mechanism test.

## §5 — test harness isolation

The S04 harness bootstrapped an Owner at import time and patched
`TestClient.__init__` globally, silently injecting an Owner session into every
client and using `setdefault` on the configured database path.

Replaced by `tests/g01_test_support.py`:

* private disposable allocation (`mkdtemp(0700)`), never the ambient or an
  owner-configured database;
* a **real login** against that allocation, exposed only through
  `authenticated_client()` / `anonymous_client()`, which bind the authority
  explicitly on every call so collection order cannot leak state;
* no global `TestClient` patch; `tests/conftest.py` carries no authentication
  setup;
* `restore_environment()` restores the ambient environment.

Affected suites changed (exact list, all authentication-setup only, no assertion
weakened): `tests/test_api_smoke.py`, `tests/test_api_persistence.py`,
`tests/test_api_controller_routing.py`, `tests/test_sensor_modularity.py`,
`tests/test_unified_dependency_guard.py`, `tests/test_unified_profile_gate_phase5.py`,
`tests/test_unified_api_phase2.py` (its CORS subprocess now authenticates
itself), and `tests/conftest.py` (removed the global patch). Additional permitted
path: `tests/g01_test_support.py` (new helper).

Both collection orders: identical results. Explicit anonymous, human-on-device,
wrong-secret, viewer, farm-scoped-operator and unclassified-route denials live in
`tests/g01/test_route_coverage.py`.
