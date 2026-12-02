#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
REPO=/home/user/central-integration-cp01-b-r2-arena-d047b5b9-attempt-001/checkout
BACKEND="$REPO/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
CROOT=/home/user/central-integration-cp01-b-r2-arena-d047b5b9-attempt-001/a3-runtime
R="$CROOT/runtime"
TOOLS="$CROOT/build-tools"
test -d "$CROOT" && test ! -L "$CROOT"
test "$(stat -c %a "$CROOT")" = 700
test "$(stat -c %u "$CROOT")" = "$(id -u)"
test "$(readlink -f "$CROOT")" = "$CROOT"
test ! -e "$R/venv" && test ! -L "$R/venv"
test ! -e "$R/python312" && test ! -L "$R/python312"
sha256sum -c "$CROOT/evidence/source-archives.sha256"
cd "$BACKEND"
env -u AGRISENSE_DB_PATH -u AGRISENCE_DB_PATH \
  -u PYTHONPATH -u PYTHONHOME -u PYTHONSTARTUP \
  A3_ROOT="$CROOT" AGRISENCE_RUNTIME_ROOT="$R" AGRISENCE_BUILD_TOOLS="$TOOLS/bin" \
  HOME="$CROOT/home" XDG_CACHE_HOME="$CROOT/cache" XDG_CONFIG_HOME="$CROOT/home/.config" \
  XDG_DATA_HOME="$CROOT/home/.local/share" TMPDIR="$CROOT/tmp" PIP_CACHE_DIR="$CROOT/pip-cache" \
  TORCH_HOME="$CROOT/cache/torch" KERAS_HOME="$CROOT/cache/keras" MPLCONFIGDIR="$CROOT/cache/matplotlib" \
  YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2 \
  PATH="$TOOLS/bin:$PATH" \
  bash "$BACKEND/scripts/f02_b3_2_runtime/runtime.sh" --build
