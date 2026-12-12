# P3-03AB-R1 — Adapter authorization truth table

**Recorded:** 2026-12-12

## Defect reproduced

The published getter was:

```js
if (!this.allowBackendAccess && !this.isolationVerified) return false;
```

A logical AND of negations lets either prerequisite alone enable the adapter.
The independent review reproduced `enabled === true` for permission-only and
isolation-only configurations.

## Correction

```js
get enabled() {
  if (!this.origin) return false;
  if (!this.allowBackendAccess) return false;   // explicit authorization
  if (!this.isolationVerified) return false;   // independent isolation proof
  try { validateOrigin(this.origin); return true; } catch { return false; }
}
```

`isolationVerified` is strict: `validateIsolationRecord()` requires an object
with `verified === true` and `isolatedStore === true`. Truthy strings, numbers,
partial records and arrays are rejected; `isolationProblem` explains why.

## Executed

```
$ node --test tests/readOnlyAdapter.test.mjs
# tests 17   # pass 17   # fail 0
```

Truth table asserted in `tests/readOnlyAdapter.test.mjs`:

| allowBackendAccess | isolation record | enabled |
|---|---|---|
| false | none | false |
| true | none | false |
| false | verified | false |
| true | verified | true |

## Limit

No real backend was enabled or contacted. The verified configuration is
exercised only with injected fake fetch; it is not evidence of canonical
backend isolation or of production connectivity.
