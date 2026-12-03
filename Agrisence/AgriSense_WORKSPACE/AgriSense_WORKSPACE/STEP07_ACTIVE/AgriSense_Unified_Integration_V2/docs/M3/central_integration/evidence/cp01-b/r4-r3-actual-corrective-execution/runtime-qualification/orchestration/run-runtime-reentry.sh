#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
W=$ATTEMPT_ROOT
C=$W/checkout-parent/checkout
B=$C/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
R2=$B/docs/M3/central_integration/evidence/cp01-b/r2-environment-recovery
CROOT=$W/a3-runtime
R=$CROOT/runtime
P=$R/venv/bin/python
export A3_ROOT=$CROOT AGRISENCE_RUNTIME_ROOT=$R
export LD_LIBRARY_PATH=$R/deps/lib:$R/deps/lib64
export HOME=$CROOT/home XDG_CACHE_HOME=$CROOT/cache TMPDIR=$CROOT/tmp
export YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
unset AGRISENSE_DB_PATH AGRISENCE_DB_PATH PYTHONPATH PYTHONHOME PYTHONSTARTUP
for s in '' -wal -shm -journal; do test ! -e "$B/data/agrisense_state.sqlite3$s" && test ! -L "$B/data/agrisense_state.sqlite3$s"; done
test -z "$(find "$CROOT/db-assignments" -mindepth 1 -maxdepth 1 -print -quit)"
(cd "$CROOT" && sha256sum -c "$W/gates/native-hashes.sha256") > "$W/gates/native-hashes-before-reentry.txt"
set +e
"$P" -E -s -S -B "$W/orchestration/r2_initial_startup-suppressed.py" "$W" > "$W/gates/startup-suppressed.log" 2>&1
rc=$?
printf '%s\n' "$rc" > "$W/gates/startup-suppressed.exit"
set -e
test "$rc" = 0
set +e
"$P" -E -s -B "$W/orchestration/r2_venv_prefix.py" "$W" > "$W/gates/venv-prefix.log" 2>&1
rc=$?
printf '%s\n' "$rc" > "$W/gates/venv-prefix.exit"
set -e
test "$rc" = 0
set +e
"$P" -E -s -B "$R2/commands/r2_runtime_dependency_gate.py" "$W" > "$W/gates/runtime-dependencies.log" 2>&1
rc=$?
printf '%s\n' "$rc" > "$W/gates/runtime-dependencies.exit"
set -e
test "$rc" = 0
set +e
"$P" -E -s -B -m pip check > "$W/gates/pip-check-before.log" 2>&1
rc=$?
printf '%s\n' "$rc" > "$W/gates/pip-check-before.exit"
set -e
test "$rc" = 0
"$P" -E -s -B -m pip freeze --all > "$W/gates/freeze-before.txt"
test "$(wc -l < "$W/gates/freeze-before.txt")" -eq 123
printf '%s  %s\n' 75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597 "$W/gates/freeze-before.txt" | sha256sum -c - > "$W/gates/freeze-before-check.txt"
cmp "$W/gates/freeze-before.txt" "$B/docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt"
printf '%s\n' 1.6.0 > "$W/gates/glvnd-version.txt"
"$CROOT/build-tools/bin/meson" introspect --projectinfo "$R/glvnd-build" > "$W/gates/glvnd-project.json"
"$P" -E -s -S -B -c 'import json,sys; assert json.load(open(sys.argv[1]))["version"]=="1.6.0"' "$W/gates/glvnd-project.json"
grep -Fx 'Version: 1.6.0' "$R/deps/lib/pkgconfig/libglvnd.pc" > "$W/gates/glvnd-version-pkgconfig.txt"
set +e
(cd "$B" && bash scripts/f02_b3_2_runtime/runtime.sh --preflight) > "$W/gates/runtime-preflight-before.log" 2>&1
rc=$?
printf '%s\n' "$rc" > "$W/gates/runtime-preflight-before.exit"
set -e
test "$rc" = 0
grep -Fx 'LOCAL_RUNTIME_PREFLIGHT=PASS; portable deployment and independent approval not established' "$W/gates/runtime-preflight-before.log" > "$W/gates/runtime-preflight-verdict.txt"
(cd "$CROOT" && sha256sum -c "$W/gates/native-hashes.sha256") > "$W/gates/native-hashes-after-reentry.txt"
printf 'RUNTIME_REENTRY_GATES=PASS\n' > "$W/gates/RUNTIME_REENTRY_PASS.txt"
cat "$W/gates/startup-suppressed.log" "$W/gates/runtime-dependencies.log" "$W/gates/pip-check-before.log" "$W/gates/runtime-preflight-verdict.txt"
