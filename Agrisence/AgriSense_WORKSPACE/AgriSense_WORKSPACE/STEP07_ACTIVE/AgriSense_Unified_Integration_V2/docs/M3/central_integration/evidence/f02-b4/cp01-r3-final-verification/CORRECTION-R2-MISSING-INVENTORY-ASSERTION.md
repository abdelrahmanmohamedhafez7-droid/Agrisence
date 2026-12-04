# CP01-R3 — correction of the erroneous R2 "missing inventory" assertion

**CHECKPOINT** `F02_B4_CP01_R3_FINAL_VERIFICATION`
Additive. The R2 record is preserved unchanged.

## 1. What R2 asserted

R2's packet and runtime qualification record stated that the canonical 123-entry
package inventory "is not preserved anywhere in this repository" and that only its
digest survived, so the freeze could not be reproduced.

## 2. That assertion was wrong

Central is correct. The inventory is present, in three byte-identical places:

| Source | Location | Blob | Entries | SHA-256 |
|---|---|---|---|---|
| A — Central candidate | `docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt` | `d3dcf43f…c7c15` | 123 | `75d305cf…3597` |
| B — A2 read-only | `docs/M3/parallel/A2/runtime-recovery/original/package-freeze.txt` @ `73075c29` | `d3dcf43f…c7c15` | 123 | `75d305cf…3597` |
| C — A3 read-only | `docs/M3/parallel/A3/evidence/cp01-p2/pip-freeze-after.txt` @ `2c3c4775` | `d3dcf43f…c7c15` | 123 | `75d305cf…3597` |

All three are **byte-identical**, verified with `cmp` and by recomputing SHA-256
from Git blobs rather than from a working tree. The A2 recovery record itself
states it is byte-identical to the canonical Central inventory.

## 3. The second, related R2 error

R2 also reported `BUILD_TOOLS_FREEZE_SHA256` as unreproducible. It is reproducible.
The preserved freeze
`docs/M3/central_integration/evidence/cp01-a/runtime/build-tools-freeze.txt` hashes
to `60a5bf7f…8dd2` exactly, and the preserved install procedure
`cp01-b/arena-fresh-continuation/execution/procedure/r2-install-build-tools.sh`
shows why R2 got a different number: the build tools are a **separate Python 3.11
tooling venv** (`meson`, `ninja`, `pkgconf`, `pkgconfig`, `pip`, `setuptools`), not
part of the 123-entry runtime freeze. R2 computed the hash over the runtime venv and
therefore could not match it.

## 4. Why R2 got it wrong

R2 searched for preserved freeze files but computed hashes against the venv it had
built, and read "the freeze list is not preserved" off a failed match rather than
searching the tree for the canonical path. That is a search failure presented as an
absence. It is recorded here as a procedural error, not a data loss.

## 5. What is now true

```text
CANONICAL_PACKAGE_FREEZE_LOCATED=TRUE
CANONICAL_PACKAGE_FREEZE_BLOB=d3dcf43ff386d929985b9c0587dd259bb67c7c15
CANONICAL_PACKAGE_FREEZE_ENTRIES=123
CANONICAL_PACKAGE_FREEZE_SHA256=75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
R2_MISSING_INVENTORY_ASSERTION=CORRECTED
```

The R2 files are **not edited**. This record supersedes the claim.

## 6. Consequence

The bounded recovery used the canonical materials rather than a guessed dependency
population, and the resulting runtime reproduces all three integrity hashes. The
premise of R2's "unreproducible" conclusion is gone, and with it the blocker R2
reported to Central.
