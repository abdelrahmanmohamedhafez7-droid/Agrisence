#!/bin/sh
# GC-G02-S03-R2 — the bounded requalification for the four boundary corrections.
#
# This is deliberately NOT a repeat of the R1 campaign. The five-minute soak is not re-run
# (it measured the campaign, not these corrections), and the A06 selection is not re-run
# either: both stay as R1 historical evidence under ../s03-r1/ and are reported separately.
# What runs here is the affected population, against the same surviving qualified runtime:
#   interpreter : /home/user/p1s17-runtime/venv/bin/python
#   broker      : /home/user/p1s17-broker/mosquitto-2.0.23/src/mosquitto
#   plugin dir  : /home/user/p1s17-broker   (f04_identity_forward.so)
#
# Lane G is the G02 component itself, now including the four R2 causal controls and the
# targeted native operational control (real broker, real supervised gateway, live traffic).
# A–C and F are the affected selections: G01 authority (scope/membership reads), the F02/F02-C
# owner-thread boundary (the executor now carries the originating claim), and the supervised
# F04 gateway plus its D50/D52 durable-recovery selections.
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
E=docs/M3/central_integration/evidence/g02/s03-r2
[ -e /tmp/mqbuild ] || ln -s /home/user/p1s17-broker /tmp/mqbuild

$P -B -m pytest -p no:cacheprovider tests/g02 \
    -q --junit-xml=$E/junit-g02-native.xml > /tmp/r2-G.log 2>&1; echo "G_g02=$?"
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
$P -B -m pytest -p no:cacheprovider tests/test_f02c_projection.py \
    tests/test_f02c_r3_boundary.py tests/test_f02c_r4_acceptance.py \
    tests/test_f02c_closeout.py tests/test_api_smoke.py tests/test_api_persistence.py \
    tests/test_m3_c_api_integration.py tests/test_m3_e_vent_controller.py \
    tests/test_m3_e_vent_dual_window.py tests/test_m3_e_vent_persistence.py \
    tests/test_m3_e_vent_safety_api.py tests/test_m3_e_climate_cycle_vent.py \
    tests/test_irrigation_limits.py \
    -q --junit-xml=$E/junit-f02c-api-domain.xml > /tmp/r2-F.log 2>&1; echo "F_f02c_api_domain=$?"
$P -B "$E/../s03-r1/measure_fingerprint.py" /home/user/p1s17-runtime /home/user/p1s17-broker \
    > "$E/fingerprint-after.json" 2>&1; echo "fingerprint_after=$?"
for f in G A B C F; do echo "== $f =="; tail -n 2 /tmp/r2-$f.log; done
