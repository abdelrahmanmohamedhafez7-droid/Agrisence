#!/bin/bash
# A7-CP01: authoritative runner for the isolated secure-transport feasibility
# controls.
#
# NON-PRODUCTION. The runner:
#   1. resolves the private toolchain and rebuilds the broker-side adapter from
#      the committed source into the private run root,
#   2. enters a private network namespace (loopback only) so that no test broker
#      can ever be reached from outside the sandbox,
#   3. executes the control suite against that committed candidate,
#   4. captures literal commands, versions, exit codes, broker/receiver/wire
#      journals, listener isolation, process cleanup and integrity checks,
#   5. copies a sanitized evidence subset into the tracked A7 evidence directory
#      (authoritative mode only).
#
# Usage:
#   run_a7_cp01.sh --dev            # development run, evidence stays in the run root
#   run_a7_cp01.sh --authoritative  # authoritative run against a committed candidate
#
# Required environment:
#   A7_TOOLCHAIN_ROOT  private toolchain root created by provision_environment.sh
# Optional:
#   A7_RUN_ROOT        private run root (default: mktemp -d /tmp/a7cp01-run.XXXXXX)
#   A7_PORT_BASE       first loopback port to use (default 18840)
set -uo pipefail

MODE="${1:---dev}"
case "$MODE" in
	--dev|--authoritative) ;;
	*) echo "usage: $0 [--dev|--authoritative]" >&2; exit 64 ;;
esac

# Until the full control set and evidence gates are implemented, do not allow
# an incomplete development suite to be presented as authoritative evidence.
if [ "$MODE" = "--authoritative" ]; then
    echo "Authoritative execution is disabled: A7-CP01 controls and evidence gates are incomplete." >&2
    exit 69
fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
A7_ROOT="$(cd "$HERE/.." && pwd)"
BACKEND_ROOT="$(cd "$A7_ROOT/../../../.." && pwd)"
REPO_ROOT="$(git -C "$BACKEND_ROOT" rev-parse --show-toplevel)"
TOOLCHAIN_ROOT="${A7_TOOLCHAIN_ROOT:-$(cat /tmp/a7cp01_root_path 2>/dev/null || true)}"
[ -n "$TOOLCHAIN_ROOT" ] || { echo "A7_TOOLCHAIN_ROOT is not set and /tmp/a7cp01_root_path is absent" >&2; exit 65; }
# Never canonicalise an untrusted alias or chmod/mkdir a supplied root.
# Validation occurs before creating any run artifacts; only a fresh empty,
# executor-owned, mode-0700 direct child of /tmp is accepted.
python3 "$HERE/a7h/private_root.py" toolchain "$TOOLCHAIN_ROOT" || exit 65
RUN_ROOT="${A7_RUN_ROOT:-$(mktemp -d /tmp/a7cp01-run.XXXXXXXX)}"
python3 "$HERE/a7h/private_root.py" run "$RUN_ROOT" || exit 65
PORT_BASE="${A7_PORT_BASE:-18840}"
EVIDENCE_DIR="$A7_ROOT/evidence"

mkdir -p "$RUN_ROOT/logs" "$RUN_ROOT/isolation" "$RUN_ROOT/plugin" "$RUN_ROOT/evidence_preview"

RUNNER_LOG="$RUN_ROOT/logs/00_runner.log"
: > "$RUNNER_LOG"
log() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" | tee -a "$RUNNER_LOG"; }
run() { log "CMD: $*"; "$@"; local rc=$?; log "EXIT=$rc"; return $rc; }

log "A7-CP01 runner mode=$MODE"
log "repo_root=$REPO_ROOT"
log "backend_root=$BACKEND_ROOT"
log "a7_root=$A7_ROOT"
log "toolchain_root=$TOOLCHAIN_ROOT"
log "run_root=$RUN_ROOT"
log "port_base=$PORT_BASE"

# ---------------------------------------------------------------------------
# 1. toolchain + adapter rebuild from committed source
# ---------------------------------------------------------------------------
MOSQ_PREFIX="$TOOLCHAIN_ROOT/toolchain/mosquitto"
OSSL_PREFIX="$TOOLCHAIN_ROOT/toolchain/openssl"
MOSQ_SRC="$TOOLCHAIN_ROOT/src/mosquitto-2.0.23"
PYLIB="$TOOLCHAIN_ROOT/pylib"
PLUGIN_SO="$RUN_ROOT/plugin/a7_identity_forward.so"

