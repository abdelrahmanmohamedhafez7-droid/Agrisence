#!/usr/bin/env bash
# CENTRAL-INTEGRATION-CP01-B HANDOFF ONLY — NOT EXECUTED DURING CP01-A.
# Separate application-capable authorization is mandatory. No strict marker.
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
OUT="$CROOT/evidence/cp01-b"
SOURCE=7652f0c27e9624880f5c7b53d196f9df7a8a876c
SOURCE_TREE=d005143f96c76f3785cff8ad16ec7ea3986aeb19
SOURCE_PARENT=93d6b52101409f22db39448eee9b2ef835fac833
FOUNDATION=41db190a46bd7427c0077035df8d13c0ceb34a22
export A3_ROOT="$CROOT" AGRISENCE_RUNTIME_ROOT="$R"
export HOME="$CROOT/home" XDG_CACHE_HOME="$CROOT/cache" TMPDIR="$CROOT/tmp"
export YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2

# Entry: exact source ancestry, evidence-only descendants, clean checkout and refs.
cd "$BACKEND"
test "$(git -C "$REPO" branch --show-current)" = arena/d047b5b9-agrisence
test "$(git -C "$REPO" remote get-url origin)" = https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git
git -C "$REPO" merge-base --is-ancestor "$SOURCE" HEAD
test "$(git -C "$REPO" rev-parse "$SOURCE^{tree}")" = "$SOURCE_TREE"
test "$(git -C "$REPO" rev-parse "$SOURCE^")" = "$SOURCE_PARENT"
test "$(git -C "$REPO" rev-list --count "$FOUNDATION"..HEAD)" -ge 3
test -z "$(git -C "$REPO" status --porcelain=v1 -uall)"
test -z "${AGRISENSE_DB_PATH+x}" && test -z "${AGRISENCE_DB_PATH+x}"
test "$(git -C "$REPO" ls-remote --heads origin refs/heads/arena/d047b5b9-agrisence)" = "$(git -C "$REPO" rev-parse HEAD)"$'\trefs/heads/arena/d047b5b9-agrisence'
python3 - "$REPO" "$SOURCE" "$SOURCE_PARENT" <<'PY'
import json,os,subprocess,sys
from pathlib import Path
repo,source,parent=sys.argv[1:]
def git(*a): return subprocess.check_output(['git','-C',repo,*a])
def paths(b): return {os.fsdecode(x) for x in b.split(b'\0') if x}
prefix='Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/'
evidence=paths(git('diff','--name-only','-z',source,'HEAD'))
assert evidence and all(x.startswith(prefix+'docs/M3/central_integration/evidence/cp01-a/') for x in evidence),sorted(evidence)
manifest=json.loads((Path(repo)/prefix/'docs/M3/central_integration/evidence/cp00-r1/cp01_proposed_file_manifest.json').read_text())
expected={x['repository_path'] for x in manifest['records']}
assert paths(git('diff','--name-only','-z',parent,source))==expected
assert not paths(git('diff','--diff-filter=D','--name-only','-z',parent,source))
print('CP01B_ENTRY_SOURCE_AND_EVIDENCE_ANCESTRY=PASS')
PY
python3 "$CP00/cp01_verify_payload.py" --repo "$REPO" --manifest "$CP00/cp01_proposed_file_manifest.json" --output "$CROOT/evidence/cp01b-entry-payload.json"
CANDIDATE="$(git -C "$REPO" rev-parse HEAD)"
CANDIDATE_TREE="$(git -C "$REPO" rev-parse 'HEAD^{tree}')"

# New CP01-B output and fixed A3 locations; never remove an unexpected object.
test ! -e "$OUT" && test ! -L "$OUT"
test ! -e /tmp/a3-tmp && test ! -L /tmp/a3-tmp
test ! -e /tmp/agrisence-a3-control-protected && test ! -L /tmp/agrisence-a3-control-protected
for suffix in '' -wal -shm -journal; do test ! -e "$BACKEND/data/agrisense_state.sqlite3$suffix" && test ! -L "$BACKEND/data/agrisense_state.sqlite3$suffix"; done
mkdir "$OUT"
mkdir -m 700 /tmp/a3-tmp

