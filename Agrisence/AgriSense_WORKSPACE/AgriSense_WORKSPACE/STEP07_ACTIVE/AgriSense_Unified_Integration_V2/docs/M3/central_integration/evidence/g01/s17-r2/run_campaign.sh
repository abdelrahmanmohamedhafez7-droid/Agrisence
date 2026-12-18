#!/bin/sh
# GC-S17-R2 — the bounded correction campaign, run once against the frozen candidate.
#
# Environment is the surviving qualified runtime, unchanged from S17/S17-R1:
#   interpreter : /home/user/p1s17-runtime/venv/bin/python  (fingerprint 2fcde148, 73,340 entries)
#   broker      : /home/user/p1s17-broker/mosquitto-2.0.23/src/mosquitto
#   plugin dir  : /home/user/p1s17-broker   (f04_identity_forward.so)
#   /tmp/mqbuild: symlink to /home/user/p1s17-broker (the discovery path historical harnesses use)
#
# The one selection difference from R1 is additive: lane A also runs the new
# tests/test_f03_admitted_ledger_binding.py controls. No lane was narrowed.
set -u
cd "$(dirname "$0")" || exit 9
ROOT=$(git rev-parse --show-toplevel) || exit 9
cd "$ROOT" || exit 9
cd "$(ls -d */AgriSense_WORKSPACE/*/STEP07_ACTIVE/*)" || exit 9
export F04_MOSQUITTO=/home/user/p1s17-broker/mosquitto-2.0.23/src/mosquitto
export F04_PLUGIN_DIR=/home/user/p1s17-broker
export OPENSSL_CONF=/etc/ssl/openssl.cnf
export PYTHONPATH=/home/user/p1s17-broker/client/lib/python3.12/site-packages
export PYTHONDONTWRITEBYTECODE=1
P=/home/user/p1s17-runtime/venv/bin/python
E=docs/M3/central_integration/evidence/g01/s17-r2
[ -e /tmp/mqbuild ] || ln -s /home/user/p1s17-broker /tmp/mqbuild
$P -B "$E/measure_fingerprint.py" /home/user/p1s17-runtime /home/user/p1s17-broker > "$E/fingerprint-before.json" 2>&1
echo "fingerprint_before=$?"
$P -B -m pytest -p no:cacheprovider tests/g01 tests/test_f03_admitted_ledger_binding.py \
    -q --junit-xml=$E/junit-g01-native.xml > /tmp/r2-A.log 2>&1; echo "A_g01=$?"
$P -B -m pytest -p no:cacheprovider tests/test_f02_g01_authorization.py \
    tests/test_f02_g01_ordering.py \
    tests/test_f02_b2_3_r1.py tests/test_f02_b2_3_sessions.py \
    tests/test_f02_b2_managed_database.py tests/test_f02_b4_ingest.py \
    tests/test_f02_b4_r1_authority.py tests/test_f02_b4_r1_concurrency.py \
    tests/test_f02_b4_r1_faults.py tests/test_f02_b4_r1_restart.py \
    tests/test_f02_b4_r2_verification.py tests/test_f02_b4_r3_verification.py \
    -q --junit-xml=$E/junit-f02-native.xml > /tmp/r2-B.log 2>&1; echo "B_f02=$?"
$P -B -m pytest -p no:cacheprovider tests/test_f04_gateway.py \
    tests/test_f04_connected_authority.py tests/test_f04_d44_supervised_gateway.py \
    tests/test_f04_d50_actual_review.py tests/test_f04_d52_durable_coupled_recovery.py \
    -q --junit-xml=$E/junit-f04-native.xml > /tmp/r2-C.log 2>&1; echo "C_f04=$?"
$P -B -m pytest -p no:cacheprovider tests/test_f03_b07_matrix.py \
    -q --junit-xml=$E/junit-b07-native.xml > /tmp/r2-D.log 2>&1; echo "D_b07=$?"
$P -B -m pytest -p no:cacheprovider \
    "tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one" \
    tests/test_f04_d40_a06_binding.py -q --junit-xml=$E/junit-a06-native.xml > /tmp/r2-E.log 2>&1; echo "E_a06=$?"
$P -B "$E/measure_fingerprint.py" /home/user/p1s17-runtime /home/user/p1s17-broker > "$E/fingerprint-after.json" 2>&1
echo "fingerprint_after=$?"
for f in A B C D E; do echo "== $f =="; tail -n 2 /tmp/r2-$f.log; done
