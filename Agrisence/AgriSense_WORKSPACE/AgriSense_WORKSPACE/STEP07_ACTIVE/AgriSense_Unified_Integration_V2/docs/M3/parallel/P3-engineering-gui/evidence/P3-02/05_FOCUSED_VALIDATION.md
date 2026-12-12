# P3-02 — Focused validation record

**Recorded:** 2026-12-12

Every command below was executed in the workspace. Exit codes are reported as
observed. Nothing here is a browser test.

## 1. Package test suite

```
$ cd engineering_gui
$ npm test
# tests 55
# pass 55
# fail 0
```

`package.json` declares `"test": "node --test tests/*.mjs"`. The suite uses only
Node's built-in test runner; no test dependency is installed.

Per-file distribution:

| File | Tests |
|---|---|
| `tests/contracts.test.mjs` | 5 |
| `tests/domain.test.mjs` | 10 |
| `tests/fixtures.test.mjs` | 13 |
| `tests/profile.test.mjs` | 8 |
| `tests/readOnlyAdapter.test.mjs` | 10 |
| `tests/staticStructure.test.mjs` | 9 |

## 2. DOM render smoke test (not a browser)

A scratch harness in `/tmp/bt` (jsdom 24.1.3, installed outside the repository)
loaded `index.html` and each of the nine page modules in turn:

```
$ node /tmp/smoke.mjs
pages rendered: 9
FAILURES: 0
```

This is a DOM-level execution check. It proves the renderers do not throw and
produce an element tree; it proves nothing about layout, paint, hit targets,
focus order, screen-reader output or responsive behaviour.

## 3. Boot sequence

A second scratch harness verified the default boot state:

* default page `#/overview` is visible;
* the source indicator reads `MOCK · synthetic fixtures`;
* zero `fetch` calls occur;
* switching locale to `ar` sets `document.documentElement.lang === "ar"` and
  `dir === "rtl"`;
* the theme toggle changes the active theme;
* navigation to `#/camera` renders the Camera page.

## 4. Disabled profile behaviour

```
$ node /tmp/boot2.mjs
fetch calls: 0
READ_ONLY_BACKEND option disabled: true
forced selection -> active profile: MOCK
source state: unavailable
disabled reason displayed: yes
```

The harness forced the disabled option through the same handler a user would
trigger. The profile controller rejected the selection, the shell reset the
selector to `MOCK`, and no request was made.

## 5. Static server

```
$ node serve.mjs 8123
serving /path/to/engineering_gui on http://0.0.0.0:8123
```

| Request | Status |
|---|---|
| `/` | 200 |
| `/src/main.js` | 200 |
| `/nope.html` | 404 |
| `/../etc/passwd` | 404 |
| `/.git/config` | 404 |
| `/%2e%2e/%2e%2e/etc/passwd` | 404 |
| `/%2e%2e%2f%2e%2e%2fetc/passwd` | 404 |
| `/..%2f..%2fetc/passwd` | 404 |

The server binds `0.0.0.0`, sets `X-Content-Type-Options: nosniff`, and resolves
each request through `realpath` before serving. A path that resolves outside
the served root is refused; a path that does not exist is a 404 rather than a
containment error.

## 6. Read-only adapter refusal behaviour

`tests/readOnlyAdapter.test.mjs` exercises, without a network:

* identifier validation accepts `[A-Za-z0-9._-]{1,64}` and refuses traversal
  segments, absolute paths, query strings, fragments and percent-encoded
  separators;
* origin validation accepts loopback literals only (`127.0.0.1`, `[::1]`,
  `localhost`) and refuses remote hosts, credentials in the URL and
  non-HTTP schemes;
* the default request options include `redirect: "error"`,
  `credentials: "omit"`, an abort timeout and a `GET` method;
* response sanitisation drops unapproved fields and truncates over-long values;
* HTTP, network and abort failures surface as typed errors, never as empty
  data.

No request was issued during this checkpoint.

## 7. P3-01-R1 validator

```
$ python3 docs/M3/parallel/P3-engineering-gui/evidence/P3-01-R1/validate_p3_01_r1.py
41/41 checks passed
exit=0
```

The check log is `evidence/P3-01-R1/VALIDATION_RESULTS.json`. The validator
extends the earlier 31-check revision with committed-delta scope against the
immutable base and against the entry commit, staged-delta scope, manifest
completeness across both owned roots, and five negative controls that execute
against temporary copies.
