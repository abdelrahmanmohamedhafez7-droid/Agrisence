#!/bin/sh
# UX-CP04 live refusals: the cases where the honest answer is "no", captured from the running
# services rather than asserted in prose.
set -e
LANE=/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
OUT="$LANE/docs/M3/central_integration/evidence/m4b05/ux/ux_cp04_live"
JAR=/tmp/cp04-cookies.txt
SAMPLE="$LANE/docs/M3/central_integration/evidence/g06/s02-runtime/artifacts/cucumber-leaf-closeup-plant-disease-symp-1.jpg"
BFF=http://127.0.0.1:5198
FARM=http://127.0.0.1:5197
PY=/tmp/p1-runtime2.BQRYcsVB/venv/bin/python
TOKEN=$(cat /tmp/live_token.txt)

say() { printf '\n===== %s =====\n' "$1"; }

say "23. a crop the registry pins, on the direct path, where the model cannot run here"
curl -sS -X POST "$FARM/api/v1/disease/predict" -H "Authorization: Bearer $TOKEN" \
  -F "file=@$SAMPLE;type=image/jpeg" -F "crop_type=cucumber" -F "setting=greenhouse" \
  | tee "$OUT/23_cucumber_direct_blocker.json"
printf '\n'

say "24. the farms and plots this account may act in"
curl -sS -b "$JAR" "$BFF/api/bff/farms" | tee "$OUT/24_farms.json"
printf '\n'

say "25. a capture that declares a crop the plot is not growing (tomato plot, cucumber claim)"
curl -sS -b "$JAR" -X POST "$BFF/api/bff/captures" \
  -H 'x-notebook-request: 1' -H "Origin: $BFF" \
  -F "file=@$SAMPLE;type=image/jpeg" -F "media_type=image/jpeg" \
  -F "request_id=cam-6aa278b1a66a3539dabf" -F "crop=cucumber" -F "farm=farm-a" -F "plot=plot-1" \
  | tee "$OUT/25_crop_mismatch.json"
printf '\n'

say "26. a capture against a request id that does not exist"
curl -sS -b "$JAR" -X POST "$BFF/api/bff/captures" \
  -H 'x-notebook-request: 1' -H "Origin: $BFF" \
  -F "file=@$SAMPLE;type=image/jpeg" -F "media_type=image/jpeg" \
  -F "request_id=cam-does-not-exist" -F "farm=farm-a" -F "plot=plot-1" \
  | tee "$OUT/26_unknown_request.json"
printf '\n'

say "27. a capture history read for a scope this account does not hold"
curl -sS -b "$JAR" "$BFF/api/bff/captures?farm=farm-b&plot=plot-9" | tee "$OUT/27_foreign_scope.json"
printf '\n'

say "28. acknowledging the alert this run admitted"
ALERT_ID=$("$PY" - "$OUT/13_alerts.json" <<'PYEOF'
import json, sys
rows = json.load(open(sys.argv[1])).get("alerts") or []
print(rows[0]["alertId"] if rows else "")
PYEOF
)
VERSION=$("$PY" - "$OUT/13_alerts.json" <<'PYEOF'
import json, sys
rows = json.load(open(sys.argv[1])).get("alerts") or []
print(rows[0]["version"] if rows and rows[0]["version"] is not None else "")
PYEOF
)
echo "alert: $ALERT_ID version: $VERSION"
curl -sS -b "$JAR" -X POST "$BFF/api/bff/alerts/$ALERT_ID/acknowledge" \
  -H 'Content-Type: application/json' -H 'x-notebook-request: 1' -H "Origin: $BFF" \
  -d "{\"version\":${VERSION:-0}}" | tee "$OUT/28_acknowledge.json"
printf '\n'

say "29. resolving it, when the producer has recorded no recovery"
curl -sS -b "$JAR" -X POST "$BFF/api/bff/alerts/$ALERT_ID/resolve" \
  -H 'Content-Type: application/json' -H 'x-notebook-request: 1' -H "Origin: $BFF" \
  -d "{\"version\":$(( ${VERSION:-0} + 1 ))}" | tee "$OUT/29_resolve_refused.json"
printf '\n'

say "30. the alert summary the page renders"
curl -sS -b "$JAR" "$BFF/api/bff/alerts/summary?farm=farm-a&plot=plot-1" \
  | tee "$OUT/30_alert_summary.json"
printf '\n'

echo "evidence written to $OUT"
