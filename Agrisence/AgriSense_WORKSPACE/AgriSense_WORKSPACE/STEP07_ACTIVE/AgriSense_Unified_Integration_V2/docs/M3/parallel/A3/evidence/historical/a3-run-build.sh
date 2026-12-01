#!/usr/bin/env bash
set -o pipefail
source /home/user/agrisence-a3/logs/build-env.sh
mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$PIP_CACHE_DIR" "$TMPDIR" "$ULTRALYTICS_CONFIG_DIR"
cd /home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
echo "BUILD_START=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "A3_ROOT=$A3_ROOT RUNTIME=$AGRISENCE_RUNTIME_ROOT TOOLS=$AGRISENCE_BUILD_TOOLS"
bash scripts/f02_b3_2_runtime/runtime.sh --build
echo "BUILD_EXIT=$?"
