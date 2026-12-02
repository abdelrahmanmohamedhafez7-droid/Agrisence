#!/usr/bin/env bash
set -Eeuo pipefail
R=/home/user/.cache/agrisense-b32
O="$R/final-rule3-7eba346"
BACKEND=/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
cd "$BACKEND"
export AGRISENCE_RUNTIME_ROOT="$R" AGRISENCE_BUILD_TOOLS="$R/build-tools/bin" LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64" HOME="$R/home" XDG_CACHE_HOME="$R/xdg-cache" TORCHINDUCTOR_CACHE_DIR="$R/torchinductor" TRITON_CACHE_DIR="$R/triton" TMPDIR="$(mktemp -d /tmp/agrisense-b32-audit-tmp-XXXXXXXX)" PYTHONPATH="$PWD/tests" YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
unset AGRISENCE_DB_PATH PYTEST_PLUGINS
P="$R/venv/bin/python"
echo "CANDIDATE=$(git rev-parse HEAD) TREE=$(git rev-parse HEAD^{tree}) BRANCH=$(git branch --show-current)"
test "$(git rev-parse HEAD)" = 7eba346a09ae543e9de106ca999dc6b6fc657444
test "$(git rev-parse HEAD^{tree})" = 9c0758a702e41a86f4a6123104a60f9328b35ce7
test "$(git branch --show-current)" = arena/39adb68d-agrisence
test -z "$(git status --porcelain=v1 --untracked-files=all)"
test "$(readlink -f "$P")" = "$R/python312/bin/python3.12"
test "$(sha256sum "$R/python312/bin/python3.12" | cut -d' ' -f1)" = 22e49f7b3820887d0a008e9264776c184338fc66beb863a4a8c595466a452aed
test "$(sha256sum "$R/deps/lib64/libcrypto.so.3" | cut -d' ' -f1)" = c28cb0cda6020e407f2683a2a8cf637ec40575f15f39d4281ef155a516b19b2b
for s in '' -wal -shm -journal; do test ! -e "data/agrisense_state.sqlite3$s" && test ! -L "data/agrisense_state.sqlite3$s"; done
"$P" -m pip freeze --all > "$O/freeze.txt"
test "$(wc -l < "$O/freeze.txt")" = 123
test "$(sha256sum "$O/freeze.txt" | cut -d' ' -f1)" = 75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
"$P" -m pip check | tee "$O/pip-check.txt"
bash scripts/f02_b3_2_runtime/runtime.sh --preflight > "$O/runtime-preflight.txt" 2>&1
echo RUNTIME_PREFLIGHT=PASS
"$P" scripts/generate_f02_b3_2_partial_matrix.py --check > "$O/generator-preflight.txt" 2>&1
echo GENERATOR_PREFLIGHT=PASS
sha256sum config/f02_b3_2_feature_contracts.json docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-{independent-source-inventory,global-condition-manifest}.json docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py > "$O/artifact-identities.txt"
git diff --name-status fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd HEAD > "$O/aggregate-paths.txt"
git diff --name-status f9c806c96b49f3e0f0d782c438e6d3deddd2f4e9 HEAD > "$O/authorized-candidate-paths.txt"
git diff f9c806c96b49f3e0f0d782c438e6d3deddd2f4e9 HEAD -- docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-independent-source-inventory.json docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-global-condition-manifest.json docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py > "$O/approval-field-diff.patch"
"$P" - "$O" <<'PY'
import ast,hashlib,json,sys
from pathlib import Path
O=Path(sys.argv[1]);root=Path.cwd();ip=root/'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-independent-source-inventory.json';d=json.loads(ip.read_text());p=json.loads((root/'docs/M3/evidence/f02-b3-2-s3-r26/final-inventory-identity-proposal.json').read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
for path,h in d['source_files'].items():
 f=root/path;assert not f.is_symlink() and f.is_file() and sha(f.read_bytes())==h,path
assert d['source_files']==p['source_identity_manifest']
for path,h in p['protected_source_sha256'].items():
 f=root/path;assert not f.is_symlink() and f.is_file() and sha(f.read_bytes())==h,path
(O/'protected-before.json').write_text(json.dumps(p['protected_source_sha256'],indent=2)+'\n')
a=ast.parse((root/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py').read_text());vals={}
for n in a.body:
 if isinstance(n,ast.Assign):
  for t in n.targets:
   if isinstance(t,ast.Name) and t.id in ('PROOF_MANIFEST','G01_PROOF_GROUPS','G02_PROOF_GROUPS'):
    vals[t.id]=ast.literal_eval(n.value)
assert {k:list(v) for k,v in vals['PROOF_MANIFEST'].items()}==p['required_collected_proof_manifest']
assert json.loads(json.dumps(vals['G01_PROOF_GROUPS']))==p['mandatory_proof_groups']['G01']
assert json.loads(json.dumps(vals['G02_PROOF_GROUPS']))==p['mandatory_proof_groups']['G02']
paths=(O/'aggregate-paths.txt').read_text().splitlines();prefix='Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/'
assert all(line.split('\t')[-1].startswith(prefix) for line in paths)
assert not any(any(token in line.lower() for token in ('f02-b3-2-s4','f02-b3-2-s5','f02_b3_2_s4','f02_b3_2_s5')) for line in paths)
recent=(O/'authorized-candidate-paths.txt').read_text().splitlines(); delta=__import__('subprocess').check_output(['git','diff','--name-only','dca761534b8637a8406799a5fc289d8b544e30d9','HEAD'],text=True).splitlines(); assert delta==[prefix+'tests/test_m3_b_rule3_end_to_end.py'],delta; assert 'tests/test_m3_b_rule3_end_to_end.py' not in d['source_files'] and 'test_m3_b_rule3_end_to_end' not in vals['PROOF_MANIFEST']
print('SOURCE_IDENTITIES=PASS count=',len(d['source_files']));print('PROTECTED_IDENTITIES=PASS count=',len(p['protected_source_sha256']));print('PROOF_MANIFEST_AND_GROUPS=PASS suites=',len(vals['PROOF_MANIFEST']));print('AGGREGATE_PATH_OWNERSHIP=PASS paths=',len(paths),'authorized_changes=',len(recent))
PY
"$P" scripts/f02_b3_2_runtime/isolated_pytest.py -q tests/test_f02_b3_2_s3_r25_global_inventory.py::test_guard_callsite_inventory_matches_independent_source_transcription tests/test_f02_b3_2_s3_r25_global_inventory.py::test_condition_source_callsite_and_proof_references_resolve tests/test_f02_b3_2_s3_r25_global_inventory.py::test_g01_g02_global_gate_is_conditional_and_accepts_complete_inputs tests/test_f02_b3_2_s3_r25_global_inventory.py::test_g01_g02_global_gate_rejects_identity_and_source_inventory_mutations tests/test_f02_b3_2_s3_r25_global_inventory.py::test_g01_g02_global_gate_requires_child_and_generator_prerequisites --tb=short --junitxml="$O/candidate-controls.xml" > "$O/candidate-controls.txt" 2>&1
echo CANDIDATE_CONTROLS=PASS
"$P" - "$O" <<'PY'
import runpy,sys,json
from pathlib import Path
a=runpy.run_path('docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py');Path(sys.argv[1]+'/proof-files.json').write_text(json.dumps(list(a['PROOF_TESTS']+a['EXTRA_PROOF_TESTS']),indent=2)+'\n')
PY
mapfile -t PROOF_FILES < <("$P" -c 'import json,sys;print("\n".join(json.load(open(sys.argv[1]))))' "$O/proof-files.json")
"$P" scripts/f02_b3_2_runtime/isolated_pytest.py --collect-only -q -o xfail_strict=true "${PROOF_FILES[@]}" > "$O/proof-collection.txt" 2>&1
"$P" - "$O" <<'PY'
import runpy,hashlib,collections,json,sys
from pathlib import Path
O=Path(sys.argv[1]);a=runpy.run_path('docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py');seen=collections.defaultdict(list)
for line in (O/'proof-collection.txt').read_text().splitlines():
 if line.startswith('tests/') and '::' in line:
  parts=line.split('::');suite=Path(parts[0]).stem;seen[suite].append(parts[-1])
issues=[];out={}
for suite,(count,digest) in a['PROOF_MANIFEST'].items():
 names=sorted(seen.get(suite,[]));actual=hashlib.sha256(('\n'.join(names)+'\n').encode()).hexdigest();out[suite]={'count':len(names),'sha256':actual};
 if len(names)!=count or actual!=digest:issues.append(f'{suite}: expected {count} {digest} actual {len(names)} {actual}')
for suite in set(seen)-set(a['PROOF_MANIFEST']):issues.append('unexpected suite '+suite)
(O/'collected-identities.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
print('COLLECTED=',sum(len(x) for x in seen.values()),'SUITES=',len(seen));print('\n'.join(issues) if issues else 'COLLECTED_PROOF_IDENTITIES=PASS')
if issues:raise SystemExit(1)
PY
for s in '' -wal -shm -journal; do test ! -e "data/agrisense_state.sqlite3$s" && test ! -L "data/agrisense_state.sqlite3$s"; done
test -z "$(git status --porcelain=v1 --untracked-files=all)"
echo PREFLIGHT_COMPLETE=PASS
