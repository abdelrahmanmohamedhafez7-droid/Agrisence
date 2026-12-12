# P3-03AB-R1 — Static server containment

**Recorded:** 2026-12-12

## Public-bind escape removed

`ALLOW_NON_LOOPBACK=1` previously turned a non-loopback `HOST` into an
accepted binding. The assignment is explicit that an environment variable is
not separate General Central or owner authorization, so the escape was deleted
rather than re-gated:

```js
function resolveHost() {
  const requested = process.env.HOST ?? DEFAULT_HOST;
  if (LOOPBACK_HOSTS.has(requested)) return requested;
  throw new Error(`refusing to bind ${requested}: this server is loopback-only and exposes no public listener`);
}
```

Both `HOST=0.0.0.0` and `HOST=0.0.0.0` with `ALLOW_NON_LOOPBACK=1` now exit 1
with `refusing to bind`.

## Symlink admission

`resolveServable()` resolves the real path and then re-applies the admission
rules to the **resolved** path, not to the alias:

- any hidden segment (`.p3-hidden-marker`, `.env`, …) is refused;
- `config`, `node_modules`, `.git`, `.hg`, `.svn`, `.cache`, `.arena` are
  refused;
- private names (`.env*`, `.npmrc`, `.netrc`, `credentials.json`,
  `secrets.json`, `private.key`, `id_rsa`, `id_ed25519`) and key-like
  extensions are refused;
- the resolved path must still satisfy `isServable()`, so a symlink named
  `link.js` pointing at `package.json` is refused even though the alias looks
  servable.

The symlink negatives use non-hidden alias names (`p3-link-outside.js`,
`p3-link-hidden.js`, `p3-link-private.js`, `p3-link-nonservable.js`) so each
request reaches the containment logic rather than being rejected earlier by a
dotfile rule.

## Executed

```
$ node --test tests/httpServer.test.mjs
# tests 10   # pass 10   # fail 0
```

Positive controls (`/`, `/index.html`, `/src/main.js`, `/assets/tokens.css`,
`/assets/layout.css`) still return 200 with `text/javascript` and `nosniff`;
GET/HEAD-only, traversal, encoding, allowlist and path-leakage checks are
unchanged from P3-03A.

## Limit

The symlink tests create harmless marker files in the workspace and remove them
afterwards; no private or owner file is touched. A platform without symlink
support would skip the negative control rather than claim it.
