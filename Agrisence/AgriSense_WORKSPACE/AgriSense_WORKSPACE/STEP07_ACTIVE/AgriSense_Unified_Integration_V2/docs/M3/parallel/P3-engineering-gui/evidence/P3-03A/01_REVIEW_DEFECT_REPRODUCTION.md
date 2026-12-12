# P3-03A — Independent review defect reproduction

**Recorded:** 2026-12-12
**Baseline:** published P3-02 tip `7d871104d97bc323d36d803498a32866133dc6b0`
**Corrected implementation:** the P3-03A commit (see `06_SCOPE_AND_PUBLICATION.md`)

The published `serve.mjs` was extracted from the P3-02 commit into a private
scratch directory (`/tmp/oldsrv`) and executed unchanged on port 8124 with a
harmless marker file `.p3-review-marker` placed inside that scratch root. This
reproduces the independent review's observations against the actual published
bytes rather than a paraphrase.

## 1. Server probe against the published P3-02 server

| Request | Published P3-02 result | Independent review report |
|---|---|---|
| `GET /` | 200 (when an `index.html` exists in the root) | 200 |
| `GET /.p3-review-marker` | **200, marker body returned** | 200 |
| `GET /../.p3-review-marker` | **200, marker body returned** | 200 |
| `GET /%2e%2e/.p3-review-marker` | **200, marker body returned** | 200 |
| `GET /%zz` | **500 Internal Server Error** | 500 |
| Startup banner | `listening on http://0.0.0.0:8124` | — |

The reproduced results match the review exactly. The previous implementation
therefore did not establish the dotfile and traversal policy it documented: a
404 for a *nonexistent* `/.git/config` proved nothing, and an existing hidden
file was in fact served. The 500 for `/%zz` came from `decodeURIComponent`
throwing inside the request handler rather than from a controlled rejection.

## 2. Corrected probe against the P3-03A server

Same marker file, same request set, new server:

| Request | P3-03A result |
|---|---|
| `GET /` | 200 |
| `GET /src/main.js` | 200 |
| `GET /.p3-review-marker` | **404** (marker exists; refused by policy) |
| `GET /.git/config` | 404 |
| `GET /../package.json` (raw traversal, `--path-as-is`) | **400** |
| `GET /src/../package.json` | **400** |
| `GET /%2e%2e/package.json` | **400** |
| `GET /src/%2e%2e/package.json` | **400** |
| `GET /%252e%252e/package.json` (double-encoded) | **400** |
| `GET /..%2f..%2fetc/passwd` | **400** |
| `GET /%2e%2e%5c%2e%2e%5cetc%5cpasswd` | **400** |
| `GET /%zz` | **400** |
| `GET /%00` | **400** |
| `GET /%0d%0aSet-Cookie:x` | **400** |
| `GET /package.json` (outside allowlist) | 404 |
| `POST /` | 405 (`Allow: GET, HEAD`) |
| `HEAD /` | 200 |

The startup banner now reports `listening on http://127.0.0.1:8123`.

## 3. Root causes

1. **Dotfiles.** The old resolver only compared `realpath` results against
   `ROOT + path.sep`; a hidden file inside the root satisfied that test.
2. **Encoded traversal.** `new URL(req.url, …)` normalised `%2e%2e` before the
   handler ever inspected it, so the traversal check saw a path that had
   already been collapsed.
3. **Malformed percent encoding.** `decodeURIComponent` threw outside the
   handler's `resolveSafe` try/catch, producing a 500.
4. **Binding.** `HOST` defaulted to `0.0.0.0`, which exposed the listener to
   any reachable interface.

## 5. What this reproduction does not claim

The probe used scratch copies and private marker files. No file outside the
repository was modified, and no production endpoint was contacted. The
`404` for `/.git/config` in both versions is a denial of a nonexistent file;
it is not, in either version, evidence that hidden files are refused.
