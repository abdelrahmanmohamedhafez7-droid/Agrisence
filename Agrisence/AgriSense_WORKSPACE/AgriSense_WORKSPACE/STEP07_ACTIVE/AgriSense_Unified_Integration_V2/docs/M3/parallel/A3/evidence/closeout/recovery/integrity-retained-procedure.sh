#!/usr/bin/env bash
# A3 protected-integrity snapshot (reconstructed 2026-12-01 to the recorded R1 format).
# Read only. $1 = output file.
set -uo pipefail
OUT=${1:?output path}
B=/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
cd "$B" || exit 1
{
echo "snapshot_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "backend_root=$B"
echo "git_head=$(git rev-parse HEAD)"
echo "git_tree=$(git rev-parse HEAD^{tree})"
echo
echo "== 1. 26 protected scientific artifacts (recorded manifest) =="
sha256sum -c docs/M3/evidence/cp06-1/scientific-artifacts.sha256 2>&1 | tail -n 30
echo "scientific_manifest_exit=$?"
echo "recorded_digest_of_manifest=$(sha256sum docs/M3/evidence/cp06-1/scientific-artifacts.sha256 | cut -d' ' -f1)"
echo
echo "== 2. six registered core component identities =="
python3 - <<'PYX'
import hashlib, json, pathlib
reg = json.loads(pathlib.Path('component_registry.json').read_text())
def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
print('previous_active:', json.dumps(reg.get('previous_active'), sort_keys=True))
for name, version in sorted(reg['active'].items()):
    entry = reg['components'][name][version]
    path = entry.get('artifact')
    declared = entry.get('artifact_sha256')
    actual = sha(path) if path and pathlib.Path(path).exists() else None
    print(f"{name} {version} {path}\n  declared={declared}\n  actual  ={actual}\n  match={actual == declared}")
print('core_component_registry_sha256= ' + sha('component_registry.json'))
print('model_registry_sha256= ' + sha('model_registry.json'))
PYX
echo
echo "== 3. frozen V3/V4 and core plans =="
sha256sum docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md
echo
echo "== 4. requirements, constraints and package freezes =="
sha256sum requirements.txt requirements-unified.txt requirements-contract-tests.txt \
          docs/M3/evidence/cp06-2/pip-freeze-before.txt \
          docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt
echo
echo "== 5. shared runtime scripts (git blob identities) =="
for f in runtime.sh build-native.sh build-python.sh build-gl.sh; do echo "$(git hash-object scripts/f02_b3_2_runtime/$f)  $f"; done
echo "worktree_sha256_of_scripts:"
sha256sum scripts/f02_b3_2_runtime/*.sh
echo
echo "== 6. owner inventory / Rule2 / full backend tree =="
sha256sum docs/M3/OWNER_HARDWARE_INVENTORY_V1.json 2>/dev/null
find components/team_rule2 examples -name '*.json' 2>/dev/null | sort
echo "tracked_file_count=$(git ls-files | wc -l)"
echo "worktree_status:"; git status --porcelain | head -n 20
echo
echo "== 7. application default database and sidecars =="
for s in '' -wal -shm -journal; do
  p="data/agrisense_state.sqlite3$s"
  [ -e "$p" ] || [ -L "$p" ] && echo "PRESENT $p" || echo "ABSENT $p"
done
echo
echo "== 8. protected external destinations =="
for d in /home/user/.cache/agrisence-b32 /home/user/.cache/agrisence-f02 /home/user/.cache/agrisence-a2 \
         /home/user/.cache/agrisence-cp05 /home/user/.agrisence-a2 /tmp/agrisence-a2 /tmp/agrisence-a2-cp02; do
  [ -e "$d" ] && echo "PRESENT $d" || echo "ABSENT $d"
done
echo
echo "== 9. installed package freeze (live runtime) =="
PY=/home/user/agrisence-a3/runtime/venv/bin/python
if [ -x "$PY" ]; then
  "$PY" -m pip freeze --all > /tmp/a3-freeze-snapshot.txt 2>/dev/null
  echo "live_freeze_sha256=$(sha256sum /tmp/a3-freeze-snapshot.txt | cut -d' ' -f1)"
  echo "live_freeze_entries=$(wc -l < /tmp/a3-freeze-snapshot.txt)"
  cmp -s /tmp/a3-freeze-snapshot.txt docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt \
    && echo "FREEZE_IDENTICAL=YES" || echo "FREEZE_IDENTICAL=NO"
  "$PY" -m pip check >/dev/null 2>&1; echo "pip_check_exit=$?"
else
  echo "RUNTIME_ABSENT"
fi
} > "$OUT" 2>&1
echo "integrity written: $OUT"
