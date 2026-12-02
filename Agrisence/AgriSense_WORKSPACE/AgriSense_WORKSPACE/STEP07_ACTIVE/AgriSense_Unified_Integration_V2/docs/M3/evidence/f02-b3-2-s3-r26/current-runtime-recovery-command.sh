#!/usr/bin/env bash
# One A1 recovery cycle; all output retained in sibling current-runtime-recovery.log.
set -Eeuo pipefail
umask 077
cd /home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
E="$PWD/docs/M3/evidence/f02-b3-2-s3-r26"
R=/home/user/.cache/agrisense-b32
if [ -e "$R" ]; then echo "REFUSING_EXISTING_RUNTIME_ROOT=$R" >&2; exit 2; fi
mkdir -m 700 -p "$R" "$R/home" "$R/tmp" "$R/xdg-cache" "$R/torchinductor" "$R/triton" "$R/db"
exec >"$E/current-runtime-recovery.log" 2>&1
trap 'rc=$?; echo "RECOVERY_PROCESS_EXIT=$rc"; exit "$rc"' EXIT
set -x
export AGRISENCE_RUNTIME_ROOT="$R" AGRISENCE_BUILD_TOOLS="$R/build-tools/bin"
export HOME="$R/home" TMPDIR="$R/tmp" XDG_CACHE_HOME="$R/xdg-cache"
export TORCHINDUCTOR_CACHE_DIR="$R/torchinductor" TRITON_CACHE_DIR="$R/triton"
export AGRISENSE_DB_PATH="$R/db/build-only.sqlite3" PIP_INDEX_URL=https://pypi.org/simple
unset AGRISENCE_DB_PATH PYTHONPATH PYTEST_PLUGINS
printf 'BASE_CANDIDATE='; git rev-parse HEAD
printf 'RECIPE_SHA256\n'; sha256sum scripts/f02_b3_2_runtime/{runtime,build-native,build-python,build-gl}.sh
printf 'NATIVE_ABI_SHA256\n'; sha256sum /usr/lib/x86_64-linux-gnu/libffi.so.8 /usr/lib/x86_64-linux-gnu/liblzma.so.5 /usr/lib/x86_64-linux-gnu/libX11.so.6 /usr/lib/x86_64-linux-gnu/libXext.so.6 /usr/lib/x86_64-linux-gnu/libxcb.so.1
/usr/bin/python3 -m venv "$R/build-tools"
"$R/build-tools/bin/python" -m pip install --no-cache-dir --index-url https://pypi.org/simple 'meson==1.9.2' 'ninja==1.13.0' 'pkgconfig==1.5.5' 'pkgconf==3.0.7.post0'
export PATH="$R/build-tools/bin:$PATH"
"$R/build-tools/bin/python" -m pip freeze --all
bash scripts/f02_b3_2_runtime/runtime.sh --build
"$R/venv/bin/python" -m pip freeze --all > "$E/current-runtime-pip-freeze.txt"
sha256sum "$E/current-runtime-pip-freeze.txt"
printf 'RUNTIME_EXECUTABLE_SHA256\n'; sha256sum "$(readlink -f "$R/venv/bin/python")"
printf 'NATIVE_IDENTITIES\n'; sha256sum "$R/deps/lib64/libssl.so.3" "$R/deps/lib64/libcrypto.so.3" "$R/deps/lib/libsqlite3.so.0" "$R/deps/lib/libz.so.1" "$R/deps/lib/libGL.so.1" "$R/deps/lib/libGLX.so.0" "$R/deps/lib/libGLdispatch.so.0"
printf 'NATIVE_LINKAGE\n'; ldd "$R"/python312/lib/python3.12/lib-dynload/_ssl*.so; ldd "$R"/python312/lib/python3.12/lib-dynload/_sqlite3*.so; ldd "$R"/python312/lib/python3.12/lib-dynload/zlib*.so; ldd "$R/deps/lib/libGL.so.1"
"$R/venv/bin/python" -m pip check
bash scripts/f02_b3_2_runtime/runtime.sh --preflight
printf 'CURRENT_RUNTIME_RECOVERY=COMPLETE\n'
