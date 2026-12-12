#!/usr/bin/env bash
# Bounded F04 controls using the immutable test population and private Paho.
set -Eeuo pipefail
umask 077
R=${1:?private runtime prefix}; Q=${2:?private broker prefix}
cd "$(dirname "$0")/../../.."
repo=$(git rev-parse --show-toplevel)
for p in "$R" "$Q"; do
  [[ -d $p && -O $p && $(realpath "$p") == "$p" && $(stat -c %a "$p") == 700 && $p != "$repo" && $p != "$repo/"* ]] || exit 10
done
boot=$(mktemp -d "$Q/controls.XXXXXXXX")
trap 'rm -rf -- "$boot"' EXIT
export AGRISENSE_DB_PATH="$boot/state.sqlite3" TMPDIR="$boot" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1
export LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"
export OPENSSL_CONF="$R/src/openssl/apps/openssl.cnf"
[[ -f $OPENSSL_CONF ]] || exit 11
export F04_MOSQUITTO="$Q/mosquitto-2.0.23/src/mosquitto" F04_PLUGIN_DIR="$Q"
export PYTHONPATH="$Q/client/lib/python3.12/site-packages"
[[ -x $F04_MOSQUITTO && -f $Q/f04_identity_forward.so ]] || exit 11
nodes=(
 tests/test_f04_mqtt_tls_acl.py::test_the_negotiated_protocol_is_never_below_tls_1_2
 tests/test_f04_mqtt_tls_acl.py::test_a_device_cannot_subscribe_to_another_devices_down_topic
 tests/test_f04_mqtt_tls_acl.py::test_the_gateway_can_read_every_devices_up_topic
 tests/test_f04_trusted_publisher.py::test_T1_each_device_resolves_from_the_broker_named_publisher
 tests/test_f04_trusted_publisher.py::test_T5_exact_bytes_source_topic_and_publisher_arrive_together
)
printf 'Selected: %s\n' "${nodes[@]}"
status=0
timeout --kill-after=10 120 "$R/venv/bin/python" -B -m pytest -q -p no:cacheprovider --basetemp "$boot/pytest" "${nodes[@]}" || status=$?
printf 'pytest_exit=%s\n' "$status"
# Only print config/listener and broker lifecycle lines, never material contents.
while IFS= read -r -d '' f; do
  grep -E '^listener |^allow_anonymous |^require_certificate ' "$f" || true
  log=${f%/*}/mosquitto.log
  grep -E 'Opening ipv4 listen socket|mosquitto version .* terminating|New client connected|Denied' "$log" || true
  read -r _ port _ < <(grep '^listener ' "$f")
  remaining() { awk -v h="$(printf '%04X' "$port")" '$2 ~ (":" h "$") && $4 == "0A" {found=1} END {exit !found}' /proc/net/tcp /proc/net/tcp6; }
  for attempt in {1..20}; do remaining || break; sleep .2; done
  if remaining; then
    echo "listener remains: $port"; status=15
  else echo "listener removed: $port"; fi
done < <(find "$boot" -type f -name mosquitto.conf -print0)
exit "$status"
