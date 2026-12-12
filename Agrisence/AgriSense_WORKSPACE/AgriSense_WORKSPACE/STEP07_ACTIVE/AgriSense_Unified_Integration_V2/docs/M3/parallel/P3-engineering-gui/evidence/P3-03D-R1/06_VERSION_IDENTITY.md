# P3-03D-R1 — Version identity

`engineering_gui/package.json` and `SHELL_VERSION` in `src/main.js` both read
`0.1.0`. The literal remains in `main.js` so the browser bundle stays
dependency-free; `tests/version.test.mjs` reads both files and fails if they
diverge, and asserts that the version does not claim production readiness or a
released backend (`private: true`, zero runtime dependencies). Diagnostics,
settings provenance and the export generator identity all report the same
value. `0.1.0` is a shell version, not a production-readiness or backend-
compatibility claim.
