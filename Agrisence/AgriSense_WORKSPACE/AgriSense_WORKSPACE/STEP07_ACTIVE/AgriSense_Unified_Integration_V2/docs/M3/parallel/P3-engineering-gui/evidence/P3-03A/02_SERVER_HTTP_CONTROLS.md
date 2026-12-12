# P3-03A — Server HTTP positive and negative controls

**Recorded:** 2026-12-12
**Test file:** `engineering_gui/tests/httpServer.test.mjs`

## 1. Command and result

```
$ cd engineering_gui
$ node --test tests/httpServer.test.mjs
1..10
# tests 10
# pass 10
# fail 0
```

`npm test` runs the same file through the full suite (`node --test tests/*.mjs`).

## 2. Positive controls

| Request | Expected | Observed |
|---|---|---|
| `GET /` | 200 `text/html` | 200 |
| `GET /index.html` | 200 | 200 |
| `GET /src/main.js` | 200 `text/javascript` | 200 |
| `GET /assets/tokens.css` | 200 `text/css` | 200 |
| `GET /assets/layout.css` | 200 | 200 |
| `HEAD /` | 200 with `Content-Length` | 200 |

## 3. Negative controls (each exercised against the real handler)

| Probe | Purpose | Observed |
|---|---|---|
| `.p3-review-marker` created inside the served root, then `GET /.p3-review-marker` | prove an *existing* hidden file is refused, not merely a missing one | 404; marker body absent |
| `GET /.env`, `GET /.git/config` | hidden-file policy | 404 |
| `GET /../package.json` (raw `..`, `--path-as-is`) | raw traversal | 400 |
| `GET /src/../package.json` | traversal below root | 400 |
| `GET /%2e%2e/package.json` | encoded dot segments | 400 |
| `GET /src/%2e%2e/package.json` | encoded dot segments below root | 400 |
| `GET /%252e%252e/package.json` | double-encoded traversal | 400 |
| `GET /..%2f..%2fetc/passwd` | encoded separator | 400 |
| `GET /%2e%2e%5c%2e%2e%5cetc%5cpasswd` | encoded backslash | 400 |
| `GET /..%5c..%5cetc%5cpasswd` | encoded backslash variant | 400 |
| `GET /%zz` | malformed percent encoding | 400 (previously 500) |
| `GET /%` | truncated escape | 400 |
| `GET /%00` | null byte | 400 |
| `GET /%0d%0aSet-Cookie:x` | control characters after decoding | 400 |
| `GET /a\b` | raw backslash | 400 |
| symlink inside the root pointing at a file outside it | symlink escape | 403/404; outside content absent |
| `GET /package.json`, `/tests/domain.test.mjs`, `/README.md`, `/node_modules/x.js` | allowlist boundaries | 404 |
| `POST`, `PUT`, `DELETE`, `OPTIONS` | method policy | 405 with `Allow: GET, HEAD` |
| `GET /%zz` body | no filesystem disclosure | no path fragments |

## 4. Binding control

```
$ HOST=0.0.0.0 node serve.mjs
refusing to bind 0.0.0.0: this server defaults to 127.0.0.1 and exposes no public
listener without an explicit ALLOW_NON_LOOPBACK=1 authorization
exit=1
```

`HOST=127.0.0.1` (the default) starts normally. `ALLOW_NON_LOOPBACK=1` is the
separate opt-in; it is not set anywhere in this repository.

## 5. Implementation notes

- The raw request target is validated before any `URL` parsing, so encoded
  traversal is visible to the policy rather than silently collapsed.
- Each segment is decoded exactly once; a remaining `%25` sequence is rejected
  rather than decoded twice.
- The allowlist (`index.html`, `assets/`, `src/`) is applied to the normalised
  relative path before any filesystem access.
- `realpath` containment is retained for symlink protection.
- Unexpected exceptions map to `400 Bad Request`; the handler never returns a
  stack trace or a filesystem path.

## 6. What remains unverified

No test proves resistance to a hostile local user with write access to the
served directory; the dotfile and symlink controls are the applicable
defences. No browser was used to observe the server; these are HTTP-level
assertions.
