#!/usr/bin/env bash
# R2 actual application stages on the fresh ordinary checkout and measured runtime.
set -Eeuo pipefail
umask 077
test "${CENTRAL_CP01_B_R2_AUTHORIZED:-}" = APPLICATION_CAPABLE_EXECUTION_APPROVED
test "${CENTRAL_CP01_B_AUTHORIZED:-}" = APPLICATION_CAPABLE_EXECUTION_APPROVED
W=/home/user/central-integration-cp01-b-r2-arena-d047b5b9-attempt-001
C="$W/checkout"
REPO="$C"
BACKEND="$C/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
CP00="$BACKEND/docs/M3/central_integration/evidence/cp00-r1"
CP01A="$BACKEND/docs/M3/central_integration/evidence/cp01-a"
A3="$W/a3-runtime"
CROOT="$A3"
R="$A3/runtime"
P="$R/venv/bin/python"
OUT="$A3/evidence/cp01-b-r2"
HEAD=80e7a6c85685583ece050ed5701a2aa54cbda322
TREE=20a83d6b404374242953db439b82f231c8b619df
ATTEMPT=CENTRAL-INTEGRATION-CP01-B-R2-ATTEMPT-001
PTH="$R/venv/lib/python3.12/site-packages/distutils-precedence.pth"
PTH_SHA=2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224
export A3_ROOT="$A3" AGRISENCE_RUNTIME_ROOT="$R"
export LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"
export HOME="$A3/home" XDG_CACHE_HOME="$A3/cache" TMPDIR="$A3/tmp"
export YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
test -z "${AGRISENSE_DB_PATH+x}" && test -z "${AGRISENCE_DB_PATH+x}"
cd "$BACKEND"
python3 "$W/orchestration/r2_assert_authority.py" "$W" > "$W/gates/dispatch-authority.log" 2>&1
python3 "$W/orchestration/r2_runtime_reverify.py" "$W/orchestration/r2-runtime-identity.json" "$W/gates/dispatch-runtime-reverify.json" > "$W/gates/dispatch-runtime-reverify.log" 2>&1
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -E -s -S -B -c 'import sys; assert sys.version_info[:3]==(3,12,12); assert sys.flags.ignore_environment and sys.flags.no_user_site and sys.flags.no_site and sys.flags.dont_write_bytecode' > "$W/gates/dispatch-suppressed.txt" 2>&1
test "$(git -C "$C" rev-parse HEAD)" = "$HEAD"
test "$(git -C "$C" rev-parse 'HEAD^{tree}')" = "$TREE"
test -z "$(git -C "$C" status --porcelain=v1 -uall)"
test ! -e "$OUT" && test ! -L "$OUT"
test ! -e "$A3/evidence/control-suite.json" && test ! -L "$A3/evidence/control-suite.json"
test ! -e /tmp/a3-tmp && test ! -L /tmp/a3-tmp
test ! -e /tmp/agrisence-a3-control-protected && test ! -L /tmp/agrisence-a3-control-protected
for suffix in '' -wal -shm -journal; do test ! -e "$BACKEND/data/agrisense_state.sqlite3$suffix" && test ! -L "$BACKEND/data/agrisense_state.sqlite3$suffix"; done
# No unrelated recovered-runtime process may overlap intentional .pth controls.
if ps -eo args | grep -F "$R/" | grep -v -E 'grep -F| r2_application_stages.sh' | grep -q .; then echo 'Unexpected recovered-runtime process' >&2; exit 1; fi
sudo -n true
mkdir -m 700 "$OUT"
mkdir -m 700 /tmp/a3-tmp
cp "$W/orchestration/fresh-reentry-authority.json" "$OUT/fresh-reentry-authority.json"
cp "$W/orchestration/r2-runtime-identity.json" "$OUT/runtime-identity.json"
cp "$PTH" "$OUT/distutils-precedence.pth.baseline"
printf '%s  %s\n' "$PTH_SHA" "$OUT/distutils-precedence.pth.baseline" | sha256sum -c - > "$OUT/pth-baseline-check.txt"
control_started=0
finish() {
 rc=$?; set +e
 actual="$(sha256sum "$PTH" | awk '{print $1}')"
 if test "$actual" != "$PTH_SHA"; then
  printf 'UNEXPECTED_PTH_BEFORE_RESTORE=%s\n' "$actual" >> "$OUT/pth-restore.txt"
  if test "$control_started" = 1; then cp "$PTH" "$OUT/distutils-precedence.pth.unexpected"; cp "$OUT/distutils-precedence.pth.baseline" "$PTH"; rc=99; fi
 fi
 printf '%s  %s\n' "$PTH_SHA" "$PTH" | sha256sum -c - >> "$OUT/pth-restore.txt" 2>&1 || rc=99
 printf 'ENCLOSING_STAGE_EXIT=%s\n' "$rc" >> "$OUT/enclosing-exit.txt"
 exit "$rc"
}
trap finish EXIT
RUN_ENV=(env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH -u A3_LANE_PROCESS_DIR -u A3_DB_ASSIGNMENT_ROOT -u A3_POST_STATE_PATH -u A3_TRIPWIRE_PATH -u A3_RUN_ID -u A3_REQUIRE_APP_ATTEST -u A3_REQUIRE_SUPPRESSED_LAUNCH -u A3_LAUNCH_STATE -u A3_CONTROLLED_RESTART -u PYTHONPATH -u PYTHONHOME -u PYTHONSTARTUP -u PYTEST_ADDOPTS -u PYTEST_PLUGINS -u PYTEST_DEBUG -u PYTEST_CURRENT_TEST A3_ROOT="$A3" AGRISENCE_RUNTIME_ROOT="$R" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" A3_TMPDIR=/tmp/a3-tmp HOME="$A3/home" XDG_CACHE_HOME="$A3/cache" TMPDIR="$A3/tmp" YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2)
A3_RUN=("$P" -E -s -S -B "$BACKEND/scripts/f02_b3_2_runtime/parallel_a3/a3_run.py")
post_common() {
 local label=$1
 test "$(git -C "$C" rev-parse HEAD)" = "$HEAD"
 test "$(git -C "$C" rev-parse 'HEAD^{tree}')" = "$TREE"
 test -z "$(git -C "$C" status --porcelain=v1 -uall)"
 test -z "${AGRISENSE_DB_PATH+x}" && test -z "${AGRISENCE_DB_PATH+x}"
 for suffix in '' -wal -shm -journal; do test ! -e "$BACKEND/data/agrisense_state.sqlite3$suffix" && test ! -L "$BACKEND/data/agrisense_state.sqlite3$suffix"; done
 printf '%s  %s\n' "$PTH_SHA" "$PTH" | sha256sum -c - > "$OUT/$label.pth-post.txt"
 python3 "$W/orchestration/r2_runtime_reverify.py" "$W/orchestration/r2-runtime-identity.json" "$OUT/$label.runtime.json" > "$OUT/$label.runtime.log" 2>&1
 python3 "$CP00/cp01_integrity_snapshot.py" --repo "$C" --protected "$CP00/cp01_protected_identities.json" --output "$OUT/$label.protected.json" --expected-head "$HEAD" --expected-tree "$TREE" > "$OUT/$label.protected.log" 2>&1
 cmp "$W/gates/protected-before.json" "$OUT/$label.protected.json"
}
control_started=1
start_ns="$(date +%s%N)"; printf '%s\n' "$start_ns" > "$OUT/controls-start-ns.txt"
printf '%q ' "${RUN_ENV[@]}" "$P" -E -s -S -B "$BACKEND/scripts/f02_b3_2_runtime/parallel_a3/a3_controls.py" > "$OUT/controls.command.txt"; printf '\n' >> "$OUT/controls.command.txt"
set +e
"${RUN_ENV[@]}" "$P" -E -s -S -B "$BACKEND/scripts/f02_b3_2_runtime/parallel_a3/a3_controls.py" > "$OUT/controls.log" 2>&1
control_rc=$?
set -e
printf '%s\n' "$control_rc" > "$OUT/controls.producer-exit"
test -f "$A3/evidence/control-suite.json" && test ! -L "$A3/evidence/control-suite.json"
test ! -e "$OUT/control-suite.json" && test ! -L "$OUT/control-suite.json"
set +e
python3 - "$A3/evidence/control-suite.json" "$OUT/controls-verdict.json" "$start_ns" <<'PY'
import json,sys
from pathlib import Path
source,output=map(Path,sys.argv[1:3]); start=int(sys.argv[3]); st=source.stat(); data=json.loads(source.read_text()); names=[x.get('control','') for x in data.get('results',[])]
ok=(st.st_mtime_ns>=start and data.get('A3_CONTROLS')=='PASS' and data.get('controls')==121 and data.get('passed')==121 and data.get('failed')==0 and data.get('failures')==[] and len(data.get('results',[]))==121 and all(x.get('result')=='PASS' for x in data['results']) and all(any(q in n for n in names) for q in ('Q1','Q2','Q3')))
out={'CP01B_A3_CONTROLS':'PASS' if ok else 'FAIL','source':str(source),'source_mtime_ns':st.st_mtime_ns,'controls':data.get('controls'),'passed':data.get('passed'),'failed':data.get('failed'),'failures':data.get('failures'),'q1_q2_q3_included':all(any(q in n for n in names) for q in ('Q1','Q2','Q3')),'ordinary_startup_negative_controls_not_misreported_as_suppressed':True}
output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n'); print(json.dumps(out,sort_keys=True)); raise SystemExit(0 if ok else 1)
PY
control_verdict_rc=$?
set -e
printf '%s\n' "$control_verdict_rc" > "$OUT/controls.verifier-exit"
cp "$A3/evidence/control-suite.json" "$OUT/control-suite.fresh.json"
post_common controls
test ! -e /tmp/agrisence-a3-control-protected && test ! -L /tmp/agrisence-a3-control-protected
test "$control_rc" = 0 && test "$control_verdict_rc" = 0
printf '0\n' > "$OUT/controls.stage-exit"
run_pytest() {
 local label=$1 collected=$2 passed=$3 skipped=$4 known_skip=$5; shift 5
 local args=(--log "$OUT/$label.log" --output "$OUT/$label-verdict.json" --central-root "$A3" --label "$label" --mode pytest --junit "$OUT/$label.xml" --expected-collected "$collected" --expected-passed "$passed" --expected-failed 0 --expected-errors 0 --expected-skipped "$skipped")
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
 test -s "$OUT/$label.log" && test -s "$OUT/$label.xml" && test -s "$OUT/$label-verdict.json"
 post_common "$label"
 test "$producer_rc" = 0 && test "$verdict_rc" = 0
 printf '0\n' > "$OUT/$label.stage-exit"
}
S4_PATHS=(tests_disease/test_parallel_s4_cucumber_hybrid.py tests_disease/test_parallel_s4_f03_inconclusive_partitions.py tests_disease/test_parallel_s4_f03_sentinel_identity.py tests_disease/test_parallel_s4_f04_ancillary_lifecycle.py tests_disease/test_parallel_s4_image_validation.py tests_disease/test_parallel_s4_integration_seams.py tests_disease/test_parallel_s4_lifecycle_cache.py tests_disease/test_parallel_s4_rule5_guidance.py tests_disease/test_parallel_s4_tomato_model.py)
run_pytest focused-s4 146 146 0 no "${S4_PATHS[@]}"
python3 "$W/orchestration/r2_inference_attestation.py" "$W" > "$OUT/actual-model-inference.log" 2>&1
WORKFLOW_PATHS=(tests/test_m3_b_multipart_rule5.py tests/test_unified_disease_phase4.py tests/test_m3_c_workflow.py tests/test_unified_workflow_v2.py)
run_pytest focused-workflows 74 74 0 no "${WORKFLOW_PATHS[@]}"
S1_PATHS=(tests/test_f02_b3_2_s1.py tests/test_f02_b3_2_s1_r1.py tests/test_f02_b3_2_s1_r2.py tests/test_f02_b3_2_s1_r3.py tests/test_f02_b3_2_s1_r4.py tests/test_f02_b3_2_s1_r5.py)
run_pytest focused-s1 265 265 0 no "${S1_PATHS[@]}"
S2_PATHS=(tests/test_f02_b3_2_s2.py tests/test_f02_b3_2_s2_r1.py)
run_pytest focused-s2 140 140 0 no "${S2_PATHS[@]}"
mapfile -t PROOF_FILES < <(env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -E -s -S -B -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["proof_files"]))' "$CP01A/s3-proof-handoff.json")
test "${#PROOF_FILES[@]}" = 49
run_pytest s3-proof-cases 3795 3795 0 no "${PROOF_FILES[@]}"
label=generator-check
printf '%q ' "${RUN_ENV[@]}" "${A3_RUN[@]}" --mode script --label "$label" -- "$BACKEND/scripts/generate_f02_b3_2_partial_matrix.py" --check > "$OUT/$label.command.txt"; printf '\n' >> "$OUT/$label.command.txt"
set +e
"${RUN_ENV[@]}" "${A3_RUN[@]}" --mode script --label "$label" -- "$BACKEND/scripts/generate_f02_b3_2_partial_matrix.py" --check > "$OUT/$label.log" 2>&1
producer_rc=$?
set -e
printf '%s\n' "$producer_rc" > "$OUT/$label.producer-exit"
set +e
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -E -s -S -B "$CP00/cp01_verify_wrapped_run.py" --log "$OUT/$label.log" --output "$OUT/$label-verdict.json" --central-root "$A3" --label "$label" --mode script > "$OUT/$label-verdict.log" 2>&1
verdict_rc=$?
set -e
printf '%s\n' "$verdict_rc" > "$OUT/$label.verifier-exit"
test -s "$OUT/$label.log" && test -s "$OUT/$label-verdict.json"
post_common "$label"
test "$producer_rc" = 0 && test "$verdict_rc" = 0
printf '0\n' > "$OUT/$label.stage-exit"
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -E -s -S -B "$W/orchestration/r2_measure_execution_issues.py" "$W" > "$OUT/execution-issues.log" 2>&1
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -E -s -S -B "$W/orchestration/r2_composed_proof_verifier.py" --repo "$C" --backend "$BACKEND" --junit "$OUT/s3-proof-cases.xml" --proof-wrapper-verdict "$OUT/s3-proof-cases-verdict.json" --generator-wrapper-verdict "$OUT/generator-check-verdict.json" --execution-issues-json "$OUT/execution-issues.json" --s3-handoff "$CP01A/s3-proof-handoff.json" --output "$OUT/original-s3-composed-semantics.json" --context authoritative --attempt-id "$ATTEMPT" > "$OUT/original-s3-composed-semantics.log" 2>&1
post_common composed-s3
printf '0\n' > "$OUT/composed-s3.stage-exit"
run_pytest central-r2-full 7804 7803 1 yes tests tests_disease
# Final measured repository, runtime and assignment reconciliation.
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH python3 "$W/r2_repository_gate.py" "$C" "$OUT/repository-final.json" > "$OUT/repository-final.log" 2>&1
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -m pip freeze --all > "$OUT/freeze-after.txt"
cmp "$W/gates/freeze-before.txt" "$OUT/freeze-after.txt"
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -m pip check > "$OUT/pip-check-after.txt" 2>&1
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" AGRISENCE_RUNTIME_ROOT="$R" AGRISENCE_BUILD_TOOLS="$A3/build-tools/bin" PATH="$A3/build-tools/bin:$PATH" bash "$BACKEND/scripts/f02_b3_2_runtime/runtime.sh" --preflight > "$OUT/runtime-preflight-after.log" 2>&1
grep -Fx 'LOCAL_RUNTIME_PREFLIGHT=PASS; portable deployment and independent approval not established' "$OUT/runtime-preflight-after.log" > "$OUT/runtime-preflight-after-verdict.txt"
python3 "$W/orchestration/r2_runtime_reverify.py" "$W/orchestration/r2-runtime-identity.json" "$OUT/runtime-final.json" > "$OUT/runtime-final.log" 2>&1
ldd "$R/python312/lib/python3.12/lib-dynload/_ssl.cpython-312-x86_64-linux-gnu.so" > "$OUT/native-linkage-final.txt"
grep -F "libssl.so.3 => $R/deps/lib64/libssl.so.3" "$OUT/native-linkage-final.txt"
grep -F "libcrypto.so.3 => $R/deps/lib64/libcrypto.so.3" "$OUT/native-linkage-final.txt"
python3 - "$W" <<'PY'
import json,sys
from pathlib import Path
W=Path(sys.argv[1]); O=W/'a3-runtime/evidence/cp01-b-r2'; labels=['focused-s4','focused-workflows','focused-s1','focused-s2','s3-proof-cases','generator-check','central-r2-full']; runs=[]; dbs=[]
for label in labels:
 v=json.loads((O/f'{label}-verdict.json').read_text()); assert v['CP01_WRAPPED_RUN']=='PASS' and v['child_status']==v['overall_status']==0 and v['post_state_status']=='PASS',label; runs.append(v['run_id']); dbs.append(v['db_path'])
 for kind in ('producer','verifier','stage'): assert (O/f'{label}.{kind}-exit').read_text().strip()=='0',(label,kind)
