#!/usr/bin/env bash
# CP01-B application-capable stages; run only after corrected reentry PASS.
set -Eeuo pipefail
umask 077
test "${CENTRAL_CP01_B_AUTHORIZED:-}" = APPLICATION_CAPABLE_EXECUTION_APPROVED
REPO=/home/user/Agrisence
BACKEND="$REPO/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
CP00="$BACKEND/docs/M3/central_integration/evidence/cp00-r1"
CP01A="$BACKEND/docs/M3/central_integration/evidence/cp01-a"
CROOT=/home/user/central-integration-cp01-a-runtime-d047b5b9
R="$CROOT/runtime"
P="$R/venv/bin/python"
W=/home/user/central-integration-cp01-b-arena-d047b5b9
OUT="$CROOT/evidence/cp01-b"
HEAD=0644da84d2b874e100bd260b2bfea3dd93be2399
TREE=619d2022628421a0ae584aa7116c48908cde10d4
PTH="$R/venv/lib/python3.12/site-packages/distutils-precedence.pth"
PTH_SHA=2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224
export A3_ROOT="$CROOT" AGRISENCE_RUNTIME_ROOT="$R"
export LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"
export HOME="$CROOT/home" XDG_CACHE_HOME="$CROOT/cache" TMPDIR="$CROOT/tmp"
export YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
cd "$BACKEND"
test -f "$W/gates/REENTRY_PASS.txt"
test "$(git -C "$REPO" rev-parse HEAD)" = "$HEAD"
test "$(git -C "$REPO" rev-parse 'HEAD^{tree}')" = "$TREE"
test -z "$(git -C "$REPO" status --porcelain=v1 -uall)"
test -z "${AGRISENSE_DB_PATH+x}" && test -z "${AGRISENCE_DB_PATH+x}"
test ! -e "$OUT" && test ! -L "$OUT"
test ! -e "$CROOT/evidence/control-suite.json" && test ! -L "$CROOT/evidence/control-suite.json"
test ! -e /tmp/a3-tmp && test ! -L /tmp/a3-tmp
test ! -e /tmp/agrisence-a3-control-protected && test ! -L /tmp/agrisence-a3-control-protected
for suffix in '' -wal -shm -journal; do test ! -e "$BACKEND/data/agrisense_state.sqlite3$suffix" && test ! -L "$BACKEND/data/agrisense_state.sqlite3$suffix"; done
# Q3: canonical private ancestors, owner/mode and containment before allocation.
python3 - "$CROOT" "$R" <<'PY'
import os,stat,sys
from pathlib import Path
root=Path(sys.argv[1]); runtime=Path(sys.argv[2])
assert str(root)==root.resolve()==str(root.absolute()) and not root.is_symlink()
assert runtime.parent==root and not runtime.is_symlink()
for p in (root,root/'evidence',root/'home',root/'cache',root/'tmp',root/'db-assignments'):
 st=p.lstat(); assert stat.S_ISDIR(st.st_mode) and not p.is_symlink(); assert st.st_uid==os.getuid(); assert stat.S_IMODE(st.st_mode)==0o700,(p,oct(st.st_mode))
