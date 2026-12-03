# F06 — connected host-only orchestration and exact blocker

`r1prep.orchestration.run_host_only()` is a connected fixed-stage chain, not a declared stage inventory. It first checks the trusted attempt contract, remeasures actual disposable files, independently rechecks the fixed candidate Git HEAD/tree and verifies a real test-evidence file hash. It then launches real isolated Python child processes (`-I`, no shell) for four ordered stages:

1. `candidate`: child runs fixed `git rev-parse HEAD` / `HEAD^{tree}` checks and echoes actual measured IDs;
2. `measurement`: child opens each resolved native fixture file, independently hashes its bytes and compares the full map against the parent's independently measured native identity;
3. `control`: child opens the actual host-control test log, measures its digest and compares it with the parent's measured digest;
4. `summary`: child validates prior stage order and PASS records and produces a digest of validated outputs.

The enclosing parent independently records each process argv, return code, stdout, stderr, wall duration and stdout digest. It parses and validates each output before proceeding; the summary child is not dispatched after any earlier stage failure. The API has no arbitrary argv, shell, app command, pytest, runtime build, or app-stage argument. A test confirms passing a `command` parameter is rejected. The authority API has `APPLICATION_DISPATCH_ENABLED=False`; a test verifies a supplied fake approval callback is not called. Future application/runtime modes remain disabled.

`execution/host-only-orchestration.json` records a successful four-child-stage execution with actual temporary disposable file bytes, the actual repository HEAD/tree, and the hash of the actual 13-test host-only log. It also records seven deterministic real subprocess/observation failure injections (`candidate`, `measurement`, `control`, `summary`, malformed output, timeout, and missing parent observation); all failed closed. These synthetic file bytes do not qualify a native runtime, and their hashes are not candidate runtime pins.

`execution/host-controls-unittest.txt`: **13 passed / 0 failed**, including native measuring/consumer checks, wrong-root and changed-marker checks, symlink escape/loop/unapproved target rejection, approved SONAME link measurement, empty trusted-timezone refusal, real subprocess controls, fake-approval non-dispatch, and a subprocess that imports only host `database_isolation.py` and checks an assigned SQLite file plus blocked external SQLite path. All work is standard-library host control; no application module import, pytest/app test, app probe, application database, build, or authority issuance occurred.

## Exact completion blocker

Host-only substitute execution and causal fail-closed behavior are now exercised, but this is **not full CP01-B executable integration readiness**. The new R1 code is confined to the authorized evidence subtree and is not adopted by the actual A3 launcher/assignment/post-state process. Frozen A3 files remain unchanged under the proposal-only rule. There is no trusted Central signature/approval object, no exact source-adoption approval, and no application authority. The authoritative farm configuration is empty, preventing F04's requested trusted-timezone cases. No built native runtime was available or reconstructed, and live-loader qualification is unmeasured. Therefore no connected actual A3→SQLite plugin→application stage has been exercised, nor can the future app-capable path be certified by these substitute children.

Result: `BLOCKED_WITH_EXACT_IMPLEMENTATION_LIMITATIONS`.
