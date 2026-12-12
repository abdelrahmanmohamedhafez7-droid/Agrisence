# P3-03A — Read-only adapter safety boundary

**Recorded:** 2026-12-12

## 1. Findings corrected

| Finding | Correction |
|---|---|
| Symbolic lookup used ordinary property access, so inherited names could resolve | `hasEndpoint()` uses `Object.prototype.hasOwnProperty.call`; `resolveEndpoint()` refuses inherited keys |
| A loopback origin alone enabled backend access | `enabled` now also requires an explicit `allowBackendAccess: true` or an isolation record with `verified === true` and `isolatedStore === true` |
| Generic sensitive-key filtering was presented as a guarantee | Per-endpoint `PROJECTIONS` keep named fields; generic filtering remains only as a documented fallback and is reported as `sanitized` rather than `projected` |
| Unknown parameters were silently ignored | `buildRequestUrl()` refuses parameters outside the endpoint's declared parameter and query allowlist |

## 2. Executed demonstration

```
$ node -e 'import("./src/api/readOnlyAdapter.js").then(...)'
constructor -> UNKNOWN_ENDPOINT
toString    -> UNKNOWN_ENDPOINT
__proto__   -> UNKNOWN_ENDPOINT
loopback-only enabled: false
isolation-verified enabled: true
projection: {"status":"ok"}
```

## 3. Test coverage

`tests/readOnlyAdapter.test.mjs` (13 tests, 0 failures) now covers:

- eighteen symbolic templates and prototype-inherited key refusal;
- identifier encoding and refusal of traversal, URL syntax and encoded
  separators;
- loopback-only origins without credentials;
- parameter allowlisting (unknown parameters rejected, not ignored);
- explicit projection versus fallback sanitisation;
- inertness without an origin, and inertness with a loopback origin but no
  isolation authorization;
- GET-only requests with `redirect: "error"` and `credentials: "omit"`;
- typed HTTP, network and abort failures;
- invalid JSON rejection.

## 4. What is not claimed

A fake `fetch` implementation proves request construction and failure handling.
It does not prove integration with the canonical backend, and no request was
sent to any backend during this checkpoint. The eighteen templates remain
proposed endpoint descriptions; the nineteen eligible feature records in the
P3-01 matrix refer to a smaller set of distinct templates and are not changed
here.

`READ_ONLY_BACKEND` remains disabled in the ordinary application. Enabling it
still requires a private isolated test backend, a loopback origin and an
isolation proof; none exists in this workspace.
