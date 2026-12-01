# A3 lane environment (reconstructed 2026-12-01 after the sandbox reset; matches the
# committed runbook §2 verbatim). Source this before any A3 command.
export A3_ROOT=/home/user/agrisence-a3
export AGRISENCE_RUNTIME_ROOT="$A3_ROOT/runtime"
export AGRISENCE_BUILD_TOOLS="$A3_ROOT/build-tools/bin"
export PATH="$AGRISENCE_BUILD_TOOLS:$PATH"
export HOME="$A3_ROOT/home"
export XDG_CACHE_HOME="$A3_ROOT/cache"      XDG_CONFIG_HOME="$A3_ROOT/home/.config"
export XDG_DATA_HOME="$A3_ROOT/home/.local/share"
export PIP_CACHE_DIR="$A3_ROOT/cache/pip"   TORCH_HOME="$A3_ROOT/cache/torch"
export KERAS_HOME="$A3_ROOT/cache/keras"    MPLCONFIGDIR="$A3_ROOT/cache/matplotlib"
export ULTRALYTICS_CONFIG_DIR="$A3_ROOT/home/.config/Ultralytics"
export TMPDIR=/tmp/a3-tmp
export LD_LIBRARY_PATH="$AGRISENCE_RUNTIME_ROOT/deps/lib:$AGRISENCE_RUNTIME_ROOT/deps/lib64"
export YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