assert len(set(runs))==len(runs)==7 and len(set(dbs))==len(dbs)==7
full=json.loads((O/'central-r2-full-verdict.json').read_text()); assert full['junit_counts']=={'collected':7804,'passed':7803,'failed':0,'errors':0,'skipped':1}
assert full['skip_identities']==[{'classname':'tests_disease.test_integration_contracts','name':'test_missing_ultralytics_never_silent_classifier_fallback','message':'Ultralytics installed; test the full cucumber model separately'}]
composed=json.loads((O/'original-s3-composed-semantics.json').read_text()); assert composed['CP01B_R2_COMPOSED_SEMANTICS']=='PASS' and composed['fresh_integrated_execution'] and not composed['unresolved_obligations']
measured=json.loads((O/'execution-issues.json').read_text()); assert measured['R2_MEASURED_EXECUTION_ISSUES']=='PASS' and measured['issues']==[]
inference=json.loads((O/'actual-model-inference.json').read_text()); assert inference['R2_ACTUAL_MODEL_INFERENCE']=='PASS'
result={'R2_FINAL_RECONCILIATION':'PASS','unique_run_ids':runs,'unique_database_paths':dbs,'full_counts':full['junit_counts'],'skip_identities':full['skip_identities'],'composed_s3':'PASS','measured_execution_issues':0,'actual_model_inference':'PASS'}
(O/'final-reconciliation.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps(result,sort_keys=True))
PY
post_common final
control_started=0
echo 'R2_APPLICATION_STAGES=PASS_PENDING_INDEPENDENT_CENTRAL_REVIEW' | tee "$OUT/APPLICATION_STAGES_PASS.txt"
