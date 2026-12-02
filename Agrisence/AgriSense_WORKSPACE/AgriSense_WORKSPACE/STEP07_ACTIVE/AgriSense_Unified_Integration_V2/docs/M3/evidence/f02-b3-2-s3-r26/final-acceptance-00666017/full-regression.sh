#!/usr/bin/env bash
set -Eeuo pipefail
R=/home/user/.cache/agrisense-b32; O="$R/final-acceptance-00666017"; cd /home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
export AGRISENCE_RUNTIME_ROOT="$R" AGRISENCE_BUILD_TOOLS="$R/build-tools/bin" LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64" HOME="$R/home" XDG_CACHE_HOME="$R/xdg-cache" TORCHINDUCTOR_CACHE_DIR="$R/torchinductor" TRITON_CACHE_DIR="$R/triton" TMPDIR="$(mktemp -d /tmp/agrisense-b32-audit-tmp-XXXXXXXX)" PYTHONPATH="$PWD/tests" YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
unset AGRISENCE_DB_PATH PYTEST_PLUGINS F02_B3_2_AUDIT_ARTIFACT_DIR
P="$R/venv/bin/python"; test "$(cat "$O/strict-enclosing-exit.txt")" = STRICT_ENCLOSING_EXIT=0; grep -Fx 'STRICT_COMPLETION=PASS' "$O/strict-console.txt"; grep -Fx 'G01_G02_GLOBAL_GATE=PASS' "$O/strict-console.txt"; test "$(git rev-parse HEAD)" = 00666017e4126eefae05a613173dc719c4bdea0f; test "$(git rev-parse HEAD^{tree})" = a0bbe6ee4c40880575a607df95807b29179fa652; test -z "$(git status --porcelain=v1 --untracked-files=all)"
test "$(sha256sum "$R/python312/bin/python3.12" | cut -d' ' -f1)" = 22e49f7b3820887d0a008e9264776c184338fc66beb863a4a8c595466a452aed; test "$(sha256sum "$R/deps/lib64/libcrypto.so.3" | cut -d' ' -f1)" = c28cb0cda6020e407f2683a2a8cf637ec40575f15f39d4281ef155a516b19b2b; "$P" -m pip freeze --all > "$O/full-freeze-before.txt"; test "$(sha256sum "$O/full-freeze-before.txt" | cut -d' ' -f1)" = 75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
for s in '' -wal -shm -journal; do test ! -e "data/agrisense_state.sqlite3$s" && test ! -L "data/agrisense_state.sqlite3$s"; done
sha256sum -c docs/M3/evidence/cp06-1/scientific-artifacts.sha256 > "$O/scientific-before-regression.txt"
sha256sum -c "$O/extended-protected-before-regression.txt" > "$O/extended-protected-check-before.txt"
printf 'FULL_COMMAND=%s\n' "$P scripts/f02_b3_2_runtime/isolated_pytest.py -q tests tests_disease -ra --tb=short --junitxml=$O/full-regression.xml" | tee "$O/full-command.txt"
set +e
"$P" scripts/f02_b3_2_runtime/isolated_pytest.py -q tests tests_disease -ra --tb=short --junitxml="$O/full-regression.xml" 2>&1 | tee "$O/full-console.txt"
status=("${PIPESTATUS[@]}")
set -e
printf 'ISOLATED_WRAPPER_EXIT=%s\nTEE_EXIT=%s\n' "${status[0]}" "${status[1]}" | tee "$O/full-exits.txt"
sha256sum -c docs/M3/evidence/cp06-1/scientific-artifacts.sha256 > "$O/scientific-after-regression.txt"
sha256sum -c "$O/extended-protected-before-regression.txt" > "$O/extended-protected-check-after.txt"
"$P" - "$O" <<'PY'
from pathlib import Path
import sys,json,hashlib
O=Path(sys.argv[1]);expected=json.loads((O/'protected-before.json').read_text());after={}
for path,h in expected.items():
 p=Path(path);assert p.is_file() and not p.is_symlink();v=hashlib.sha256(p.read_bytes()).hexdigest();assert v==h,path;after[path]=v
(O/'full-protected-after.json').write_text(json.dumps(after,indent=2)+'\n')
d=json.loads(Path('config/core_component_registry.json').read_text());before=json.loads((O/'registry-components-before-regression.json').read_text());r=[]
for rule,cs in d['components'].items():
 for name,e in cs.items():
  if e.get('artifact') and e.get('artifact_sha256'):
   p=Path(e['artifact']);assert hashlib.sha256(p.read_bytes()).hexdigest()==e['artifact_sha256'];r.append([rule,name,e['artifact_sha256']])
afterreg={'active':d['active'],'previous_active':d['previous_active'],'components':r};assert afterreg==before;(O/'registry-components-after-regression.json').write_text(json.dumps(afterreg,indent=2)+'\n')
print('FULL_PROTECTED_POSTCHECK=PASS')
PY
for s in '' -wal -shm -journal; do test ! -e "data/agrisense_state.sqlite3$s" && test ! -L "data/agrisense_state.sqlite3$s"; done
printf 'DEFAULT_DB_AND_SIDECARS=ABSENT\n' > "$O/full-db-postcheck.txt"
"$P" -m pip freeze --all > "$O/full-freeze-after.txt"; cmp "$O/full-freeze-before.txt" "$O/full-freeze-after.txt"
test "$(git rev-parse HEAD)" = 00666017e4126eefae05a613173dc719c4bdea0f; test "$(git rev-parse HEAD^{tree})" = a0bbe6ee4c40880575a607df95807b29179fa652; test -z "$(git status --porcelain=v1 --untracked-files=all)"
"$P" - "$O" <<'PY'
from pathlib import Path
import sys,xml.etree.ElementTree as ET,json
O=Path(sys.argv[1]);r=ET.parse(O/'full-regression.xml').getroot();cases=list(r.iter('testcase'));fail=sum(c.find('failure') is not None for c in cases);err=sum(c.find('error') is not None for c in cases);skip=[{'classname':c.get('classname'),'name':c.get('name'),'message':c.find('skipped').get('message'),'detail':(c.find('skipped').text or '').strip()} for c in cases if c.find('skipped') is not None];data={'collected':len(cases),'passed':len(cases)-fail-err-len(skip),'failed':fail,'errors':err,'skipped':len(skip),'skip_reasons':skip};(O/'full-counts.json').write_text(json.dumps(data,indent=2)+'\n');print('FULL_RESULT=',json.dumps(data));assert fail==0 and err==0
PY
test "${status[0]}" = 0; test "${status[1]}" = 0; grep -Fx 'ISOLATION_CHILD_STATUS=PASS' "$O/full-console.txt"
echo FULL_ENCLOSING_CHECKS=PASS
