#!/usr/bin/env bash
# A3 protected-integrity snapshot. Read-only: computes digests, changes nothing.
set -uo pipefail
B="/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
A3=/home/user/agrisence-a3
OUT="$1"
cd "$B"
{
echo "snapshot_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "backend_root=$B"
echo "git_head=$(git -C /home/user/Agrisence rev-parse HEAD)"
echo "git_tree=$(git -C /home/user/Agrisence rev-parse HEAD^{tree})"
echo ""
echo "== 1. 26 protected scientific artifacts (recorded manifest) =="
sha256sum -c docs/M3/evidence/cp06-1/scientific-artifacts.sha256 2>&1
echo "scientific_manifest_exit=$?"
echo "recorded_digest_of_manifest=$(sha256sum docs/M3/evidence/cp06-1/scientific-artifacts.sha256 | cut -d' ' -f1)"
echo ""
echo "== 2. six registered core component identities =="
python3 - <<'PY'
import hashlib, json, pathlib
root = pathlib.Path('.')
reg = json.loads((root/'component_registry.json').read_text())
for name, ver in reg['active'].items():
    entry = reg['components'][name][ver]
    art = entry.get('artifact')
    p = root/art
    actual = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
    declared = entry.get('artifact_sha256')
    print(f"active {name} {ver} {art}\n  declared={declared}\n  actual  ={actual}\n  match={declared==actual}")
print("previous_active:", json.dumps(reg.get('previous_active'), sort_keys=True))
print("core_component_registry_sha256=", hashlib.sha256((root/'config'/'core_component_registry.json').read_bytes()).hexdigest())
print("component_registry_sha256=", hashlib.sha256((root/'component_registry.json').read_bytes()).hexdigest())
print("model_registry_sha256=", hashlib.sha256((root/'model_registry.json').read_bytes()).hexdigest())
PY
echo ""
echo "== 3. frozen V3/V4 and core plans =="
sha256sum docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md
echo ""
echo "== 4. requirements, constraints and package freezes =="
sha256sum requirements.txt requirements-unified.txt requirements-contract-tests.txt \
  docs/M3/evidence/cp06-2/pip-freeze-before.txt docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt
echo ""
echo "== 5. shared runtime scripts (git blob identities) =="
for f in runtime.sh build-native.sh build-python.sh build-gl.sh; do
  echo "$(git -C /home/user/Agrisence rev-parse HEAD:Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/scripts/f02_b3_2_runtime/$f)  $f"
done
echo "worktree_sha256_of_scripts:"
sha256sum scripts/f02_b3_2_runtime/*.sh
echo ""
echo "== 6. owner inventory / Rule2 / RT01 / full backend tree =="
ls docs/M3/ | grep -iE "owner|inventory" | head -n 10
sha256sum docs/M3/OWNER_HARDWARE_INVENTORY_V1.json 2>/dev/null || echo "OWNER_HARDWARE_INVENTORY_V1.json: absent"
find . -name "*.json" -path "*rule2*" | head -n 5
echo "tracked_file_count=$(git -C /home/user/Agrisence ls-files | wc -l)"
echo "worktree_status:"; git -C /home/user/Agrisence status --porcelain | head -n 20
echo ""
echo "== 7. application default database and sidecars =="
for p in data/agrisense_state.sqlite3 data/agrisense_state.sqlite3-wal data/agrisense_state.sqlite3-shm data/agrisense_state.sqlite3-journal; do
  if [ -e "$p" ]; then echo "PRESENT $p $(stat -c '%s %i' "$p")"; else echo "ABSENT $p"; fi
done
echo ""
echo "== 8. protected external destinations =="
for p in /home/user/.cache/agrisence-b32 /home/user/.cache/agrisence-f02 /home/user/.cache/agrisence-a2 /home/user/.cache/agrisence-cp05 /home/user/.agrisence-a2 /tmp/agrisence-a2 /tmp/agrisence-a2-cp02; do
  [ -e "$p" ] && echo "PRESENT $p" || echo "ABSENT $p"
done
echo ""
echo "== 9. runtime package freeze and pip check =="
/home/user/agrisence-a3/runtime/venv/bin/python -m pip freeze --all > /tmp/a3-integrity-freeze.txt 2>/dev/null
sha256sum /tmp/a3-integrity-freeze.txt
cmp /tmp/a3-integrity-freeze.txt docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt && echo "FREEZE_IDENTICAL=YES" || echo "FREEZE_IDENTICAL=NO"
LD_LIBRARY_PATH=/home/user/agrisence-a3/runtime/deps/lib:/home/user/agrisence-a3/runtime/deps/lib64 \
  /home/user/agrisence-a3/runtime/venv/bin/python -m pip check 2>&1
echo "pip_check_exit=$?"
echo ""
echo "== 10. repository working tree hash (tracked + untracked) =="
git -C /home/user/Agrisence ls-files -z | sort -z | xargs -0 -r sha256sum 2>/dev/null | sha256sum
git -C /home/user/Agrisence ls-files --others --exclude-standard -z | sort -z | xargs -0 -r sha256sum 2>/dev/null | sha256sum
} > "$OUT" 2>&1
