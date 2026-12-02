#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
CROOT=/home/user/central-integration-cp01-b-r2-arena-d047b5b9-attempt-001/a3-runtime
TOOLS="$CROOT/build-tools"
export HOME="$CROOT/home" XDG_CACHE_HOME="$CROOT/cache" TMPDIR="$CROOT/tmp" PIP_CACHE_DIR="$CROOT/pip-cache"
python3 -c 'import sys; assert sys.version_info[:3] == (3,11,2); print(sys.version)'
test ! -e "$TOOLS" && test ! -L "$TOOLS"
python3 -m venv "$TOOLS"
"$TOOLS/bin/python" -m pip install --no-cache-dir 'meson==1.9.2' 'ninja==1.13.0' 'pkgconf==3.0.7.post0' 'pkgconfig==1.5.5'
export PATH="$TOOLS/bin:$PATH"
for tool in meson ninja pkg-config; do command -v "$tool"; "$tool" --version; done
"$TOOLS/bin/python" -m pip freeze --all | tee "$CROOT/evidence/build-tools-freeze.txt"
"$TOOLS/bin/python" -m pip check
echo 'BUILD_TOOLS=PASS; PYTHON_3_11_BUILD_TOOLING_ONLY'