for required in "$MOSQ_PREFIX/sbin/mosquitto" "$OSSL_PREFIX/bin/openssl" "$MOSQ_SRC/include/mosquitto_plugin.h" "$PYLIB/paho"; do
	[ -e "$required" ] || { log "MISSING toolchain artifact: $required"; exit 66; }
done

log "rebuilding broker-side adapter from committed source"
BUILD_LOG="$RUN_ROOT/logs/01_plugin_build.log"
if "$HERE/plugin/build_plugin.sh" "$MOSQ_SRC" "$PLUGIN_SO" >"$BUILD_LOG" 2>&1; then
	BUILD_EXIT=0
else
	BUILD_EXIT=$?
fi
log "plugin build exit=$BUILD_EXIT"
cat "$BUILD_LOG" >> "$RUNNER_LOG"
[ "$BUILD_EXIT" -eq 0 ] || { log "adapter build failed"; exit 67; }
PLUGIN_SHA256="$(sha256sum "$PLUGIN_SO" | cut -d' ' -f1)"
log "plugin_sha256=$PLUGIN_SHA256"

# ---------------------------------------------------------------------------
# 2. pre-run integrity capture (outside the namespace)
# ---------------------------------------------------------------------------
capture_integrity() {
	local out="$1"
	{
		echo "{"
		printf '  "captured_utc": "%s",\n' "$(date -u +%FT%TZ)"
		printf '  "git_version": "%s",\n' "$(git --version)"
		printf '  "branch": "%s",\n' "$(git -C "$REPO_ROOT" rev-parse --abbrev-ref HEAD)"
		printf '  "head": "%s",\n' "$(git -C "$REPO_ROOT" rev-parse HEAD)"
		printf '  "head_tree": "%s",\n' "$(git -C "$REPO_ROOT" rev-parse 'HEAD^{tree}')"
		printf '  "status_porcelain": %s,\n' "$(git -C "$REPO_ROOT" status --porcelain=v1 --untracked-files=all | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().splitlines()))')"
		printf '  "tracked_diff_names": %s,\n' "$(git -C "$REPO_ROOT" diff --name-only HEAD | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().splitlines()))')"
		printf '  "a7_scope_prefix": "%s"\n' "${A7_ROOT#$REPO_ROOT/}"
		echo "}"
	} > "$out"
}
capture_integrity "$RUN_ROOT/integrity_pre.json"
log "pre-run integrity captured"

# ---------------------------------------------------------------------------
# 3. control suite inside a private network namespace
# ---------------------------------------------------------------------------
INNER="$RUN_ROOT/logs/02_inner.log"
log "entering private network namespace and running the control suite"

export A7_RUN_ROOT="$RUN_ROOT"
export A7_MOSQ_PREFIX="$MOSQ_PREFIX"
export A7_OPENSSL_PREFIX="$OSSL_PREFIX"
export A7_PLUGIN_SO="$PLUGIN_SO"
export A7_PYLIB="$PYLIB"
export A7_PORT_BASE="$PORT_BASE"
export A7_BACKEND_ROOT="$BACKEND_ROOT"
export A7_REPO_ROOT="$REPO_ROOT"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONUNBUFFERED=1
export PYTHONPATH="$HERE:$PYLIB"
# Capture the outer network namespace before unshare; inner process startup
# refuses to proceed if it is still in that namespace.
export A7_HOST_NETNS="$(readlink /proc/self/ns/net)"

INNER_SCRIPT="$RUN_ROOT/inner_run.sh"
cat > "$INNER_SCRIPT" <<'INNER_EOF'
#!/bin/bash
set -uo pipefail
echo "=== inner: private network namespace ==="
date -u +%FT%TZ
echo "--- addresses before ---"
ip -o addr show || exit 71
ip link set lo up || exit 71
[ "$(readlink /proc/self/ns/net)" != "$A7_HOST_NETNS" ] || { echo 'network namespace did not change'; exit 71; }
[ "$(ip -o link show | awk -F': ' '{print $2}' | sort)" = 'lo' ] || { echo 'unexpected network interface'; exit 71; }
[ -z "$(ip route show)" ] && [ -z "$(ip -6 route show)" ] || { echo 'unexpected network route'; exit 71; }
echo "inner_netns=$(readlink /proc/self/ns/net) host_netns=$A7_HOST_NETNS uid=$(id -u)"
echo "--- addresses after lo up ---"
ip -o addr show || true
echo "--- routes ---"
ip route show || true
echo "--- listeners before start ---"
ss -ltnp || true
{
	echo "{"
	printf '  "namespace": "private (unshare -Urn)",\n'
	printf '  "addresses": %s,\n' "$(ip -o addr show | python3 -c 'import json,sys; print(json.dumps([l.split()[1]+" "+l.split()[2]+" "+l.split()[3] for l in sys.stdin.read().splitlines()]))')"
	printf '  "routes": %s,\n' "$(ip route show | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().splitlines()))')"
	printf '  "listeners_before": %s\n' "$(ss -ltn | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().splitlines()))')"
	echo "}"
} > "$A7_RUN_ROOT/isolation/netns.json"