# Recovered runtime: no rebuild, no binary-equivalence claim, exact CP01-A identity.
test "$(readlink -f "$P")" = "$R/python312/bin/python3.12"
"$P" -E -s -S -B -c 'import sys; assert sys.version_info[:3] == (3,12,12)'
"$P" - "$CP01A/runtime-identity.json" <<'PY'
import hashlib,json,sys
from pathlib import Path
d=json.loads(Path(sys.argv[1]).read_text()); p=Path(d['base_interpreter']); assert hashlib.sha256(p.read_bytes()).hexdigest()==d['base_interpreter_sha256']; print('CP01B_RECOVERED_RUNTIME_IDENTITY=PASS')
PY
"$P" -m pip check > "$OUT/pip-check-before.txt" 2>&1
"$P" -m pip freeze --all > "$OUT/freeze-before.txt"
test "$(wc -l < "$OUT/freeze-before.txt")" = 123
printf '%s  %s\n' '75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597' "$OUT/freeze-before.txt" | sha256sum -c -
cmp "$OUT/freeze-before.txt" "$BACKEND/docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt"
printf '%s  %s\n' '2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224' "$R/venv/lib/python3.12/site-packages/distutils-precedence.pth" | sha256sum -c -
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH AGRISENCE_RUNTIME_ROOT="$R" AGRISENCE_BUILD_TOOLS="$CROOT/build-tools/bin" PATH="$CROOT/build-tools/bin:$PATH" bash "$BACKEND/scripts/f02_b3_2_runtime/runtime.sh" --preflight > "$OUT/runtime-preflight-before.log" 2>&1
grep -Fx 'LOCAL_RUNTIME_PREFLIGHT=PASS; portable deployment and independent approval not established' "$OUT/runtime-preflight-before.log"
python3 "$CP00/cp01_integrity_snapshot.py" --repo "$REPO" --protected "$CP00/cp01_protected_identities.json" --output "$OUT/protected-before.json" --expected-head "$CANDIDATE" --expected-tree "$CANDIDATE_TREE" > "$OUT/protected-before.log" 2>&1

# All application-capable pytest/script children use this suppressed A3 boundary.
RUN_ENV=(env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH -u A3_LANE_PROCESS_DIR -u A3_DB_ASSIGNMENT_ROOT -u A3_POST_STATE_PATH -u A3_TRIPWIRE_PATH -u A3_RUN_ID -u A3_REQUIRE_APP_ATTEST -u A3_REQUIRE_SUPPRESSED_LAUNCH -u A3_LAUNCH_STATE -u A3_CONTROLLED_RESTART -u PYTHONPATH -u PYTHONHOME -u PYTHONSTARTUP -u PYTEST_ADDOPTS -u PYTEST_PLUGINS -u PYTEST_DEBUG -u PYTEST_CURRENT_TEST A3_ROOT="$CROOT" AGRISENCE_RUNTIME_ROOT="$R" A3_TMPDIR=/tmp/a3-tmp HOME="$CROOT/home" XDG_CACHE_HOME="$CROOT/cache" TMPDIR="$CROOT/tmp" YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1)
A3_RUN=("$P" -E -s -S -B "$BACKEND/scripts/f02_b3_2_runtime/parallel_a3/a3_run.py")

# Q1/Q2/Q3 and all 121 controls. Reviewed exception: some negative controls
# deliberately use ordinary startup/direct execution against synthetic stand-ins.
# F03-P6 temporarily appends to the private .pth and must restore its exact bytes.
# Passwordless sudo is a host prerequisite for the two wrong-owner controls.
sudo -n true
"${RUN_ENV[@]}" "$P" -E -s -S -B "$BACKEND/scripts/f02_b3_2_runtime/parallel_a3/a3_controls.py" > "$OUT/controls.log" 2>&1
"$P" -E -s -S -B - "$OUT/control-suite.json" "$OUT/controls-verdict.json" <<'PY'
import json,sys
from pathlib import Path
source,output=map(Path,sys.argv[1:]); data=json.loads(source.read_text())
ok=(data.get('A3_CONTROLS')=='PASS' and data.get('controls')==121 and data.get('passed')==121 and data.get('failed')==0 and data.get('failures')==[] and len(data.get('results',[]))==121 and all(x.get('result')=='PASS' for x in data['results']))
out={'CP01B_A3_CONTROLS':'PASS' if ok else 'FAIL','controls':data.get('controls'),'passed':data.get('passed'),'failed':data.get('failed'),'failures':data.get('failures')}
output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n'); print(json.dumps(out,sort_keys=True)); raise SystemExit(0 if ok else 1)
PY
printf '%s  %s\n' '2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224' "$R/venv/lib/python3.12/site-packages/distutils-precedence.pth" | sha256sum -c -
test ! -e /tmp/agrisence-a3-control-protected && test ! -L /tmp/agrisence-a3-control-protected
for suffix in '' -wal -shm -journal; do test ! -e "$BACKEND/data/agrisense_state.sqlite3$suffix" && test ! -L "$BACKEND/data/agrisense_state.sqlite3$suffix"; done

