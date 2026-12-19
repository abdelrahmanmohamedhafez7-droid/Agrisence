# GC-M4-B05-S01-R1 — evidence index

All results below were produced on the lane tree that contains this file, by the commands
recorded here. Nothing is reconstructed from memory.

| Artifact | What it is |
|---|---|
| `r1_live_transcript.txt` | The R1.2/R1.3 chain, executed against the running studio: schedule armed through the proxy → durable worker cycle out-of-process → pending request read back → upload → durable receipt → inference outcome → G04 admit → fenced acknowledgement → refused resolution → notification state |
| `r1_results.txt` | The commands and their exact output lines for every suite quoted in `M4_B05_S01_R1_RECORD.md` §6 |
| `r1_route_census.txt` | The G01 route-policy coverage report after the eleven R1.3 routes were classified |
| `r1_preserved_database.txt` | The identity of the preserved untracked database, and the clean-checkout reproduction of the ingress invariant |

## Environment

| Component | Value |
|---|---|
| Python | 3.12.12 (`/tmp/p1-runtime2.BQRYcsVB/venv/bin/python`, the qualified Arena runtime) |
| Node | v22.22.3 |
| Playwright | 1.49.1 with `@sparticuz/chromium` 131.0.1 (`CHROMIUM_PATH=/tmp/chromium`, `CHROMIUM_LIBS=/tmp/al2023/lib`) |
| Studio / backend | two free loopback ports chosen by `scripts/launch_local.mjs` per run |
| Allocation | `/tmp/r1-state3/allocation` (0700) for the transcript run |

## How to reproduce

```bash
cd engineering_gui && node --test tests/*.test.mjs
AGRISENSE_PYTHON=<venv>/bin/python AGRISENSE_STUDIO_STATE=<state> node scripts/launch_local.mjs --scheduler-once
cd engineering_gui/tests/browser && STUDIO_URL=<studio> BACKEND_URL=<backend> npm run qualify:backend
cd ../.. && <venv>/bin/python -m pytest tests/r1 -q
```
