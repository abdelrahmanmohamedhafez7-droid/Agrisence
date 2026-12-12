# Test identity conservation

## Node/DOM

The historical Node/DOM population remains intact. The R2-R2 change adds one focused router test file with three controls; it does not remove, rename or weaken existing nodes.

| Population | Registered | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: | ---: |
| Owner-side entry candidate (`33bc78c8`) | 155 | 155 | 0 | 0 |
| Local R2-R2 candidate, jsdom installed (`tests/*.mjs`) | 159 | 159 | 0 | 0 |
| Local R2-R2 candidate, dependency-free (`tests/*.mjs`) | 159 | 154 | 0 | 5 |

The five dependency-free skips are four jsdom-dependent interaction cases and the canonical-contract render check. They remain labelled skips, never passes.

## Browser

The browser population remains 56 cases: 28 desktop and 28 mobile. The four failure groups were corrected in place; no case was deleted, renamed or weakened. The corrected cases retain their original behavior assertions and add precise scoping or assertions where needed.

The owner-side baseline was 48 passed / 8 failed. The local Arena environment could not execute Chromium; local discovery remains 56 registered and 0 executed. A discovery count is not a passing browser result.