# A2 functional S4: target 146; disease applicability remains J3/J6 only.
S4_PATHS=(tests_disease/test_parallel_s4_cucumber_hybrid.py tests_disease/test_parallel_s4_f03_inconclusive_partitions.py tests_disease/test_parallel_s4_f03_sentinel_identity.py tests_disease/test_parallel_s4_f04_ancillary_lifecycle.py tests_disease/test_parallel_s4_image_validation.py tests_disease/test_parallel_s4_integration_seams.py tests_disease/test_parallel_s4_lifecycle_cache.py tests_disease/test_parallel_s4_rule5_guidance.py tests_disease/test_parallel_s4_tomato_model.py)
"${RUN_ENV[@]}" "${A3_RUN[@]}" --mode pytest --label focused-s4 -- -q -ra --tb=short -o xfail_strict=true --junitxml="$OUT/focused-s4.xml" "${S4_PATHS[@]}" > "$OUT/focused-s4.log" 2>&1
"$P" -E -s -S -B "$CP00/cp01_verify_wrapped_run.py" --log "$OUT/focused-s4.log" --output "$OUT/focused-s4-verdict.json" --central-root "$CROOT" --label focused-s4 --mode pytest --junit "$OUT/focused-s4.xml" --expected-collected 146 --expected-passed 146 > "$OUT/focused-s4-verdict.log" 2>&1

# Shared workflows: target 74.
WORKFLOW_PATHS=(tests/test_m3_b_multipart_rule5.py tests/test_unified_disease_phase4.py tests/test_m3_c_workflow.py tests/test_unified_workflow_v2.py)
"${RUN_ENV[@]}" "${A3_RUN[@]}" --mode pytest --label focused-workflows -- -q -ra --tb=short -o xfail_strict=true --junitxml="$OUT/focused-workflows.xml" "${WORKFLOW_PATHS[@]}" > "$OUT/focused-workflows.log" 2>&1
"$P" -E -s -S -B "$CP00/cp01_verify_wrapped_run.py" --log "$OUT/focused-workflows.log" --output "$OUT/focused-workflows-verdict.json" --central-root "$CROOT" --label focused-workflows --mode pytest --junit "$OUT/focused-workflows.xml" --expected-collected 74 --expected-passed 74 > "$OUT/focused-workflows-verdict.log" 2>&1

# S1 and S2: targets 265 and 140.
S1_PATHS=(tests/test_f02_b3_2_s1.py tests/test_f02_b3_2_s1_r1.py tests/test_f02_b3_2_s1_r2.py tests/test_f02_b3_2_s1_r3.py tests/test_f02_b3_2_s1_r4.py tests/test_f02_b3_2_s1_r5.py)
"${RUN_ENV[@]}" "${A3_RUN[@]}" --mode pytest --label focused-s1 -- -q -ra --tb=short -o xfail_strict=true --junitxml="$OUT/focused-s1.xml" "${S1_PATHS[@]}" > "$OUT/focused-s1.log" 2>&1
"$P" -E -s -S -B "$CP00/cp01_verify_wrapped_run.py" --log "$OUT/focused-s1.log" --output "$OUT/focused-s1-verdict.json" --central-root "$CROOT" --label focused-s1 --mode pytest --junit "$OUT/focused-s1.xml" --expected-collected 265 --expected-passed 265 > "$OUT/focused-s1-verdict.log" 2>&1
S2_PATHS=(tests/test_f02_b3_2_s2.py tests/test_f02_b3_2_s2_r1.py)
"${RUN_ENV[@]}" "${A3_RUN[@]}" --mode pytest --label focused-s2 -- -q -ra --tb=short -o xfail_strict=true --junitxml="$OUT/focused-s2.xml" "${S2_PATHS[@]}" > "$OUT/focused-s2.log" 2>&1
"$P" -E -s -S -B "$CP00/cp01_verify_wrapped_run.py" --log "$OUT/focused-s2.log" --output "$OUT/focused-s2-verdict.json" --central-root "$CROOT" --label focused-s2 --mode pytest --junit "$OUT/focused-s2.xml" --expected-collected 140 --expected-passed 140 > "$OUT/focused-s2-verdict.log" 2>&1

