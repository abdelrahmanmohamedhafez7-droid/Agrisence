# A3 — Shared Change Requests

Status: **NONE RAISED.**

A3 completed all in-scope work without modifying any shared runtime script,
application module, existing test, dependency declaration, recorded freeze, registry,
scientific artifact, V3/V4 plan or historical evidence. Nothing in this lane requires a
shared correction to proceed.

Two behaviours were *encountered* that a future integrated change might legitimately
want to address. Neither blocked A3, both were handled inside the A3 ownership scope,
and **neither is a request** — they are recorded so central engineering can decide
whether they are worth a separate authorized change.

---

## Observation 1 — `agrisense/rule5_guidance.py` is not importable standalone

* **File / symbol:** `agrisense/rule5_guidance.py`, module-level `from common import *`
* **Expected behaviour (if it were a standalone module):** importable on its own, or an
  explicit error naming the missing vendored `common` module.
* **Actual behaviour:** `ModuleNotFoundError: No module named 'common'` unless
  `agrisense.rules_bridge` has already inserted `vendor/rules` into `sys.path`.
* **Affected callers:** `agrisense/rules_bridge.py` (which does the insertion, so the
  supported path works), `agrisense/component_lifecycle.py` (imports it lazily through
  the bridge). The application's own `/api/v1/rules/5/evaluate` route works correctly.
* **A3 disposition:** no change. The driver uses the application's supported entry point
  `agrisense.rules_bridge.evaluate_rule(5, payload)` — identical to what
  `api/app.py::evaluate_disease_rule_only` does. Full regression passes.
* **Compatibility implication of any future fix:** none expected, but the vendored
  import convention must be preserved.

## Observation 2 — baseline `/tmp` requirement in the F02 database preflight

* **File / symbol:** `iot/f02_b1_preflight.py::_private_sandbox`
* **Expected behaviour:** accept any private, owned, non-symlinked sandbox directory.
* **Actual behaviour:** requires the sandbox to be *below `/tmp`*; a `TMPDIR` elsewhere
  makes 328 tests fail closed with `SnapshotRejected`.
* **Affected callers:** the F02 database/migration/accounting suites and anything using
  `sandbox()`/`create_new()`.
* **A3 disposition:** no change to shared code. The lane configures
  `TMPDIR=/tmp/a3-tmp` (0700, owned, disjoint from every historical `/tmp/agrisence-*`
  destination), which satisfies the baseline precondition. Full regression passes.
* **Compatibility implication of any future fix:** relaxing the rule would need a
  replacement containment property (ownership + no-symlink + private mode + canonical
  path); it must not become "any directory is fine".

---

## Ownership compliance statement

Every A3 commit touched only:

```
docs/M3/parallel/A3/**
scripts/f02_b3_2_runtime/parallel_a3/**
```

Deny-by-default checks were run on every commit (`git diff --cached --name-only`
filtered against the two allowed prefixes, both sides of any rename, modes and symlinks
inspected) and after every commit the four shared runtime script blob identities and the
four protected document digests were re-verified as unchanged.