cd "$A7_HARNESS_ROOT"
echo "=== inner: pytest ==="
python3 -m pytest tests \
	-p no:cacheprovider \
	-o cache_dir="$A7_RUN_ROOT/pytest_cache" \
	--tb=short -q -rA \
	> "$A7_RUN_ROOT/pytest.log" 2>&1
PYTEST_EXIT=$?
echo "PYTEST_EXIT=$PYTEST_EXIT"
echo "$PYTEST_EXIT" > "$A7_RUN_ROOT/pytest_exit.txt"

echo "--- listeners after suite ---"
ss -ltnp || true
{
	echo "{"
	printf '  "listeners_after": %s,\n' "$(ss -ltn | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().splitlines()))')"
	printf '  "mosquitto_processes_after": %s\n' "$(pgrep -a mosquitto | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().splitlines()))')"
	echo "}"
} > "$A7_RUN_ROOT/isolation/after.json"
exit "$PYTEST_EXIT"
INNER_EOF
chmod +x "$INNER_SCRIPT"

export A7_HARNESS_ROOT="$HERE"
set +e
unshare -Urn bash "$INNER_SCRIPT" > "$INNER" 2>&1
SUITE_EXIT=$?
set -e
log "suite exit (unshare wrapper)=$SUITE_EXIT"
cat "$INNER" >> "$RUNNER_LOG"
PYTEST_EXIT="$(cat "$RUN_ROOT/pytest_exit.txt" 2>/dev/null || echo 127)"
log "pytest exit=$PYTEST_EXIT"

# ---------------------------------------------------------------------------
# 4. post-run integrity, cleanup and secret scan
# ---------------------------------------------------------------------------
capture_integrity "$RUN_ROOT/integrity_post.json"
log "post-run integrity captured"

{
	echo "{"
	printf '  "captured_utc": "%s",\n' "$(date -u +%FT%TZ)"
	printf '  "host_mosquitto_processes": %s,\n' "$(pgrep -a mosquitto | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().splitlines()))')"
	printf '  "host_listeners_on_test_range": %s\n' "$(ss -ltn 2>/dev/null | awk -v base="$PORT_BASE" 'NR>1{split($4,a,":"); p=a[length(a)]; if (p>=base && p<base+200) print $0}' | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read().splitlines()))')"
	echo "}"
} > "$RUN_ROOT/process_cleanup.json"

log "secret scan"
python3 - "$RUN_ROOT" "$TOOLCHAIN_ROOT" <<'PY' > "$RUN_ROOT/secret_scan.json"
import json, os, re, sys
from pathlib import Path

run_root = Path(sys.argv[1])
toolchain_root = Path(sys.argv[2])
patterns = {
    "private_key_block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "password_file_hash_line": re.compile(r"^\s*\S+:\$7\$"),
}
scanned = 0
hits = []
for path in sorted(run_root.rglob("*")):
    if not path.is_file():
        continue
    if path.suffix in {".so", ".pyc"}:
        continue
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        continue
    scanned += 1
    for name, pattern in patterns.items():
        if pattern.search(text):
            hits.append({"file": str(path.relative_to(run_root)), "pattern": name})
print(json.dumps({
    "scanned_files": scanned,
    "forbidden_patterns": sorted(patterns),
    "hits": hits,
    "clean": not hits,
    "note": "password values are generated per run and never written to any log or journal; "
            "the mosquitto password file itself is excluded from evidence by the runner",
}, indent=2))
PY
log "secret scan complete"

