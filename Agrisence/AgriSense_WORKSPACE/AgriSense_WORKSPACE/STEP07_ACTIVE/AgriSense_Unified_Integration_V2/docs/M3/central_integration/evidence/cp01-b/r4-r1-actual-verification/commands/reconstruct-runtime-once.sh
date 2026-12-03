#!/usr/bin/env bash
# One authorized, private reconstruction. Never retries, overwrites, or dispatches application tests.
set -Eeuo pipefail
umask 077
readonly REPO=/home/user/Agrisence
readonly BRANCH=arena/b7904c38-agrisence
readonly ROOT=/home/user/central-integration-cp01-b-r4-r1-arena-b7904c38-attempt-001
readonly SOURCE_BASE="$REPO/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
readonly SOURCE_EVIDENCE="$SOURCE_BASE/docs/M3/central_integration/evidence/cp01-b/r4-r1-actual-verification"
readonly R2="$SOURCE_BASE/docs/M3/central_integration/evidence/cp01-b/r2-environment-recovery"
readonly EXPECTED_FREEZE="$SOURCE_BASE/docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt"

[[ "$(git -C "$REPO" branch --show-current)" == "$BRANCH" ]]
[[ -z "$(git -C "$REPO" status --porcelain)" ]]
[[ ! -e "$ROOT" && ! -L "$ROOT" ]] || { echo 'STOP: private attempt root already exists; no retry or overwrite' >&2; exit 70; }
(cd "$R2" && sha256sum -c PUBLISHED_SHA256SUMS >/dev/null)
R4="$SOURCE_BASE/docs/M3/central_integration/evidence/cp01-b/r4-s3-causal-resolution"
(cd "$R4" && sha256sum -c SHA256SUMS >/dev/null)
test "$(sha256sum "$R4/SHA256SUMS" | cut -d' ' -f1)" = fc305eb85444e5e89b02607987ab924bf54b218698dee6b0a17764edb4841041
FAILED="$SOURCE_BASE/docs/M3/central_integration/evidence/cp01-b/arena-fresh-continuation"
(cd "$FAILED" && sha256sum -c SHA256SUMS >/dev/null)
test "$(sha256sum "$FAILED/SHA256SUMS" | cut -d' ' -f1)" = 14bfd5d2e188869e8d8a3d559f0dff280dbde0a9352cdff67ea70e3784189072
SOURCE_HEAD=$(git -C "$REPO" rev-parse HEAD)
SOURCE_TREE=$(git -C "$REPO" rev-parse 'HEAD^{tree}')
git -C "$REPO" merge-base --is-ancestor 022484cf39c0723ed9be0fdae4ca264a55fb58d7 "$SOURCE_HEAD"
mkdir -m 700 "$ROOT"
printf '%s\n' "ONE_RECONSTRUCTION_STARTED" "SOURCE_HEAD=$SOURCE_HEAD" "SOURCE_TREE=$SOURCE_TREE" > "$ROOT/attempt-started.txt"
mkdir -m 700 "$ROOT/evidence" "$ROOT/a3-runtime" "$ROOT/a3-runtime/evidence" "$ROOT/a3-runtime/home" "$ROOT/a3-runtime/cache" "$ROOT/a3-runtime/tmp" "$ROOT/a3-runtime/db-assignments"
readonly CROOT="$ROOT/a3-runtime"
readonly R="$CROOT/runtime"
readonly TOOLS="$CROOT/build-tools"

# Pin this private checkout to the just-measured clean candidate; no application process runs here.
git -C "$REPO" worktree add --detach "$ROOT/checkout" "$SOURCE_HEAD"
readonly BACKEND="$ROOT/checkout/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
test "$(git -C "$ROOT/checkout" rev-parse HEAD)" = "$SOURCE_HEAD"
test -z "$(git -C "$ROOT/checkout" status --porcelain)"
printf '%s  %s\n' \
  'fa6aa4f7c9b0fe81641cf4300f765d3b71eedf307dab1a0a294bd52092ece2bd' "$BACKEND/scripts/f02_b3_2_runtime/runtime.sh" \
  '319ba07cea150feecd85129b1035649fd90eac4b16afd67f712f5ad12aa700b1' "$BACKEND/scripts/f02_b3_2_runtime/build-native.sh" \
  '5bbbff615e948bc33c2f013c1c5000cc873cb49f60277faa1724aea9b5d0543' "$BACKEND/scripts/f02_b3_2_runtime/build-python.sh" \
  '70e433da2cd1735835e385bb9afab96b2546c48494fb78101a62992a34aa799d' "$BACKEND/scripts/f02_b3_2_runtime/build-gl.sh" | sha256sum -c -

