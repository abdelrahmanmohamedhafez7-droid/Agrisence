#!/usr/bin/env bash
# Corrected private CP01-B reentry: immutable subject, no application execution.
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
OUT="$W/gates"
HEAD=0644da84d2b874e100bd260b2bfea3dd93be2399
TREE=619d2022628421a0ae584aa7116c48908cde10d4
SOURCE=7652f0c27e9624880f5c7b53d196f9df7a8a876c
SOURCE_PARENT=93d6b52101409f22db39448eee9b2ef835fac833
FOUNDATION=41db190a46bd7427c0077035df8d13c0ceb34a22
export A3_ROOT="$CROOT" AGRISENCE_RUNTIME_ROOT="$R"
export LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"
export HOME="$CROOT/home" XDG_CACHE_HOME="$CROOT/cache" TMPDIR="$CROOT/tmp"
export YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
test -z "${AGRISENSE_DB_PATH+x}" && test -z "${AGRISENCE_DB_PATH+x}"
test -d "$W" && test ! -L "$W"
mkdir -p "$OUT"; chmod 700 "$OUT"
cd "$BACKEND"
test "$(git -C "$REPO" branch --show-current)" = arena/d047b5b9-agrisence
test "$(git -C "$REPO" remote get-url origin)" = https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git
test "$(git -C "$REPO" rev-parse HEAD)" = "$HEAD"
test "$(git -C "$REPO" rev-parse 'HEAD^{tree}')" = "$TREE"
test "$(git -C "$REPO" rev-parse 'HEAD^1')" = "$SOURCE"
test "$(git -C "$REPO" rev-parse 'HEAD^1^1')" = "$SOURCE_PARENT"
test "$(git -C "$REPO" rev-parse "$SOURCE^")" = "$SOURCE_PARENT"
git -C "$REPO" merge-base --is-ancestor "$FOUNDATION" HEAD
git -C "$REPO" merge-base --is-ancestor "$SOURCE" HEAD
test "$(git -C "$REPO" rev-list --count "$FOUNDATION"..HEAD)" = 3
test -z "$(git -C "$REPO" status --porcelain=v1 -uall)"
test "$(git -C "$REPO" ls-remote --heads origin refs/heads/arena/d047b5b9-agrisence)" = "$HEAD"$'\trefs/heads/arena/d047b5b9-agrisence'
python3 - "$REPO" <<'PY'
import os,subprocess,sys
repo=sys.argv[1]; source='7652f0c27e9624880f5c7b53d196f9df7a8a876c'; parent='93d6b52101409f22db39448eee9b2ef835fac833'; head='0644da84d2b874e100bd260b2bfea3dd93be2399'
def git(*a): return subprocess.check_output(['git','-C',repo,*a])
def paths(x): return {os.fsdecode(i) for i in x.split(b'\0') if i}
prefix='Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/central_integration/evidence/'
evidence=paths(git('diff','--name-only','-z',source,head))
assert len(evidence)==56 and all(x.startswith(prefix+'cp01-a/') for x in evidence)
assert not paths(git('diff','--diff-filter=D','--name-only','-z',source,head))
print('CP01B_EXACT_ANCESTRY_AND_56_IMMUTABLE_CP01A_PATHS=PASS')
PY
python3 "$CP00/cp01_verify_payload.py" --repo "$REPO" --manifest "$CP00/cp01_proposed_file_manifest.json" --output "$OUT/payload.json" > "$OUT/payload.log" 2>&1
python3 "$W/verify_cp01b_static.py" "$REPO" "$OUT/static.json" > "$OUT/static.log" 2>&1
python3 "$CP00/cp01_integrity_snapshot.py" --repo "$REPO" --protected "$CP00/cp01_protected_identities.json" --output "$OUT/protected.json" --expected-head "$HEAD" --expected-tree "$TREE" > "$OUT/protected.log" 2>&1
(cd "$CP00" && sha256sum -c PRESERVATION_SHA256SUMS) > "$OUT/cp00-checksums.txt"
(cd "$CP01A" && sha256sum -c PUBLISHED_SHA256SUMS) > "$OUT/cp01a-checksums.txt"
for suffix in '' -wal -shm -journal; do test ! -e "$BACKEND/data/agrisense_state.sqlite3$suffix" && test ! -L "$BACKEND/data/agrisense_state.sqlite3$suffix"; done
test ! -e /tmp/a3-tmp && test ! -L /tmp/a3-tmp
test ! -e /tmp/agrisence-a3-control-protected && test ! -L /tmp/agrisence-a3-control-protected
# Canonical recovered runtime: library path precedes every invocation.
test "$(stat -c %a "$CROOT")" = 700
test "$(readlink -f "$P")" = "$R/python312/bin/python3.12"
sha256sum -c "$CP01A/runtime/runtime-native-hashes.sha256" > "$OUT/native-hashes.txt"
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -E -s -S -B -c 'import sys; assert sys.version_info[:3]==(3,12,12); assert sys.flags.ignore_environment and sys.flags.no_user_site and sys.flags.no_site and sys.flags.dont_write_bytecode; print("CP01B_SUPPRESSED_STARTUP=PASS")' > "$OUT/startup-suppressed.txt"
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -E -s -B -c 'import ssl,sqlite3,zlib,torch,cv2,sys; from pathlib import Path; assert sqlite3.sqlite_version=="3.50.4"; assert zlib.ZLIB_RUNTIME_VERSION=="1.3.1"; assert ssl.OPENSSL_VERSION.startswith("OpenSSL 3.0.20"); assert torch.cuda.is_available() is False; assert Path(sys.prefix).resolve()==Path("/home/user/central-integration-cp01-a-runtime-d047b5b9/runtime/venv"); print("CP01B_NATIVE_DEPENDENCY_STARTUP=PASS")' > "$OUT/native-startup.txt" 2>&1
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -m pip check > "$OUT/pip-check.txt" 2>&1
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" "$P" -m pip freeze --all > "$OUT/freeze.txt"
test "$(wc -l < "$OUT/freeze.txt")" = 123
printf '%s  %s\n' '75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597' "$OUT/freeze.txt" | sha256sum -c - > "$OUT/freeze-check.txt"
cmp "$OUT/freeze.txt" "$CP01A/runtime/freeze-after.txt"
printf '%s  %s\n' '2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224' "$R/venv/lib/python3.12/site-packages/distutils-precedence.pth" | sha256sum -c - > "$OUT/pth-check.txt"
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH LD_LIBRARY_PATH="$LD_LIBRARY_PATH" AGRISENCE_RUNTIME_ROOT="$R" AGRISENCE_BUILD_TOOLS="$CROOT/build-tools/bin" PATH="$CROOT/build-tools/bin:$PATH" bash "$BACKEND/scripts/f02_b3_2_runtime/runtime.sh" --preflight > "$OUT/runtime-preflight.log" 2>&1
grep -Fx 'LOCAL_RUNTIME_PREFLIGHT=PASS; portable deployment and independent approval not established' "$OUT/runtime-preflight.log" > "$OUT/runtime-preflight-verdict.txt"
test -z "$(git -C "$REPO" status --porcelain=v1 -uall)"
echo 'CP01B_REENTRY_ALL_GATES=PASS' | tee "$OUT/REENTRY_PASS.txt"
