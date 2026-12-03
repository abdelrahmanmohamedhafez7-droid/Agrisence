#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
W=$ATTEMPT_ROOT
C=$W/checkout-parent/checkout
B=$C/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
CROOT=$W/a3-runtime
export PIP_INDEX_URL=https://pypi.org/simple
export PIP_DISABLE_PIP_VERSION_CHECK=1
export PIP_NO_CACHE_DIR=1
export HOME=$CROOT/home XDG_CACHE_HOME=$CROOT/cache TMPDIR=$CROOT/tmp PIP_CACHE_DIR=$CROOT/cache/pip
set +e
bash "$W/orchestration/r2-fetch-verified-archives.sh" > "$W/evidence/archive-fetch.log" 2>&1
rc=$?
printf '%s\n' "$rc" > "$W/evidence/archive-fetch.exit"
set -e
test "$rc" = 0
sha256sum -c "$CROOT/evidence/source-archives.sha256" > "$W/evidence/archive-sha-check.txt"
python3 - "$CROOT/evidence/source-archives.sha256" "$B/docs/M3/central_integration/evidence/cp01-b/r2-environment-recovery/runtime/source-archives-original.sha256" "$W/evidence/source-archive-verification.json" <<'PY'
import hashlib,json,sys
from pathlib import Path
actual,original,out=map(Path,sys.argv[1:]); a=[x.split('  ',1)[0] for x in actual.read_text().splitlines()]; o=[x.split('  ',1)[0] for x in original.read_text().splitlines()]
assert len(a)==len(o)==11 and a==o
assert hashlib.sha256(original.read_bytes()).hexdigest()=='bf14438adab2705a6cd81ede13f9aff92cb5507883aab400e5b028106d5a583f'
d={'R2_SOURCE_ARCHIVES':'PASS','archive_count':11,'ordered_relative_content_hashes_equal':True,'original_manifest_sha256':hashlib.sha256(original.read_bytes()).hexdigest(),'private_manifest_sha256':hashlib.sha256(actual.read_bytes()).hexdigest()}
out.write_text(json.dumps(d,indent=2,sort_keys=True)+'\n')
PY
set +e
bash "$W/orchestration/r2-install-build-tools.sh" > "$W/evidence/build-tools-install.log" 2>&1
rc=$?
printf '%s\n' "$rc" > "$W/evidence/build-tools-install.exit"
set -e
test "$rc" = 0
set +e
bash "$W/orchestration/r2-run-runtime-build.sh" > "$W/evidence/runtime-build.log" 2>&1
rc=$?
printf '%s\n' "$rc" > "$W/evidence/runtime-build.exit"
set -e
printf 'BUILD_EXIT=%s\n' "$rc" | tee "$W/evidence/runtime-build-status.txt"
exit "$rc"
