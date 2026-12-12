#!/bin/bash
# F04 CP02-R2: build the isolated broker-side trusted-publisher forwarding adapter.
#
# ISOLATED FEASIBILITY build. Not production security qualification. Nothing is
# installed outside the caller's chosen output path; the A7 source tree and the
# qualified A3 runtime are not touched.
#
# This is a CP02-owned build of a CP02-owned source file. It deliberately does not
# invoke A7's plugin/build/ directory and does not read A7's plugin source.
#
# Usage: build_f04_plugin.sh <mosquitto-source-tree> <output.so>
set -euo pipefail

MOSQ_SRC="${1:?mosquitto source tree required}"
OUT="${2:?output .so path required}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CC_BIN="${CC:-cc}"

test -f "$MOSQ_SRC/include/mosquitto_plugin.h" || {
    echo "missing mosquitto_plugin.h under $MOSQ_SRC/include" >&2
    exit 2
}
test -e "$MOSQ_SRC/lib/libmosquitto.so.1" || {
    echo "missing libmosquitto.so.1 under $MOSQ_SRC/lib" >&2
    exit 2
}

"$CC_BIN" -std=c11 -Wall -Wextra -Werror -fPIC -shared \
    -I"$MOSQ_SRC/include" \
    -o "$OUT" \
    "$HERE/f04_identity_forward.c" \
    -L"$MOSQ_SRC/lib" -l:libmosquitto.so.1 \
    -Wl,-rpath,"$MOSQ_SRC/lib"

echo "built $OUT"
sha256sum "$OUT"
