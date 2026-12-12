# P3-02 — Toolchain and browser availability

**Recorded:** 2026-12-12

## 1. Host

| Item | Value |
|---|---|
| OS | Linux |
| Kernel | `6.1.158+ #1 SMP PREEMPT_DYNAMIC Mon May 11 18:48:24 UTC 2026` |
| Architecture | `x86_64` |
| Workspace | `/home/user/Agrisence` (Git checkout of `abdelrahmanmohamedhafez7-droid/Agrisence`) |

## 2. Language runtimes

| Tool | Version |
|---|---|
| Node.js | `v22.22.3` |
| npm | `10.9.8` |
| Python | `3.11.2` |

The shell requires Node 20 or newer (declared in `package.json` `engines`).
Python is not required by the shell; it is used only by the document validators.

## 3. Browser and automation

No browser binary was present:

```
$ for b in chromium chromium-browser google-chrome google-chrome-stable firefox; do command -v $b; done
(no output)
```

A bounded, version-pinned recovery attempt was made:

```
$ npm install --no-audit --no-fund playwright@1.49.1
added 213 packages
$ npx playwright install chromium
Failed to install browsers
Error: Failed to download Chromium 131.0.6778.33 (playwright build v1148),
caused by Error: Download failure, code=1
```

The browser download host is outside the environment's allowed network
allowlist (which covers `github.com`, `codeload.github.com`, `api.github.com`,
`registry.npmjs.org`, `pypi.org` and `files.pythonhosted.org`). No browser
binary, browser version or automation session was obtained, and none is claimed.

## 4. DOM harness (not a browser)

A jsdom 24.1.3 harness was installed in a scratch directory outside the
repository (`/tmp/bt`) solely to execute the nine page renderers against a DOM
and confirm that none throws. It is **not** part of the package, is not a browser,
and its output is not browser evidence. The package's own tests use Node's
built-in test runner and need no DOM library.

## 5. Canonical environment

The canonical A3 backend environment was not modified. `fastapi`, `pydantic`,
`uvicorn`, `httpx` and `pytest` remain absent; no backend import was attempted.
Installing a browser or a backend stack into the canonical environment was
explicitly avoided.

## 6. Installation restrictions observed

* npm registry access works (`registry.npmjs.org` returned HTTP 200).
* Browser binaries cannot be downloaded.
* No PowerShell, no Google Drive dependency and no reliance on another Arena
  allocation was used.
