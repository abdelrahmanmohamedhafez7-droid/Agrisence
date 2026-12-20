#!/bin/sh
# UX-CP04-B: a *successful* durable capture on a real, unexpired request, and the analysis the
# farm settles for it. The schedule is revised to one minute so a fresh request can be produced
# by the real worker during the evidence run; nothing is hand-written into the store.
set -e
LANE=/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
OUT="$LANE/docs/M3/central_integration/evidence/m4b05/ux/ux_cp04_live"
JAR=/tmp/cp04-cookies.txt
SAMPLE="$LANE/docs/M3/central_integration/evidence/g06/s02-runtime/artifacts/cucumber-leaf-closeup-plant-disease-symp-1.jpg"
BFF=http://127.0.0.1:5198
PY=/tmp/p1-runtime2.BQRYcsVB/venv/bin/python
FARM=farm-a
PLOT=plot-1

say() { printf '\n===== %s =====\n' "$1"; }

say "15. revise the schedule to one minute (still a request producer)"
curl -sS -b "$JAR" -X POST "$BFF/api/bff/captures/schedules" \
  -H 'Content-Type: application/json' -H 'x-notebook-request: 1' -H "Origin: $BFF" \
  -d "{\"farm\":\"$FARM\",\"plot\":\"$PLOT\",\"intervalMinutes\":1}" \
  | tee "$OUT/15_schedule_one_minute.json"
printf '\n'

say "16. wait for the schedule to fall due, then let the real worker run one cycle"
sleep 70
cd "$LANE"
LD_LIBRARY_PATH=/tmp/p1-runtime2.BQRYcsVB/deps/lib "$PY" -m services.g02 \
  --root /tmp/ux-cp01-notebook/allocation --environment broker \
  --worker-id cp04-evidence-worker --once > "$OUT/16_worker_cycle_two.txt" 2>&1 || true
tail -6 "$OUT/16_worker_cycle_two.txt"

say "17. the request the worker produced for this cycle"
curl -sS -b "$JAR" "$BFF/api/bff/capture-requests?farm=$FARM&plot=$PLOT" \
  | tee "$OUT/17_capture_requests.json"
printf '\n'

REQUEST_ID=$("$PY" - "$OUT/17_capture_requests.json" "$OUT/03_schedules_before.json" <<'PYEOF'
import json, sys
rows = json.load(open(sys.argv[1])).get("requests") or []
# newest first: the request this cycle produced is the most recent one
rows = sorted(rows, key=lambda row: row.get("requestedAtUtc") or "", reverse=True)
print(rows[0].get("requestId") if rows else "")
PYEOF
)
echo "request: $REQUEST_ID"

say "18. upload the operator's frame against the fresh request"
curl -sS -b "$JAR" -X POST "$BFF/api/bff/captures" \
  -H 'x-notebook-request: 1' -H "Origin: $BFF" \
  -F "file=@$SAMPLE;type=image/jpeg" -F "media_type=image/jpeg" \
  -F "request_id=$REQUEST_ID" -F "farm=$FARM" -F "plot=$PLOT" \
  | tee "$OUT/18_upload_receipt.json"
printf '\n'

CAPTURE_ID=$("$PY" - "$OUT/18_upload_receipt.json" <<'PYEOF'
import json, sys
print(json.load(open(sys.argv[1])).get("captureId") or "")
PYEOF
)
echo "capture: $CAPTURE_ID"

say "19. settle the registered inference job on that capture"
curl -sS -b "$JAR" -X POST "$BFF/api/bff/captures/$CAPTURE_ID/inference" \
  -H 'x-notebook-request: 1' -H "Origin: $BFF" | tee "$OUT/19_inference.json"
printf '\n'

say "20. the capture's own durable status"
curl -sS -b "$JAR" "$BFF/api/bff/captures/$CAPTURE_ID" | tee "$OUT/20_capture_status.json"
printf '\n'

say "21. duplicate delivery of the same frame against the same request"
curl -sS -b "$JAR" -X POST "$BFF/api/bff/captures" \
  -H 'x-notebook-request: 1' -H "Origin: $BFF" \
  -F "file=@$SAMPLE;type=image/jpeg" -F "media_type=image/jpeg" \
  -F "request_id=$REQUEST_ID" -F "farm=$FARM" -F "plot=$PLOT" \
  | tee "$OUT/21_duplicate_upload.json"
printf '\n'

say "22. the scope's durable capture history now"
curl -sS -b "$JAR" "$BFF/api/bff/captures?farm=$FARM&plot=$PLOT&limit=10" \
  | tee "$OUT/22_capture_history.json"
printf '\n'

echo "evidence written to $OUT"
