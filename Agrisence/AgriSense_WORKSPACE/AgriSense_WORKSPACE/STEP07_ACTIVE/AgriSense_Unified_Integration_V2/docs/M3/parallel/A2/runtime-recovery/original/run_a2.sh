#!/bin/bash
set -euo pipefail
export HOME=/home/user/.agrisence-a2
export XDG_CACHE_HOME=/home/user/.cache/agrisence-a2
export XDG_CONFIG_HOME=/home/user/.agrisence-a2/.config
export XDG_DATA_HOME=/home/user/.agrisence-a2/.local/share
export TMPDIR=/tmp/agrisence-a2/tmp
export TORCH_HOME=/home/user/.cache/agrisence-a2/torch
export ULTRALYTICS_CONFIG_DIR=/home/user/.agrisence-a2/.config/Ultralytics
export KERAS_HOME=/home/user/.cache/agrisence-a2/keras
export MPLCONFIGDIR=/home/user/.cache/agrisence-a2/matplotlib
export PYTHONPATH=/home/user/.cache/agrisence-a2/runtime/pytest-plugin:/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
export PYTEST_PLUGINS=cp06_torch_first
export LD_LIBRARY_PATH=/home/user/.cache/agrisence-a2/runtime/deps/lib:/home/user/.cache/agrisence-a2/runtime/deps/lib64
export YOLO_AUTOINSTALL=False
export CUDA_VISIBLE_DEVICES=-1
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export TF_NUM_INTRAOP_THREADS=1
export TF_NUM_INTEROP_THREADS=1
export TF_CPP_MIN_LOG_LEVEL=2
unset PYTEST_ADDOPTS PYTEST_DEBUG PYTEST_CURRENT_TEST PYTHONSTARTUP
# AGRISENSE_DB_PATH must be provided by caller as $1 shift? No - caller sets before invoke via env on this script
exec /home/user/.cache/agrisence-a2/runtime/venv/bin/python "$@"
