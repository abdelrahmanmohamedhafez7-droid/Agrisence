#!/usr/bin/env bash
# Local x86_64 verification/reconstruction helper, not deployment approval.
set -euo pipefail
S=$(cd "$(dirname "$0")" && pwd)
BACKEND=$(cd "$S/../.." && pwd)
R=${AGRISENCE_RUNTIME_ROOT:-/home/user/.cache/agrisence-b32}
case "$R" in /*) ;; *) echo 'AGRISENCE_RUNTIME_ROOT must be absolute' >&2; exit 2;; esac
export AGRISENCE_RUNTIME_ROOT="$R" LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"
export YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
P=$R/venv/bin/python
preflight() {
  test -x "$P" || { echo "runtime missing: $P" >&2; return 1; }
  "$P" -m pip check
  "$P" -m pip freeze --all > "$R/runtime-preflight-freeze.txt"
  cmp "$R/runtime-preflight-freeze.txt" "$BACKEND/docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt" || { echo 'Package inventory differs from recorded local baseline' >&2; return 1; }
  "$P" -c 'import sys,ssl,sqlite3,zlib,torch,torchvision,tensorflow,keras,cv2,catboost,lightgbm,xgboost,pandas,numpy,ultralytics,pi_heif; from ultralytics.utils import AUTOINSTALL; assert sys.version_info[:3]==(3,12,12); assert sqlite3.sqlite_version=="3.50.4"; assert sqlite3.connect(":memory:").execute("select sqlite_source_id()").fetchone()[0]=="2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3"; assert zlib.ZLIB_VERSION==zlib.ZLIB_RUNTIME_VERSION=="1.3.1"; assert ssl.OPENSSL_VERSION.startswith("OpenSSL 3.0.20"); assert not AUTOINSTALL and not torch.cuda.is_available(); print(sys.version, ssl.OPENSSL_VERSION, sqlite3.sqlite_version, zlib.ZLIB_RUNTIME_VERSION, torch.__version__, torchvision.__version__, tensorflow.__version__, cv2.__version__)'
  for spec in '_ssl:libssl.so.3' '_sqlite3:libsqlite3.so.0' 'zlib:libz.so.1'; do
    module=${spec%%:*}; lib=${spec#*:}; ldd "$R"/python312/lib/python3.12/lib-dynload/${module}*.so | grep -F "$lib => $R/deps/" >/dev/null || { echo "native library mismatch: $module" >&2; return 1; }
  done
  ldd "$R/deps/lib/libGL.so.1" | grep -F "libGLX.so.0 => $R/deps/" >/dev/null
  echo 'LOCAL_RUNTIME_PREFLIGHT=PASS; portable deployment and independent approval not established'
}
case "${1:---preflight}" in
  --preflight) preflight ;;
  --build)
    # Never overwrite any functioning or partial Python install.
    if [ -e "$R/venv" ] || [ -e "$R/python312" ]; then echo 'Refusing to rebuild over existing Python or venv' >&2; exit 1; fi
    for tool in gcc make curl tar sha256sum meson ninja pkg-config; do command -v "$tool" >/dev/null || { echo "missing tool: $tool" >&2; exit 1; }; done
    for lib in /usr/lib/x86_64-linux-gnu/libffi.so.8 /usr/lib/x86_64-linux-gnu/liblzma.so.5 /usr/lib/x86_64-linux-gnu/libX11.so.6 /usr/lib/x86_64-linux-gnu/libXext.so.6; do test -e "$lib" || { echo "missing native dependency: $lib" >&2; exit 1; }; done
    mkdir -p "$R/src"
    test -f "$R/cpython-3.12.12.tar.gz" || curl -fL --retry 2 -o "$R/cpython-3.12.12.tar.gz" https://codeload.github.com/python/cpython/tar.gz/refs/tags/v3.12.12
    bash "$S/build-native.sh"
    bash "$S/build-python.sh"
    cd "$R/src"
    test -f glvnd.tar.gz || curl -fL --retry 2 -o glvnd.tar.gz https://codeload.github.com/NVIDIA/libglvnd/tar.gz/refs/tags/v1.6.0
    test -f xorgproto.tar.gz || curl -fL --retry 2 -o xorgproto.tar.gz https://codeload.github.com/wep21/xorgproto/tar.gz/refs/tags/xorgproto-2022.1
    test -f chromium-net.tar.gz || curl -fL --retry 2 -o chromium-net.tar.gz https://codeload.github.com/hanpfei/chromium-net/tar.gz/9df8ce98c2a14fb60c2f581853011e32eb4bed0f
    bash "$S/build-gl.sh"
    cd "$BACKEND"
    C=docs/M3/evidence/cp06-2/pip-freeze-before.txt
    "$P" -m pip install --no-cache-dir -c "$C" 'torch==2.11.0' 'torchvision==0.26.0'
    "$P" -m pip install --no-cache-dir -c "$C" -r requirements-unified.txt
    "$P" -m pip install --no-cache-dir -c "$C" 'pi-heif==1.4.0' 'jsonschema==4.26.0'
    preflight ;;
  *) echo "Usage: $0 [--preflight|--build]" >&2; exit 2 ;;
esac