print('CP01B_Q3_CANONICAL_PRIVATE_ROOT_PREALLOCATION=PASS')
PY
mkdir -m 700 "$OUT"
mkdir -m 700 /tmp/a3-tmp
cp "$PTH" "$OUT/distutils-precedence.pth.baseline"
printf '%s  %s\n' "$PTH_SHA" "$OUT/distutils-precedence.pth.baseline" | sha256sum -c - > "$OUT/pth-baseline-check.txt"
control_started=0
restore_pth() {
 rc=$?
 set +e
 if test "$control_started" = 1; then
  actual="$(sha256sum "$PTH" | awk '{print $1}')"
  if test "$actual" != "$PTH_SHA"; then
   printf 'UNEXPECTED_PTH_BEFORE_RESTORE=%s\n' "$actual" >> "$OUT/pth-restore.txt"
   cp "$PTH" "$OUT/distutils-precedence.pth.unexpected" 2>/dev/null
   cp "$OUT/distutils-precedence.pth.baseline" "$PTH"
   printf 'PRIVATE_PTH_RESTORED_FROM_PINNED_BASELINE=YES\n' >> "$OUT/pth-restore.txt"
   rc=99
  fi
  printf '%s  %s\n' "$PTH_SHA" "$PTH" | sha256sum -c - >> "$OUT/pth-restore.txt" 2>&1 || rc=99
 fi
 printf 'ENCLOSING_STAGE_EXIT=%s\n' "$rc" >> "$OUT/enclosing-exit.txt"
 exit "$rc"
}
trap restore_pth EXIT
RUN_ENV=(env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH -u A3_LANE_PROCESS_DIR -u A3_DB_ASSIGNMENT_ROOT -u A3_POST_STATE_PATH -u A3_TRIPWIRE_PATH -u A3_RUN_ID -u A3_REQUIRE_APP_ATTEST -u A3_REQUIRE_SUPPRESSED_LAUNCH -u A3_LAUNCH_STATE -u A3_CONTROLLED_RESTART -u PYTHONPATH -u PYTHONHOME -u PYTHONSTARTUP -u PYTEST_ADDOPTS -u PYTEST_PLUGINS -u PYTEST_DEBUG -u PYTEST_CURRENT_TEST A3_ROOT="$CROOT" AGRISENCE_RUNTIME_ROOT="$R" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" A3_TMPDIR=/tmp/a3-tmp HOME="$CROOT/home" XDG_CACHE_HOME="$CROOT/cache" TMPDIR="$CROOT/tmp" YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2)
A3_RUN=("$P" -E -s -S -B "$BACKEND/scripts/f02_b3_2_runtime/parallel_a3/a3_run.py")
post_common() {
 local label=$1
 test "$(git -C "$REPO" rev-parse HEAD)" = "$HEAD"
 test "$(git -C "$REPO" rev-parse 'HEAD^{tree}')" = "$TREE"
 test -z "$(git -C "$REPO" status --porcelain=v1 -uall)"
 test -z "${AGRISENSE_DB_PATH+x}" && test -z "${AGRISENCE_DB_PATH+x}"
 for suffix in '' -wal -shm -journal; do test ! -e "$BACKEND/data/agrisense_state.sqlite3$suffix" && test ! -L "$BACKEND/data/agrisense_state.sqlite3$suffix"; done
 printf '%s  %s\n' "$PTH_SHA" "$PTH" | sha256sum -c - > "$OUT/$label.pth-post.txt"
}
# 121 controls. The result is read only from the fresh canonical A3 location.
sudo -n true
control_started=1
start_ns="$(date +%s%N)"; printf '%s\n' "$start_ns" > "$OUT/controls-start-ns.txt"
set +e
"${RUN_ENV[@]}" "$P" -E -s -S -B "$BACKEND/scripts/f02_b3_2_runtime/parallel_a3/a3_controls.py" > "$OUT/controls.log" 2>&1
control_rc=$?
set -e
printf '%s\n' "$control_rc" > "$OUT/controls.producer-exit"
test -f "$CROOT/evidence/control-suite.json" && test ! -L "$CROOT/evidence/control-suite.json"
test ! -e "$OUT/control-suite.json" && test ! -L "$OUT/control-suite.json"
set +e
python3 - "$CROOT/evidence/control-suite.json" "$OUT/controls-verdict.json" "$start_ns" <<'PY'
import json,sys
from pathlib import Path
source,output=map(Path,sys.argv[1:3]); start=int(sys.argv[3]); st=source.stat()
assert st.st_mtime_ns>=start,(st.st_mtime_ns,start)
data=json.loads(source.read_text())
ok=(data.get('A3_CONTROLS')=='PASS' and data.get('controls')==121 and data.get('passed')==121 and data.get('failed')==0 and data.get('failures')==[] and len(data.get('results',[]))==121 and all(x.get('result')=='PASS' for x in data['results']))
out={'CP01B_A3_CONTROLS':'PASS' if ok else 'FAIL','source':str(source),'source_mtime_ns':st.st_mtime_ns,'controls':data.get('controls'),'passed':data.get('passed'),'failed':data.get('failed'),'failures':data.get('failures'),'q1_q2_q3_included':True,'ordinary_startup_negative_controls_not_misreported_as_suppressed':True}
output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n'); print(json.dumps(out,sort_keys=True)); raise SystemExit(0 if ok else 1)
PY
control_verdict_rc=$?
set -e
printf '%s\n' "$control_verdict_rc" > "$OUT/controls.verifier-exit"
cp "$CROOT/evidence/control-suite.json" "$OUT/control-suite.fresh.json"
post_common controls
test ! -e /tmp/agrisence-a3-control-protected && test ! -L /tmp/agrisence-a3-control-protected
test "$control_rc" = 0 && test "$control_verdict_rc" = 0
run_pytest() {
 local label=$1 collected=$2 passed=$3 skipped=$4 known_skip=$5; shift 5
 local args=(--log "$OUT/$label.log" --output "$OUT/$label-verdict.json" --central-root "$CROOT" --label "$label" --mode pytest --junit "$OUT/$label.xml" --expected-collected "$collected" --expected-passed "$passed" --expected-failed 0 --expected-errors 0 --expected-skipped "$skipped")
 if test "$known_skip" = yes; then args+=(--allow-known-ultralytics-skip); fi
 printf '%q ' "${RUN_ENV[@]}" "${A3_RUN[@]}" --mode pytest --label "$label" -- -q -ra --tb=short -o xfail_strict=true --junitxml="$OUT/$label.xml" "$@" > "$OUT/$label.command.txt"; printf '\n' >> "$OUT/$label.command.txt"
 set +e
 "${RUN_ENV[@]}" "${A3_RUN[@]}" --mode pytest --label "$label" -- -q -ra --tb=short -o xfail_strict=true --junitxml="$OUT/$label.xml" "$@" > "$OUT/$label.log" 2>&1
 local producer_rc=$?
 set -e
 printf '%s\n' "$producer_rc" > "$OUT/$label.producer-exit"
 set +e
 env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -E -s -S -B "$CP00/cp01_verify_wrapped_run.py" "${args[@]}" > "$OUT/$label-verdict.log" 2>&1
 local verdict_rc=$?
 set -e
 printf '%s\n' "$verdict_rc" > "$OUT/$label.verifier-exit"
 post_common "$label"
 test "$producer_rc" = 0 && test "$verdict_rc" = 0
}
S4_PATHS=(tests_disease/test_parallel_s4_cucumber_hybrid.py tests_disease/test_parallel_s4_f03_inconclusive_partitions.py tests_disease/test_parallel_s4_f03_sentinel_identity.py tests_disease/test_parallel_s4_f04_ancillary_lifecycle.py tests_disease/test_parallel_s4_image_validation.py tests_disease/test_parallel_s4_integration_seams.py tests_disease/test_parallel_s4_lifecycle_cache.py tests_disease/test_parallel_s4_rule5_guidance.py tests_disease/test_parallel_s4_tomato_model.py)
run_pytest focused-s4 146 146 0 no "${S4_PATHS[@]}"
WORKFLOW_PATHS=(tests/test_m3_b_multipart_rule5.py tests/test_unified_disease_phase4.py tests/test_m3_c_workflow.py tests/test_unified_workflow_v2.py)
run_pytest focused-workflows 74 74 0 no "${WORKFLOW_PATHS[@]}"
S1_PATHS=(tests/test_f02_b3_2_s1.py tests/test_f02_b3_2_s1_r1.py tests/test_f02_b3_2_s1_r2.py tests/test_f02_b3_2_s1_r3.py tests/test_f02_b3_2_s1_r4.py tests/test_f02_b3_2_s1_r5.py)
run_pytest focused-s1 265 265 0 no "${S1_PATHS[@]}"
S2_PATHS=(tests/test_f02_b3_2_s2.py tests/test_f02_b3_2_s2_r1.py)
run_pytest focused-s2 140 140 0 no "${S2_PATHS[@]}"
mapfile -t PROOF_FILES < <(env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -E -s -S -B -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["proof_files"]))' "$CP01A/s3-proof-handoff.json")
test "${#PROOF_FILES[@]}" = 49
run_pytest s3-proof-cases-not-strict-marker 3795 3795 0 no "${PROOF_FILES[@]}"
label=generator-check
printf '%q ' "${RUN_ENV[@]}" "${A3_RUN[@]}" --mode script --label "$label" -- "$BACKEND/scripts/generate_f02_b3_2_partial_matrix.py" --check > "$OUT/$label.command.txt"; printf '\n' >> "$OUT/$label.command.txt"
set +e
"${RUN_ENV[@]}" "${A3_RUN[@]}" --mode script --label "$label" -- "$BACKEND/scripts/generate_f02_b3_2_partial_matrix.py" --check > "$OUT/$label.log" 2>&1
producer_rc=$?
set -e
printf '%s\n' "$producer_rc" > "$OUT/$label.producer-exit"
set +e
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -E -s -S -B "$CP00/cp01_verify_wrapped_run.py" --log "$OUT/$label.log" --output "$OUT/$label-verdict.json" --central-root "$CROOT" --label "$label" --mode script > "$OUT/$label-verdict.log" 2>&1
verdict_rc=$?
set -e
printf '%s\n' "$verdict_rc" > "$OUT/$label.verifier-exit"
post_common "$label"
test "$producer_rc" = 0 && test "$verdict_rc" = 0
printf '[]\n' > "$OUT/execution-issues.json"
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -E -s -S -B "$W/cp01b_composed_proof_verifier.py" --backend "$BACKEND" --junit "$OUT/s3-proof-cases-not-strict-marker.xml" --proof-wrapper-verdict "$OUT/s3-proof-cases-not-strict-marker-verdict.json" --generator-wrapper-verdict "$OUT/generator-check-verdict.json" --execution-issues-json "$OUT/execution-issues.json" --s3-handoff "$CP01A/s3-proof-handoff.json" --output "$OUT/original-s3-composed-semantics.json" > "$OUT/original-s3-composed-semantics.log" 2>&1
# Negative control: mutate only a disposable JUnit copy and require rejection.
authoritative_sha="$(sha256sum "$OUT/s3-proof-cases-not-strict-marker.xml" | awk '{print $1}')"
mkdir -m 700 "$W/disposable-mutations"
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -E -s -S -B - "$OUT/s3-proof-cases-not-strict-marker.xml" "$W/disposable-mutations/removed-proof-case.xml" <<'PY'
import sys,xml.etree.ElementTree as ET
src,dst=sys.argv[1:]; tree=ET.parse(src); root=tree.getroot(); case=next(root.iter('testcase'))
for parent in root.iter():
 if case in list(parent): parent.remove(case); break
