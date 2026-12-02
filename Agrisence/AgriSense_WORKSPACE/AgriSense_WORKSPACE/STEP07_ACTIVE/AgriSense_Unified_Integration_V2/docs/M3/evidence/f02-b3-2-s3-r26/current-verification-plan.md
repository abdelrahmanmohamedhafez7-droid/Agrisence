# Prepared evidence-only verification — DO NOT RUN BEFORE CENTRAL RUNTIME APPROVAL

`current-verification-node-list.txt` is the ordered deduplicated union of the existing strict audit `G01_PROOF_GROUPS` and `G02_PROOF_GROUPS`, plus the new shared-profile test, three S1 greenhouse tests, the existing database-isolation suite, and the specifically reconciled lifecycle/metadata tests. It contains 135 selectors. The canonical generator `--check` is a separate command below; G02-11 includes the existing audit negative controls. This selection is not the final strict audit or comprehensive regression and cannot authorize closure. The current incomplete gate/source bindings can cause real failures; do not suppress or reinterpret them.

After central approval, run the following from the backend root. `APPROVED_CANDIDATE` and `APPROVED_RUNTIME_SHA256` must be the exact centrally approved values, not values guessed by the runner. Use a fresh evidence directory and private temp/cache roots. The existing `isolated_pytest.py` runs the existing `pytest_db_isolation` plugin and validates the actual child app/store/SQLite identity before reporting its attestation in the captured output. Save JUnit and the unmodified complete console output; the `ISOLATION_CHILD_REPORT` line is the retained child attestation. Record any failure/skip, process exit and generator exit. Do not alter the audit pin.

```bash
set -uo pipefail
: "${APPROVED_CANDIDATE:?central candidate identity required}"
: "${APPROVED_RUNTIME_SHA256:?central runtime identity approval required}"
R=/home/user/.cache/agrisense-b32
E=docs/M3/evidence/f02-b3-2-s3-r26
P="$R/venv/bin/python"
test "$(git rev-parse HEAD)" = "$APPROVED_CANDIDATE" || exit 1
test -z "$(git status --porcelain)" || exit 1
test "$(sha256sum "$(readlink -f "$P")" | cut -d' ' -f1)" = "$APPROVED_RUNTIME_SHA256" || exit 1
OUT="$E/current-evidence-only-$(git rev-parse --short=12 HEAD)"
mkdir -m 700 "$OUT" || exit 1
export AGRISENCE_RUNTIME_ROOT="$R" LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"
export HOME="$R/home" XDG_CACHE_HOME="$R/xdg-cache" TORCHINDUCTOR_CACHE_DIR="$R/torchinductor" TRITON_CACHE_DIR="$R/triton"
export TMPDIR="$(mktemp -d /tmp/agrisense-b32-audit-tmp-XXXXXXXX)" PYTHONPATH="$PWD/tests" YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
unset AGRISENCE_DB_PATH PYTEST_PLUGINS
printf 'CANDIDATE=%s\nRUNTIME_SHA256=%s\nNODE_LIST_SHA256=' "$APPROVED_CANDIDATE" "$APPROVED_RUNTIME_SHA256" > "$OUT/identity.txt"
sha256sum "$E/current-verification-node-list.txt" >> "$OUT/identity.txt"
for s in '' -wal -shm -journal; do test ! -e "data/agrisense_state.sqlite3$s" || { echo "DEFAULT_DB_OR_SIDECAR_PRESENT=$s" | tee -a "$OUT/identity.txt"; exit 1; }; done
"$P" scripts/generate_f02_b3_2_partial_matrix.py --check > "$OUT/generator.txt" 2>&1
GENERATOR_EXIT=$?; printf 'GENERATOR_EXIT=%s\n' "$GENERATOR_EXIT" >> "$OUT/generator.txt"
mapfile -t NODES < "$E/current-verification-node-list.txt"
"$P" scripts/f02_b3_2_runtime/isolated_pytest.py -q -o xfail_strict=true "${NODES[@]}" --tb=short --junitxml="$PWD/$OUT/proof.xml" 2>&1 | tee "$OUT/proof.log"
PROOF_EXIT=${PIPESTATUS[0]}; printf 'PROOF_EXIT=%s\n' "$PROOF_EXIT" | tee -a "$OUT/proof.log"
for s in '' -wal -shm -journal; do if test -e "data/agrisense_state.sqlite3$s"; then echo "POST_DEFAULT_DB_OR_SIDECAR_PRESENT=$s" | tee -a "$OUT/identity.txt"; else echo "POST_DEFAULT_DB_OR_SIDECAR_ABSENT=$s" >> "$OUT/identity.txt"; fi; done
printf 'GENERATOR_EXIT=%s\nPROOF_EXIT=%s\n' "$GENERATOR_EXIT" "$PROOF_EXIT"
```

The prepared command has not been executed. If its `ISOLATION_CHILD_STATUS` is not PASS, the child report is absent, the default DB/sidecar check changes, collection skips/fails, or the generator fails, preserve the evidence and report failure. Separate central review, strict audit and post-authorization regression remain required.
