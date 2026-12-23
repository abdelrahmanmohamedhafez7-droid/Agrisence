import sys, json; sys.path.insert(0, sys.argv[1] + "/scripts/ux_cp03"); import demo_feed as d, os
from datetime import datetime, timezone, timedelta
base, first, last, anchor = sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), datetime.fromisoformat(sys.argv[5])
tok = os.environ["AGRISENCE_TRUSTED_ADAPTER_TOKEN"]
for i in range(first, last):
    t = anchor + timedelta(minutes=5 * i)
    r = {"timestamp": t.isoformat().replace("+00:00", "Z"), "features": {"Tair": round(25.0 + .2 * i, 2), "Rhair": round(68 - .3 * i, 2), "CO2air": 520.0 + i, "Iglob": 300.0 + 4 * i, "VentLee": 0.0, "Ventwind": 0.0}, "external": {"Tout": 21.0, "Rhout": 58.0, "Windsp": 2.4, "Rain": 0.0}}
    a = d.post(base, tok, "farm-a", "plot-1", r); print(r["timestamp"], {k: a.get(k) for k in ("status", "readings_received", "readings_required", "ready")})