fetch() {
  local output=$1 url=$2 expected=$3
  test ! -e "$output" && test ! -L "$output"
  curl -fL --retry 2 --max-time 600 --proto '=https' -o "$output" "$url"
  printf '%s  %s\n' "$expected" "$output" | sha256sum -c -
}
mkdir -m 700 "$R" "$R/src"
fetch "$R/cpython-3.12.12.tar.gz" 'https://codeload.github.com/python/cpython/tar.gz/refs/tags/v3.12.12' '75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c'
fetch "$R/src/zlib.tar.gz" 'https://codeload.github.com/madler/zlib/tar.gz/refs/tags/v1.3.1' '17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c'
fetch "$R/src/openssl.tar.gz" 'https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.0.20' 'ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece'
fetch "$R/src/sqlite.tar.gz" 'https://codeload.github.com/weiwenhao/nature-sqlite/tar.gz/refs/heads/main' '33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4'
fetch "$R/src/sqlite-header.tar.gz" 'https://codeload.github.com/nodejs/node/tar.gz/d795edb56765d4ec743bcda5a0c1452bed74de0c' '6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d'
fetch "$R/src/bzip.tar.gz" 'https://codeload.github.com/libarchive/bzip2/tar.gz/refs/tags/bzip2-1.0.8' 'db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df'
fetch "$R/src/xz.tar.gz" 'https://codeload.github.com/tukaani-project/xz/tar.gz/refs/tags/v5.4.1' '65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1'
fetch "$R/src/ffi.tar.gz" 'https://codeload.github.com/libffi/libffi/tar.gz/refs/tags/v3.4.4' '828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867'
fetch "$R/src/glvnd.tar.gz" 'https://codeload.github.com/NVIDIA/libglvnd/tar.gz/refs/tags/v1.6.0' 'e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf'
fetch "$R/src/xorgproto.tar.gz" 'https://codeload.github.com/wep21/xorgproto/tar.gz/refs/tags/xorgproto-2022.1' '78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675'
fetch "$R/src/chromium-net.tar.gz" 'https://codeload.github.com/hanpfei/chromium-net/tar.gz/9df8ce98c2a14fb60c2f581853011e32eb4bed0f' 'cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01'
sha256sum "$R/cpython-3.12.12.tar.gz" "$R/src/"{zlib,openssl,sqlite,sqlite-header,bzip,xz,ffi,glvnd,xorgproto,chromium-net}.tar.gz > "$CROOT/evidence/source-archives.sha256"
test "$(wc -l < "$CROOT/evidence/source-archives.sha256")" -eq 11
printf 'VERIFIED_SOURCE_ARCHIVES=11/11\n'

# Reviewed Python 3.11.2-only build tooling, using the exact pinned versions from R2.
python3.11 -c 'import sys; assert sys.version_info[:3] == (3,11,2); print(sys.version)'
python3.11 -m venv "$TOOLS"
"$TOOLS/bin/python" -m pip install --no-cache-dir 'meson==1.9.2' 'ninja==1.13.0' 'pkgconf==3.0.7.post0' 'pkgconfig==1.5.5'
export PATH="$TOOLS/bin:$PATH"
for tool in meson ninja pkg-config; do command -v "$tool"; "$tool" --version; done
"$TOOLS/bin/python" -m pip freeze --all > "$CROOT/evidence/build-tools-freeze.txt"
printf '%s  %s\n' '60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2' "$CROOT/evidence/build-tools-freeze.txt" | sha256sum -c -
"$TOOLS/bin/python" -m pip check

# Execute the reviewed source build recipe in a clean pinned worktree with private HOME/cache/TMPDIR.
cd "$BACKEND"
export A3_ROOT="$CROOT" AGRISENCE_RUNTIME_ROOT="$R" AGRISENCE_BUILD_TOOLS="$TOOLS/bin"
export HOME="$CROOT/home" XDG_CACHE_HOME="$CROOT/cache" XDG_CONFIG_HOME="$CROOT/home/.config"
export XDG_DATA_HOME="$CROOT/home/.local/share" TMPDIR="$CROOT/tmp" PIP_CACHE_DIR="$CROOT/pip-cache"
export TORCH_HOME="$CROOT/cache/torch" KERAS_HOME="$CROOT/cache/keras" MPLCONFIGDIR="$CROOT/cache/matplotlib"
export YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
mkdir -m 700 -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$PIP_CACHE_DIR" "$TORCH_HOME" "$KERAS_HOME" "$MPLCONFIGDIR"
echo 'RUNTIME_BUILD_STARTED=ONE_AUTHORIZED_ATTEMPT'
set +e
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH -u PYTHONPATH -u PYTHONHOME -u PYTHONSTARTUP \
  bash "$BACKEND/scripts/f02_b3_2_runtime/runtime.sh" --build > "$CROOT/evidence/runtime-build.log" 2>&1
build_rc=$?
set -e
printf '%s\n' "$build_rc" > "$CROOT/evidence/runtime-build.exit"
tail -n 80 "$CROOT/evidence/runtime-build.log"
printf 'RUNTIME_BUILD_EXIT_OBSERVED=%s\n' "$build_rc"
test "$build_rc" -eq 0
