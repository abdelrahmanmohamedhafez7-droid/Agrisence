#!/bin/sh
# UX-CP04 live evidence, taken through the running BFF (port 5198) and the farm (port 5197).
#
# Every value below is the service's own answer: nothing here is composed by the script, and
# the only thing it chooses is which scope, which frame and which interval to ask about.
set -e
LANE=/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
EVID="$LANE/docs/M3/central_integration/evidence/m4b05/ux"
OUT="$EVID/ux_cp04_live"
JAR=/tmp/cp04-cookies.txt
SAMPLE="$LANE/docs/M3/central_integration/evidence/g06/s02-runtime/artifacts/cucumber-leaf-closeup-plant-disease-symp-1.jpg"
BFF=http://127.0.0.1:5198
PY=/tmp/p1-runtime2.BQRYcsVB/venv/bin/python
FARM=farm-a
PLOT=plot-1

mkdir -p "$OUT"
rm -f "$JAR"

say() { printf '\n===== %s =====\n' "$1"; }

say "0. session (real credentials, through the BFF's own login route)"
PASSWORD=$("$PY" -c "import json;print(json.load(open('/tmp/ux-cp01-notebook/account.json'))['password'])")
curl -sS -c "$JAR" -X POST "$BFF/api/bff/session" \
  -H 'Content-Type: application/json' -H 'x-notebook-request: 1' -H "Origin: $BFF" \
  -d "{\"username\":\"owner\",\"password\":\"$PASSWORD\"}" | tee "$OUT/01_session.json"
printf '\n'

say "1. crop sessions for the scope (the crop is the farm's, not the page's)"
curl -sS -b "$JAR" "$BFF/api/bff/crop-sessions?farm=$FARM&plot=$PLOT" | tee "$OUT/02_crop_sessions.json"
printf '\n'

say "2. capture schedule before any change"
curl -sS -b "$JAR" "$BFF/api/bff/captures/schedules?farm=$FARM&plot=$PLOT" \
  | tee "$OUT/03_schedules_before.json"
printf '\n'

say "3. save a 15-minute capture schedule (a request producer, not a camera)"
curl -sS -b "$JAR" -X POST "$BFF/api/bff/captures/schedules" \
  -H 'Content-Type: application/json' -H 'x-notebook-request: 1' -H "Origin: $BFF" \
  -d "{\"farm\":\"$FARM\",\"plot\":\"$PLOT\",\"intervalMinutes\":15}" \
  | tee "$OUT/04_schedule_saved.json"
printf '\n'

say "4. the durable worker's own pass (real G02 worker, one cycle, live allocation)"
cd "$LANE"
LD_LIBRARY_PATH=/tmp/p1-runtime2.BQRYcsVB/deps/lib "$PY" -m services.g02 \
  --root /tmp/ux-cp01-notebook/allocation --environment broker \
  --worker-id cp04-evidence-worker --once > "$OUT/05_worker_cycle.txt" 2>&1 || true
tail -25 "$OUT/05_worker_cycle.txt"

say "5. capture requests the worker produced"
curl -sS -b "$JAR" "$BFF/api/bff/capitalise" >/dev/null 2>&1 || true
curl -sS -b "$JAR" "$BFF/api/bff/capture-requests?farm=$FARM&plot=$PLOT" \
  | tee "$OUT/06_capture_requests.json"
printf '\n'

REQUEST_ID=$("$PY" - "$OUT/06_capture_requests.json" <<'PYEOF'
import json, sys
rows = json.load(open(sys.argv[1])).get("requests") or []
waiting = [row for row in rows if row.get("state") in ("pending_consumer", "requested", "open")]
print((waiting or rows or [{}])[0].get("requestId") or "")
PYEOF
)
echo "request to upload against: ${REQUEST_ID:-<none>}"

say "6. upload the operator's frame against that request, then settle its inference job"
if [ -n "$REQUEST_ID" ]; then
  curl -sS -b "$JAR" -X POST "$BFF/api/bff/captures" \
    -H 'x-notebook-request: 1' -H "Origin: $BFF" \
    -F "file=@$SAMPLE;type=image/jpeg" -F "media_type=image/jpeg" \
    -F "request_id=$REQUEST_ID" -F "farm=$FARM" -F "plot=$PLOT" \
    | tee "$OUT/07_upload_receipt.json"
  printf '\n'
  CAPTURE_ID=$("$PY" - "$OUT/07_upload_receipt.json" <<'PYEOF'
import json, sys
print(json.load(open(sys.argv[1])).get("captureId") or "")
PYEOF
)
  echo "capture: $CAPTURE_ID"
  if [ -n "$CAPTURE_ID" ]; then
    curl -sS -b "$JAR" -X POST "$BFF/api/bff/captures/$CAPTURE_ID/inference" \
      -H 'x-notebook-request: 1' -H "Origin: $BFF" | tee "$OUT/08_inference.json"
    printf '\n'
    curl -sS -b "$JAR" "$BFF/api/bff/captures/$CAPTURE_ID" | tee "$OUT/09_capture_status.json"
    printf '\n'
  fi
fi

say "7. direct analysis of the same frame (durable: false), through the crop-specific endpoint"
curl -sS -b "$JAR" -X POST "$BFF/api/bff/analysis/direct" \
  -H 'x-notebook-request: 1' -H "Origin: $BFF" \
  -F "file=@$SAMPLE;type=image/jpeg" -F "farm=$FARM" -F "plot=$PLOT" -F "setting=greenhouse" \
  | tee "$OUT/10_direct_analysis.json"
printf '\n'

say "8. durable capture history for the scope"
curl -sS -b "$JAR" "$BFF/api/bff/captures?farm=$FARM&plot=$PLOT&limit=10" \
  | tee "$OUT/11_capture_history.json"
printf '\n'

say "9. alert sync from the producers' own records"
curl -sS -b "$JAR" -X POST "$BFF/api/bff/alerts/sync" \
  -H 'Content-Type: application/json' -H 'x-notebook-request: 1' -H "Origin: $BFF" \
  -d "{\"farm\":\"$FARM\",\"plot\":\"$PLOT\"}" | tee "$OUT/12_alert_sync.json"
printf '\n'

say "10. the alert list it produced"
curl -sS -b "$JAR" "$BFF/api/bff/alerts?farm=$FARM&plot=$PLOT" | tee "$OUT/13_alerts.json"
printf '\n'

say "11. what the schedule looks like now (requests pending, worker evidence)"
curl -sS -b "$JAR" "$BFF/api/bff/captures/schedules?farm=$FARM&plot=$PLOT" \
  | tee "$OUT/14_schedules_after.json"
printf '\n'

echo "evidence written to $OUT"
