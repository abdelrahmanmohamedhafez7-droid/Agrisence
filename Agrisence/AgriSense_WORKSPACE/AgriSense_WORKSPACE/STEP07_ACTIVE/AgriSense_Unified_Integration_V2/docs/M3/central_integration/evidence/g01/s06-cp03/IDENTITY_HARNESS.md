# S06-CP03 — bounded login, atomic bootstrap, no alternate issuer, honest harness

## Login abuse protection (implemented, durable, atomic)

New durable table `g01_login_attempts` (schema `user_version` 4 → **5**, additive,
forward-only). `authenticate()`:

* counts failures and decides the session inside **one `BEGIN IMMEDIATE`**
  transaction, so concurrent attempts cannot slip past the limit;
* locks for `LOGIN_LOCK_SECONDS = 300` after `LOGIN_FAILURE_LIMIT = 5` failures in
  a `900 s` window;
* expires the restriction on its own and clears the counter on success;
* returns **one** message — `credentials do not verify` — for unknown user, wrong
  password and active restriction (no enumeration), while doing constant work;
* persists across restart (the counter is in the database, not memory);
* audits refusals without letting audit failure change the refusal.

Controls (all pass; no credential or token is asserted or printed): repeated
failures bounded and identical · correct password refused during restriction ·
unknown user indistinguishable · restriction expires and login recovers ·
restriction survives restart · success clears the counter · **concurrent attempts
cannot bypass** (11 threads → 0 allowed, counter at limit, lock set) ·
unconfigured authority never activates a principal.

## Durable atomic single-use bootstrap

`bootstrap_owner()` previously did `SELECT` then `INSERT` on a separate
connection. The single-use test now runs inside the same `BEGIN IMMEDIATE`
transaction as the inserts. Controls: single-use refusal; **4 concurrent
bootstraps produce exactly one owner**; wrong token refused; no token configured
refused with no membership created.

## Alternate device issuer removed from the application

`register_device()` now refuses unconditionally —
`G01_DEVICE_AUTHORITY_UNBOUND: no device credential may be issued here` — and the
API route surfaces it as `503`. The environment switch
`AGRISENCE_G01_UNQUALIFIED_DEVICE_ISSUER` is **gone**: no deployment configuration
can reopen the alternate issuer. The synthetic credential now exists only as
`issue_unqualified_device_for_qualification()` (documented TEST-ONLY, reachable
from no route), so negative controls can still prove such a credential is not
device authority.

`G01_DEVICE_AUTHORITY_BINDING` remains **NOT IMPLEMENTED**: the G01 device table
is still not bound to the F02/F04 lifecycle and no scoped device identity is
claimed for the shared-secret ingestion boundary.

## Harness: the defect Central reproduced is fixed

`_allocate()` restored `AGRISENCE_G01_DB` but not `AGRISENCE_G01_BOOTSTRAP_TOKEN`.
Both are restored through one `_restore_variable()` helper, also on failure, and
`restore_environment()` restores both. `bootstrap_token_restored()` exposes it:

```
test_harness_restores_every_variable_it_touches    PASS
test_harness_allocation_is_private_and_disposable  PASS
```

New `isolated_app_state()` gives resource suites a private disposable
**application** store (pump/vent/irrigation), so qualification data is never
written into a configured or owner-owned database; originals are restored on exit.
No global `TestClient` patch and no automatic Owner injection were reintroduced.

## Test authentication fan-out (mechanical, authorized)

57 historical modules constructed `TestClient` directly and therefore hit the
G01 middleware without a session. Their single import line now aliases the
explicit helper (`from tests.g01_test_support import authenticated_client as
TestClient`). No assertion was weakened and no global patch returned. Effect:
`tests/test_m3_d_pump_simulation.py` + `test_m3_e_vent_api_integration.py` +
`test_m3_d_api_integration.py` went from failing to **122 passed**.
