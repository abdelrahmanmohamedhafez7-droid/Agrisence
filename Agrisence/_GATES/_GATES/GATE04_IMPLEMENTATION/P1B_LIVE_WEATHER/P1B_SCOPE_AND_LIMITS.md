# P1B — Live Open-Meteo six-journey verification (read-only)

## Goal
Verify P1A accepted source and weather graph, then verify live Open-Meteo data flow via the six existing M11A scoped HTTP journeys on the user's Windows machine.

## Network and demo location
- Exactly one real HTTPS forecast fetch on successful run: `https://api.open-meteo.com/v1/forecast` (TCP 443). Six journeys share the fetched result through the in-memory 5-minute cache.
- Use **public Cairo city-center example coordinates** (30.0444, 31.2357). Not the user's farm, home, or current location.
- No user location, weather values, or full provider response stored in evidence; only safe status/coverage summaries.
- Provider outages, stale data, partial/missing data are **not** labeled PASS. Diagnostic may report `BLOCKED_PROVIDER_DATA`, which needs investigation or a separately authorized retest; P1A remains accepted.

## Boundaries
- No patches or source modifications; all acceptance critical source hashes verified before and after.
- No new crops, Rule2 weather scores, planting/irrigation clearance, hardware, device commands, or real simulator.
- No disease images or model inference required.
- API initialization database redirected into OS temporary area.
- Only the P1B evidence JSON is saved within the kit, without raw sensor values or exact user locations.
- A successful live provider integration proves network/contract behavior, **not** agricultural validity or accuracy.