# ---------------------------------------------------------------------------
# 5. evidence selection
# ---------------------------------------------------------------------------
log "collecting evidence"
python3 - "$RUN_ROOT" "$TOOLCHAIN_ROOT" "$PLUGIN_SHA256" "$MODE" <<'PY' > "$RUN_ROOT/evidence_manifest.json"
import hashlib, json, os, shutil, sys
from pathlib import Path

run_root = Path(sys.argv[1])
toolchain_root = Path(sys.argv[2])
plugin_sha = sys.argv[3]
mode = sys.argv[4]

EXCLUDE_NAMES = {"pw.txt"}
EXCLUDE_SUFFIXES = {".key", ".csr", ".srl", ".so", ".pyc"}
EXCLUDE_DIRS = {"pki", "pytest_cache", "plugin"}

def wanted(path: Path) -> bool:
    if path.name in EXCLUDE_NAMES:
        return False
    if path.suffix in EXCLUDE_SUFFIXES:
        return False
    if any(part in EXCLUDE_DIRS for part in path.relative_to(run_root).parts):
        return False
    return True

selected = []
for path in sorted(run_root.rglob("*")):
    if not path.is_file():
        continue
    if not wanted(path):
        continue
    rel = path.relative_to(run_root)
    if rel.parts[0] in {"logs", "evidence_preview"}:
        continue
    if rel.name in {"inner_run.sh"}:
        continue
    # Boundary startup configs contain generated authentication passwords.
    if len(rel.parts) >= 3 and rel.parts[0] == "boundaries" and rel.name == "config.json":
        continue
    selected.append(rel)

# Fail closed before copying, including for synthetic per-run credentials. The
# separate private-root scan can legitimately find keys in the excluded PKI.
import re
forbidden = (
    re.compile(rb"a7synth-[A-Za-z0-9_-]+"),
    re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(rb"(?m)^\s*\S+:\$7\$"),
)
for rel in selected:
    data = (run_root / rel).read_bytes()
    if any(pattern.search(data) for pattern in forbidden):
        raise SystemExit(f"refusing evidence copy: secret pattern in {rel}")

manifest = {
    "mode": mode,
    "run_root": str(run_root),
    "plugin_sha256": plugin_sha,
    "toolchain_manifest": str(toolchain_root / "toolchain" / "manifest.json"),
    "files": [],
}
for rel in selected:
    src = run_root / rel
    manifest["files"].append({
        "path": str(rel),
        "bytes": src.stat().st_size,
        "sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
    })
print(json.dumps(manifest, indent=2))
PY
log "evidence manifest written"

copy_evidence() {
	local dest="$1"
	mkdir -p "$dest"
	python3 - "$RUN_ROOT" "$dest" <<'PY'
import json, shutil, sys
from pathlib import Path

run_root = Path(sys.argv[1])
dest = Path(sys.argv[2])
manifest = json.loads((run_root / "evidence_manifest.json").read_text())
for entry in manifest["files"]:
    src = run_root / entry["path"]
    target = dest / entry["path"]
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, target)
print(f"copied {len(manifest['files'])} files to {dest}")
PY
}

if [ "$MODE" = "--authoritative" ]; then
	copy_evidence "$EVIDENCE_DIR"
	log "evidence copied into $EVIDENCE_DIR"
else
	copy_evidence "$RUN_ROOT/evidence_preview"
	log "development run: evidence preview at $RUN_ROOT/evidence_preview"
fi

# ---------------------------------------------------------------------------
# 6. summary
# ---------------------------------------------------------------------------
log "=== summary ==="
if [ -f "$RUN_ROOT/controls.json" ]; then
	python3 - "$RUN_ROOT" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
controls = json.loads((root / "controls.json").read_text())
print("control_count:", controls["control_count"])
print("status_counts:", json.dumps(controls["status_counts"], sort_keys=True))
failed = [c for c in controls["controls"] if c["status"] not in {"PASS", "NOT_EXECUTED"}]
for c in failed:
    print("  !", c["control_id"], c["status"], (c.get("error") or "")[:160])
PY
fi
log "run_root=$RUN_ROOT"
log "suite_exit=$SUITE_EXIT pytest_exit=$PYTEST_EXIT"
log "RUNNER_DONE"

if [ "$SUITE_EXIT" -ne 0 ] || [ "$PYTEST_EXIT" -ne 0 ]; then
	exit 70
fi
exit 0
