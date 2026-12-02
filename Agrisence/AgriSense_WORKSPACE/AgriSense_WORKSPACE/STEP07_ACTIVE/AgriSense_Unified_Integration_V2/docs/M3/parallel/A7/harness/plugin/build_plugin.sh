#!/bin/bash
# A7-CP01: build the isolated broker-side principal-propagation adapter.
#
# NON-PRODUCTION feasibility adapter. Requires a private mosquitto 2.0.x source
# tree (include/ headers and lib/libmosquitto.so.1) prepared by
# ../provision_environment.sh. Nothing is installed outside the caller's
# chosen output path.
#
# Usage: build_plugin.sh <mosquitto-source-tree> <output.so>
set -euo pipefail

MOSQ_SRC="${1:?mosquitto source tree required}"
OUT="${2:?output .so path required}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CC_BIN="${CC:-cc}"

test -f "$MOSQ_SRC/include/mosquitto_plugin.h" || { echo "missing mosquitto_plugin.h under $MOSQ_SRC/include" >&2; exit 2; }
test -e "$MOSQ_SRC/lib/libmosquitto.so.1" || { echo "missing libmosquitto.so.1 under $MOSQ_SRC/lib" >&2; exit 2; }

"$CC_BIN" -std=c11 -Wall -Wextra -Werror -fPIC -shared \
	-I"$MOSQ_SRC/include" \
	-o "$OUT" \
	"$HERE/a7_identity_forward.c" \
	-L"$MOSQ_SRC/lib" -l:libmosquitto.so.1 \
	-Wl,-rpath,"$MOSQ_SRC/lib"

echo "built $OUT"
sha256sum "$OUT"
