# P3-01 Scope Verification

## 1. Exclusive delivery root

All P3-01 artefacts are written under:

```
Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P3-engineering-gui/
```

That path is relative to `ACTIVE_BACKEND_ROOT` as specified in the assignment.
No file was created under `engineering_gui/` (the future GUI implementation
root) in this checkpoint.

## 2. `engineering_gui/` at the pinned base

`git ls-tree -r --name-only HEAD -- <backend_root>/engineering_gui` → **0 entries**.
A repository-wide search (`git ls-tree -r --name-only HEAD | grep -c 'engineering_gui/'`)
→ **0**. The future GUI implementation root therefore does not exist at the
pinned base; there is no pre-existing ownership question to resolve and no
reuse to negotiate. It is recorded as a **new** future root.

## 3. `docs/M3/parallel/A4/` at the pinned base

`git ls-tree -r --name-only HEAD -- <backend_root>/docs/M3/parallel/A4` → **0 entries**.
A4 exists only at immutable commit `40ed0c3f…` and was read from there. Nothing
was merged or cherry-picked; no A4 path exists in the P3 publication.

## 4. Paths explicitly not touched

The following were verified untouched by diffing `HEAD` against the base commit
for every path outside the P3 delivery root:

* Shared backend API (`api/`), database/storage (`services/persistence.py`,
  `services/pump_simulation.py`, `services/vent_simulation.py`,
  `services/rule4_simulation.py`).
* Rules and scientific models (`rules/`, `models/`, `agrisense/`).
* IoT transport and device implementations (`iot/`).
* Shared configuration (`config/*.json` other than none modified).
* Existing A4 source (absent from base; not imported).
* A1–A7 and F01–F05 evidence and implementations.
* F04/F05 implementation.
* Other Wave 1 lanes (`parallel/*`, `arena/m3-*`, `arena/*` branches).
* Flutter and firmware sources (none present).

## 5. No new backend surface

No route, schema, migration, registry entry, or configuration key was added.
`READ_ONLY_ADAPTER_ALLOWLIST.json` is a **proposal** describing an allowlist for
a future adapter; it introduces no endpoint and changes no guard.

## 6. Local-only execution

The only execution performed against pre-existing code was:

* read-only Git object inspection;
* the shipped A4 conformance checker and its self-test (against a scratch
  extraction);
* the shipped A4 Node DOM-stub smoke test;
* SHA-256 recomputation.

No server was started, no database was written, no broker was launched, and no
device was addressed.