# Original 49-suite S3 proof cases, never a replacement strict-completion audit.
mapfile -t PROOF_FILES < <("$P" -E -s -S -B -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["proof_files"]))' "$CP01A/s3-proof-handoff.json")
test "${#PROOF_FILES[@]}" = 49
"${RUN_ENV[@]}" "${A3_RUN[@]}" --mode pytest --label s3-proof-cases-not-strict-marker -- -q -ra --tb=short -o xfail_strict=true --junitxml="$OUT/s3-proof-cases.xml" "${PROOF_FILES[@]}" > "$OUT/s3-proof-cases.log" 2>&1
"$P" -E -s -S -B "$CP00/cp01_verify_wrapped_run.py" --log "$OUT/s3-proof-cases.log" --output "$OUT/s3-proof-cases-verdict.json" --central-root "$CROOT" --label s3-proof-cases-not-strict-marker --mode pytest --junit "$OUT/s3-proof-cases.xml" --expected-collected 3795 --expected-passed 3795 > "$OUT/s3-proof-cases-verdict.log" 2>&1
"${RUN_ENV[@]}" "${A3_RUN[@]}" --mode script --label generator-check -- "$BACKEND/scripts/generate_f02_b3_2_partial_matrix.py" --check > "$OUT/generator-check.log" 2>&1
"$P" -E -s -S -B "$CP00/cp01_verify_wrapped_run.py" --log "$OUT/generator-check.log" --output "$OUT/generator-check-verdict.json" --central-root "$CROOT" --label generator-check --mode script > "$OUT/generator-check-verdict.log" 2>&1
python3 "$CP00/cp01_integrity_snapshot.py" --repo "$REPO" --protected "$CP00/cp01_protected_identities.json" --output "$OUT/protected-s3.json" --expected-head "$CANDIDATE" --expected-tree "$CANDIDATE_TREE" > "$OUT/protected-s3.log" 2>&1
cmp "$OUT/protected-before.json" "$OUT/protected-s3.json"
printf '[]\n' > "$OUT/execution-issues.json"
"$P" -E -s -S -B "$CP01A/cp01b_pure_proof_check.py" --backend "$BACKEND" --junit "$OUT/s3-proof-cases.xml" --proof-wrapper-verdict "$OUT/s3-proof-cases-verdict.json" --generator-wrapper-verdict "$OUT/generator-check-verdict.json" --execution-issues-json "$OUT/execution-issues.json" --output "$OUT/original-s3-proof-semantics.json" > "$OUT/original-s3-proof-semantics.log" 2>&1

# One committed full regression. Expected 7804/7803/0/0/1, not a forced total:
# investigate every collection difference and retain legitimate additional tests.
"${RUN_ENV[@]}" "${A3_RUN[@]}" --mode pytest --label central-cp01-full -- -q tests tests_disease -ra --tb=short -o xfail_strict=true --junitxml="$OUT/central-cp01-full.xml" > "$OUT/central-cp01-full.log" 2>&1
"$P" -E -s -S -B "$CP00/cp01_verify_wrapped_run.py" --log "$OUT/central-cp01-full.log" --output "$OUT/central-cp01-full-verdict.json" --central-root "$CROOT" --label central-cp01-full --mode pytest --junit "$OUT/central-cp01-full.xml" --expected-collected 7804 --expected-passed 7803 --expected-failed 0 --expected-errors 0 --expected-skipped 1 --allow-known-ultralytics-skip > "$OUT/central-cp01-full-verdict.log" 2>&1

# Post-execution identity, DB presence, protected bytes and runtime closure.
python3 "$CP00/cp01_integrity_snapshot.py" --repo "$REPO" --protected "$CP00/cp01_protected_identities.json" --output "$OUT/protected-after.json" --expected-head "$CANDIDATE" --expected-tree "$CANDIDATE_TREE" > "$OUT/protected-after.log" 2>&1
cmp "$OUT/protected-before.json" "$OUT/protected-after.json"
test -z "$(git -C "$REPO" status --porcelain=v1 -uall)"
for suffix in '' -wal -shm -journal; do test ! -e "$BACKEND/data/agrisense_state.sqlite3$suffix" && test ! -L "$BACKEND/data/agrisense_state.sqlite3$suffix"; done
test -z "${AGRISENSE_DB_PATH+x}" && test -z "${AGRISENCE_DB_PATH+x}"
"$P" -m pip check > "$OUT/pip-check-after.txt" 2>&1
"$P" -m pip freeze --all > "$OUT/freeze-after.txt"
cmp "$OUT/freeze-before.txt" "$OUT/freeze-after.txt"
printf '%s  %s\n' '2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224' "$R/venv/lib/python3.12/site-packages/distutils-precedence.pth" | sha256sum -c -
# Stop for separate integrated-proof/S4 disposition. Do not invoke the pinned
# strict audit, deploy, migrate, merge, actuate, infer, serve, or enter S5.
