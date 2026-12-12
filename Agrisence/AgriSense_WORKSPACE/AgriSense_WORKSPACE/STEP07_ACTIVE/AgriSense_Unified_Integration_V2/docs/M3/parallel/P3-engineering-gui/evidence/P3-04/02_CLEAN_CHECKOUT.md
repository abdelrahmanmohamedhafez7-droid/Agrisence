# P3-04 — Clean-checkout verification

**Recorded:** 2026-12-12

## Method

The `engineering_gui/` tree was copied to a fresh temporary directory excluding
`node_modules/` and `playwright-report/`. The copy contains no Git metadata, no
dependency tree and no generated report. The dependency-free test suite was run
from that extraction, and the static server was started from it.

```bash
# extraction (equivalent rsync/tar copy)
rsync -a --exclude=node_modules --exclude=playwright-report \
  engineering_gui/ /tmp/agrisense-clean/

cd /tmp/agrisense-clean
node --test tests/*.mjs
PORT=8123 node serve.mjs
```

## Results

| Check | Result |
|---|---|
| Node test registration | 123 |
| Node tests passed | 120 |
| Node tests failed | 0 |
| Node tests skipped | 3 (jsdom-dependent; jsdom not installed) |
| `node --test` exit code | 0 |
| `GET /` | HTTP 200 |
| `GET /src/main.js` | HTTP 200 |
| `GET /missing.txt` | HTTP 404 |
| `GET /.git/config` | HTTP 404 |
| `GET /../package.json` | HTTP 404 |

The extraction therefore runs the documented test command and the documented
launch command without relying on the delivery-root documentation tree. The
bundled contract copies under `tests/contracts/` are what keep four
documentation-contract tests executable in this standalone layout.

## What this does not prove

A clean extraction proves portability of the source tree and reproducibility of
the dependency-free suite. It does not prove browser rendering, real-backend
compatibility, production readiness or scientific validity.
