# CP05 — concurrency, in-flight selection, authorization, A6 census (MOD-09, MOD-10, MOD-11)

`services/g05/concurrency.py::run_cp05()` · 7 controls · 0 failed. Real threads against the shipped
registries; no lock or test-only serialisation was added by G05.

## Concurrent activation (MOD-09)

Two threads activate two distinct registered candidates behind a barrier. Observed: both calls
returned (`active_after` `g05-cand-a` then `g05-cand-b`), the registry is still parsable, **both**
candidates remain registered, and the release history contains two activation records. The registry
shows last-writer-wins rather than a single serialised winner — recorded as the shipped behaviour
(`byte_identical_outcome: false`), with the final active version always one of the candidates.

## In-flight immutable selection (MOD-10)

A consumer resolves `(cucumber, g05-cand-inflight, weights_sha256)` and builds its adapter; a
competing version is activated and then the original version is re-activated (rollback). The in-flight
prediction still reports `model_version: g05-cand-inflight` with the pinned confidence, and the
registered entry is byte-stable (`entry_immutable_after_rollback: true`). Version selection is per
operation, never re-read per call.

Rollback + restart: `activate` → `forward` → rollback leaves `active_after_restart: g05-cand-restart`
after `adapters.get_adapter.cache_clear()` (process restart), both versions still registered, history
preserved.

## Authorization (MOD-11)

The shipped HTTP boundary is enforced (401/403/422 evidence reused from CP04). A **finding** is
returned to Central, not patched:

```
in_process_mutations_without_permission_argument:
  model_lifecycle.register, model_lifecycle.activate,
  core_component_registry.register, core_component_registry.activate
finding: the accepted registries expose unauthenticated in-process mutators, so
         authorization rests entirely on the HTTP boundary
proposed_delta: accept an optional keyword-only ``actor`` on those four functions and require
                ``assets:write`` from the accepted G01 authority when supplied; callers without
                an actor keep today's behaviour until Central decides. NOT applied.
consumer_impact: no signature break (keyword-only default); in-process callers keep working.
```

## Dependency isolation (MOD-10)

Dependent consumer (`Tair` absent) is explicitly `unavailable` **while** the unrelated workflow graph
still validates (`valid: true`) and an uninstalled G03 store reports `installed: false` instead of
being read as empty data. `isolation_holds: true`.

## A6 census (`services/g05/a6.py`)

G05 owns no database, so a zero-operation census would be vacuous. The campaign declares the four
operations it actually causes on accepted producers' stores — under their owners' identifiers — and
reconciles them with the accepted opener:

```
campaign: g05-cp05-a6
declared/observed: g03-state-write, g03-state-read, g04-state-write, g04-state-read
observations: 4   attestations: 4   failures: 0   roots: 4
verdict_ok: true   population_matches_declaration: true
```

F02 sensor-store opens are **not** re-declared here: they are governed by the accepted B1/B3
reconciliation exercised in CP03, and counting them twice would double-count one physical open.

## Simulation vs physical

`PHYSICAL_ENABLEMENT: false`, disabled transport refuses ingest and actuation, no adapter exposes
actuation. Nothing in this campaign opened a physical boundary.
