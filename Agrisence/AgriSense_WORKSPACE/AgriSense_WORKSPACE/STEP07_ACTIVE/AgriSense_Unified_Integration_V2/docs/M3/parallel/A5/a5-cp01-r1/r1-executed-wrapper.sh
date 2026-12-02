#!/usr/bin/env bash
# A5-CP01-R1 authoritative offline conformance wrapper.
# Executed INSIDE the OS-level network isolation boundary:
#     unshare -Urn bash <this file> <R> <OUT> <CANDIDATE> <TREEROOT> <BRANCH>
# Every recorded value below is produced by the live execution.
set -u
R="$1"; OUT="$2"; CANDIDATE="$3"; TOOLROOT="$4"; BRANCH="$5"
CODES="$OUT/exitcodes.txt"
: > "$CODES"
code() { printf '%s=%s\n' "$1" "$2" >> "$CODES"; }

echo "== ISOLATION BOUNDARY =="
echo "netns=$(readlink /proc/self/ns/net)"
echo "userns=$(readlink /proc/self/ns/user)"
echo "uid=$(id -u) euid=$(id -u)"
echo "started_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "-- interfaces --"; ip -o link show 2>&1
echo "-- routes --"; ip route show 2>&1
echo "-- route_count=$(ip route show 2>/dev/null | wc -l)"

echo ""
echo "== PRE-EXECUTION NETWORK DENIAL PROBES (inside the boundary) =="
python3 - <<'PY'
import socket, subprocess, sys
fails = 0
def probe(host, port, label, t=3):
    global fails
    try:
        s = socket.create_connection((host, port), timeout=t); s.close()
        print(f"  {label}: REACHABLE  <-- ISOLATION FAILURE"); fails += 1
    except OSError as e:
        print(f"  {label}: DENIED errno={getattr(e,'errno',None)} {type(e).__name__} {str(e)[:60]}")
def dns(host):
    global fails
    try:
        socket.getaddrinfo(host, 443); print(f"  dns/{host}: RESOLVED  <-- ISOLATION FAILURE"); fails += 1
    except OSError as e:
        print(f"  dns/{host}: DENIED {type(e).__name__} {str(e)[:50]}")
probe("1.1.1.1", 443, "tcp/1.1.1.1:443 (raw IPv4)")
probe("8.8.8.8", 53, "tcp/8.8.8.8:53 (raw IPv4)")
probe("pypi.org", 443, "tcp/pypi.org:443")
probe("codeload.github.com", 443, "tcp/codeload.github.com:443")
probe("github.com", 443, "tcp/github.com:443")
dns("pypi.org"); dns("github.com")
child = subprocess.run([sys.executable, "-c",
  "import socket,sys\n"
  "try:\n    s=socket.create_connection(('1.1.1.1',443),timeout=3); s.close(); print('CHILD_REACHABLE')\n"
  "except OSError as e: print('CHILD_DENIED', e.errno)"], capture_output=True, text=True)
gc = (child.stdout + child.stderr).strip()
print(f"  subprocess inheritance: {gc}")
if "CHILD_DENIED" not in gc: fails += 1
grand = subprocess.run([sys.executable, "-c",
  "import subprocess,sys\n"
  "c=subprocess.run([sys.executable,'-c',\"import socket\\ntry:\\n s=socket.create_connection(('8.8.8.8',53),timeout=3); print('GRAND_REACHABLE')\\nexcept OSError as e: print('GRAND_DENIED', e.errno)\"],capture_output=True,text=True)\n"
  "print(c.stdout.strip())"], capture_output=True, text=True)
gr = (grand.stdout + grand.stderr).strip()
print(f"  grandchild inheritance: {gr}")
if "GRAND_DENIED" not in gr: fails += 1
sys.exit(1 if fails else 0)
PY
code "pre_network_probe_exit" "$?"

echo ""
echo "== INNER STRICT AGGREGATE (exact committed candidate) =="
INNER=(python3 "$R/docs/M3/parallel/A4/conformance/run_all_checks.py" \
       "$R/docs/M3/parallel/A4" "$R" --strict --tooling-root "$TOOLROOT" \
       --expected-branch "$BRANCH" --expected-head "$CANDIDATE")
echo "inner_command=${INNER[*]}"
echo "producer_started_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
"${INNER[@]}" 2>&1 | tee "$OUT/strict-aggregate.log"
pipeline_codes=("${PIPESTATUS[@]}")
producer=${pipeline_codes[0]}
logging=${pipeline_codes[1]:-0}
code "producer_exit" "$producer"
code "logging_exit" "$logging"
echo "producer_finished_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"

echo ""
echo "== POST-EXECUTION NETWORK DENIAL =="
python3 -c "
import socket
try:
    s=socket.create_connection(('1.1.1.1',443),timeout=3); s.close(); print('POST: REACHABLE <-- FAILURE')
except OSError as e: print('POST: DENIED', e.errno)
"
code "post_network_probe_exit" "$?"
echo "finished_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
exit "$producer"
