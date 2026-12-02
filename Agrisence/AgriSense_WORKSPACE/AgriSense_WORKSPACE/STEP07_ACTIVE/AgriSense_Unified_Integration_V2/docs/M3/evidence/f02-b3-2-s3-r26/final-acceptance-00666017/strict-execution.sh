#!/usr/bin/env bash
set -Eeuo pipefail
R=/home/user/.cache/agrisense-b32; O="$R/final-acceptance-00666017"; cd /home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
export AGRISENCE_RUNTIME_ROOT="$R" AGRISENCE_BUILD_TOOLS="$R/build-tools/bin" LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64" HOME="$R/home" XDG_CACHE_HOME="$R/xdg-cache" TORCHINDUCTOR_CACHE_DIR="$R/torchinductor" TRITON_CACHE_DIR="$R/triton" TMPDIR="$(mktemp -d /tmp/agrisense-b32-audit-tmp-XXXXXXXX)" PYTHONPATH="$PWD/tests" YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
unset AGRISENCE_DB_PATH PYTEST_PLUGINS
P="$R/venv/bin/python"; export F02_B3_2_AUDIT_ARTIFACT_DIR="$O/strict-artifacts"; mkdir -m 700 "$F02_B3_2_AUDIT_ARTIFACT_DIR"
test "$(cat "$O/preflight-exit.txt")" = PREFLIGHT_EXIT=0; test "$(git rev-parse HEAD)" = 00666017e4126eefae05a613173dc719c4bdea0f; test "$(git rev-parse HEAD^{tree})" = a0bbe6ee4c40880575a607df95807b29179fa652; test -z "$(git status --porcelain=v1 --untracked-files=all)"
for s in '' -wal -shm -journal; do test ! -e "data/agrisense_state.sqlite3$s" && test ! -L "data/agrisense_state.sqlite3$s"; done
echo "STRICT_COMMAND=$P docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py" | tee "$O/strict-command.txt"
set +e
"$P" docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py 2>&1 | tee "$O/strict-console.txt"
status=("${PIPESTATUS[@]}")
set -e
printf 'STRICT_AUDIT_EXIT=%s\nTEE_EXIT=%s\n' "${status[0]}" "${status[1]}" | tee "$O/strict-exits.txt"
"$P" - "$O" <<'PY'
from pathlib import Path
import sys,json,hashlib
O=Path(sys.argv[1]); checks=json.loads((O/'protected-before.json').read_text()); after={}
for p,want in checks.items():
 f=Path(p);assert f.is_file() and not f.is_symlink();got=hashlib.sha256(f.read_bytes()).hexdigest();after[p]=got;assert got==want,p
(O/'strict-protected-after.json').write_text(json.dumps(after,indent=2)+'\n')
print('STRICT_PROTECTED_POSTCHECK=PASS')
PY
for s in '' -wal -shm -journal; do test ! -e "data/agrisense_state.sqlite3$s" && test ! -L "data/agrisense_state.sqlite3$s"; done
printf 'DEFAULT_DB_AND_SIDECARS=ABSENT\n' > "$O/strict-db-postcheck.txt"
test "$(git rev-parse HEAD)" = 00666017e4126eefae05a613173dc719c4bdea0f; test -z "$(git status --porcelain=v1 --untracked-files=all)"
test "${status[0]}" = 0; test "${status[1]}" = 0
grep -Fx 'STRICT_COMPLETION=PASS' "$O/strict-console.txt"; grep -Fx 'G01_G02_GLOBAL_GATE=PASS' "$O/strict-console.txt"; grep -Fx 'PROOF_COLLECTION_AND_STATUS=PASS' "$O/strict-console.txt"; grep -Fx 'PACKAGE_A_NUMERICAL_CLOSURE=PASS_FINITE_BOUND' "$O/strict-console.txt"; grep -Fx 'ACTUAL_CHILD_PROCESS_DATABASE_ISOLATION=PASS' "$O/strict-console.txt"; if grep -q '^UNESTABLISHED=' "$O/strict-console.txt"; then echo UNRESOLVED_OBLIGATIONS_PRESENT; exit 1; fi
"$P" - "$O" <<'PY'
from pathlib import Path
import sys,xml.etree.ElementTree as ET,json
O=Path(sys.argv[1]);path=O/'strict-artifacts/strict-audit-00666017e412-proof.xml';root=ET.parse(path).getroot();cases=list(root.iter('testcase'));failed=sum(c.find('failure') is not None for c in cases);errors=sum(c.find('error') is not None for c in cases);skipped=sum(c.find('skipped') is not None for c in cases);print('STRICT_CASES=',len(cases),'FAILED=',failed,'ERRORS=',errors,'SKIPPED=',skipped);assert not (failed or errors or skipped);(O/'strict-counts.json').write_text(json.dumps({'collected':len(cases),'passed':len(cases)-failed-errors-skipped,'failed':failed,'errors':errors,'skipped':skipped},indent=2)+'\n')
PY
echo STRICT_ENCLOSING_CHECKS=PASS
