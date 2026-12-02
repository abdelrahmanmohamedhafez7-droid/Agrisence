#!/usr/bin/env bash
set -uo pipefail
cd /home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2 || exit 90
R=/home/user/.cache/agrisense-b32
O="$PWD/docs/M3/evidence/f02-b3-2-s3-r26/evidence-only-e65024224d-rerun"
N="$PWD/docs/M3/evidence/f02-b3-2-s3-r26/current-verification-node-list.txt"
P="$R/venv/bin/python"
exec > >(tee "$O/command-console.txt") 2>&1
trap 'rc=$?; printf "ENCLOSING_PROCESS_EXIT=%s\n" "$rc" | tee "$O/enclosing-exit.txt"' EXIT
set -x
export AGRISENCE_BUILD_TOOLS="$R/build-tools/bin" AGRISENCE_RUNTIME_ROOT="$R" LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64" HOME="$R/home" XDG_CACHE_HOME="$R/xdg-cache" TORCHINDUCTOR_CACHE_DIR="$R/torchinductor" TRITON_CACHE_DIR="$R/triton"
export TMPDIR="$(mktemp -d /tmp/agrisense-b32-audit-tmp-XXXXXXXX)" PYTHONPATH="$PWD/tests" YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
unset AGRISENCE_DB_PATH PYTEST_PLUGINS
printf 'EXECUTED_CANDIDATE=%s\nEXECUTED_TREE=%s\nTMPDIR=%s\n' "$(git rev-parse HEAD)" "$(git rev-parse 'HEAD^{tree}')" "$TMPDIR"
test "$(git rev-parse HEAD)" = e65024224dfed46c129b3d499fe94fbb2aaa454c || exit 91
[ "$(sha256sum "$(readlink -f "$P")" | cut -d' ' -f1)" = 22e49f7b3820887d0a008e9264776c184338fc66beb863a4a8c595466a452aed ] || exit 92
[ "$(sha256sum "$N" | cut -d' ' -f1)" = f3f22b3e9deadba00654414bd6c2fdb61a469030082ab41c10fa78076ae26313 ] || exit 93
"$P" scripts/generate_f02_b3_2_partial_matrix.py --check 2>&1 | tee "$O/generator.txt"
PIPE_RESULT=("${PIPESTATUS[@]}"); GEN=${PIPE_RESULT[0]}; GEN_TEE=${PIPE_RESULT[1]}
printf 'GENERATOR_EXIT=%s\nGENERATOR_TEE_EXIT=%s\n' "$GEN" "$GEN_TEE" | tee "$O/generator-exits.txt"
if [ "$GEN" -ne 0 ] || [ "$GEN_TEE" -ne 0 ]; then exit 94; fi
mapfile -t NODES < "$N"
printf 'SELECTOR_COUNT=%s\n' "${#NODES[@]}"
"$P" scripts/f02_b3_2_runtime/isolated_pytest.py -q -o xfail_strict=true "${NODES[@]}" --tb=short --junitxml="$O/proof.xml" 2>&1 | tee "$O/proof.txt"
PIPE_RESULT=("${PIPESTATUS[@]}"); WRAPPER=${PIPE_RESULT[0]}; PROOF_TEE=${PIPE_RESULT[1]}
printf 'WRAPPER_EXIT=%s\nTEE_EXIT=%s\n' "$WRAPPER" "$PROOF_TEE" | tee "$O/proof-exits.txt"
if [ "$WRAPPER" -eq 125 ]; then echo 'PYTEST_EXIT=UNKNOWN_WRAPPER_ISOLATION_FAILURE' | tee -a "$O/proof-exits.txt"; else printf 'PYTEST_EXIT=%s (wrapper propagates child exit except isolation failure)\n' "$WRAPPER" | tee -a "$O/proof-exits.txt"; fi
python3 "$O/check-results.py" "$N" "$O/proof.xml" "$O/proof.txt" "$O/precheck-static.txt" "$O"; RESULT=$?
printf 'POSTCHECK_EXIT=%s\n' "$RESULT" | tee "$O/postcheck-exit.txt"
if [ "$WRAPPER" -ne 0 ] || [ "$PROOF_TEE" -ne 0 ] || [ "$RESULT" -ne 0 ]; then exit 1; fi
exit 0
