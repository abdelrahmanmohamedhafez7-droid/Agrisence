# P3-04-R2-R1 — Test-node conservation

| Population | Registered | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: | ---: |
| Historical R1 population | 127 | 124 | 0 | 3 |
| R2 candidate (`tests/*.test.mjs`) | 143 | 139 | 0 | 4 |
| R2-R1 candidate, jsdom installed (`tests/*.test.mjs`) | 154 | 154 | 0 | 0 |
| R2-R1 candidate, dependency-free (`tests/*.mjs`) | 155 | 150 | 0 | 5 |

The R2-R1 change adds eleven test nodes and removes or weakens none:

- `tests/downloadRegression.test.mjs` (six nodes): the application-level DOM
  regression over captured Blob bytes, cleared-override projection,
  null/zero/false distinction, fifteen-channel scenario coverage, snapshot
  readings precedence, and the Download-handler wiring check.
- `tests/export.test.mjs` (four new nodes): ventilation A/B independence,
  camera stage identifiers and non-image buffers, full-versus-filtered alert
  bundle, and irrigation delivery/acknowledgement/stop correlation.
- `tests/canonicalContract.test.mjs` (one new node): provenance distinctions.

The five dependency-free skips are four jsdom-dependent interaction cases and
the canonical-contract render check. They are labelled skips, never passes.