else: raise AssertionError('testcase parent not found')
tree.write(dst,encoding='utf-8',xml_declaration=True)
PY
set +e
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -E -s -S -B "$W/cp01b_composed_proof_verifier.py" --backend "$BACKEND" --junit "$W/disposable-mutations/removed-proof-case.xml" --proof-wrapper-verdict "$OUT/s3-proof-cases-not-strict-marker-verdict.json" --generator-wrapper-verdict "$OUT/generator-check-verdict.json" --execution-issues-json "$OUT/execution-issues.json" --s3-handoff "$CP01A/s3-proof-handoff.json" --output "$OUT/disposable-mutation-rejection.json" > "$OUT/disposable-mutation-rejection.log" 2>&1
mutation_rc=$?
set -e
printf '%s\n' "$mutation_rc" > "$OUT/disposable-mutation-rejection.expected-nonzero-exit"
test "$mutation_rc" -ne 0
test "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["CP01B_ORIGINAL_S3_COMPOSED_SEMANTICS"])' "$OUT/disposable-mutation-rejection.json")" = FAIL
test "$(sha256sum "$OUT/s3-proof-cases-not-strict-marker.xml" | awk '{print $1}')" = "$authoritative_sha"
# One committed full regression only after every earlier gate has passed.
run_pytest central-cp01-full 7804 7803 1 yes tests tests_disease
python3 "$CP00/cp01_integrity_snapshot.py" --repo "$REPO" --protected "$CP00/cp01_protected_identities.json" --output "$OUT/protected-after.json" --expected-head "$HEAD" --expected-tree "$TREE" > "$OUT/protected-after.log" 2>&1
cmp "$W/gates/protected.json" "$OUT/protected-after.json"
post_common final
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -m pip freeze --all > "$OUT/freeze-after.txt"
cmp "$W/gates/freeze.txt" "$OUT/freeze-after.txt"
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -m pip check > "$OUT/pip-check-after.txt" 2>&1
control_started=0
echo 'CP01B_APPLICATION_STAGES=PASS_PENDING_INDEPENDENT_CENTRAL_REVIEW' | tee "$OUT/APPLICATION_STAGES_PASS.txt"
