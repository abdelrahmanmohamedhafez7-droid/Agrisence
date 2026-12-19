# GC-M4-B05-S01-R1 — owner local verification (install, launch, exercise)

This supersedes the startup steps of `OWNER_LOCAL_VERIFICATION.md` for anything that changed
in R1. It assumes **nothing** about an Arena sandbox: no `/tmp` runtime, no pre-existing virtual
environment, no pre-provisioned allocation. It is written for Linux and for WSL2 on Windows,
which are the supported local hosts.

Everything runs on one machine, on loopback. No broker, no cloud account, no hardware, no
Flutter toolchain. No credential is ever committed, printed or served to a browser: the local
operator password is generated into a `0600` file and the session token stays inside the studio
proxy.

---

## 1. Install (once)

### 1.1 Node

| Requirement | Check |
|---|---|
| Node.js ≥ 20 | `node -v` |

The studio has **zero runtime dependencies**; `npm install` is only needed for the optional test
suites (`engineering_gui/tests`, `engineering_gui/tests/browser`).

### 1.2 Python and the backend

```bash
cd <checkout>/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
python3 -V                       # 3.12.x
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt      # fastapi, uvicorn, pillow, torch/torchvision, ultralytics
.venv/bin/python -c "import fastapi, uvicorn; print('backend ok')"
```

`python3 -m venv` needs `python3-venv`. On a minimal Debian/Ubuntu or WSL image:

```bash
sudo apt-get update
sudo apt-get install -y python3-venv python3-dev build-essential
```

### 1.3 The approved inference runtime's system libraries (Linux and WSL)

The approved model runtime imports OpenCV/Ultralytics. Without these libraries the *capture
receipt stays durable* but inference honestly reports `MODEL_RUNTIME_UNAVAILABLE`:

```bash
sudo apt-get install -y libgl1 libglib2.0-0
# WSL only, if you also want to run the browser suite inside WSL:
sudo apt-get install -y libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 \
                        libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 \
                        libgbm1 libasound2
```

Check it:

```bash
.venv/bin/python -c "from services.g03.model import ApprovedModelRuntime; ApprovedModelRuntime.open('.'); print('runtime ok')"
```

If that prints `MODEL_RUNTIME_UNAVAILABLE: ... libGL.so.1 ...`, the library in this section is
still missing. That is a host dependency, not a defect: the same 11 G03 domain tests fail at
`e36181b0` on a host without it.

### 1.4 The allocation

The launcher creates and owns it; do not create it by hand.

```text
$AGRISENSE_STUDIO_STATE/            (default: ~/.local/state/agrisense-studio)
  account.json         0600   local operator credential — never in Git, never logged
  farm-locations.json  0600   trusted farm timezones
  allocation/          0700   ← the ONE allocation
    authority.sqlite3          G01 authority        (AGRISENCE_G01_DB)
    agrisense_state.sqlite3    application state    (AGRISENSE_DB_PATH)
    g02*                       durable scheduler    (AGRISENSE_G02_ROOT = the allocation)
    g03/, g04/                 capture and alert state, created by the R1.3 adapters
```

The backend refuses a binding in which either database is *not* a direct child of
`AGRISENSE_G02_ROOT` (`G02_BINDING_MISMATCH`). That is why the layout above is one directory and
not three siblings: it is the R1.2 correction.

---

## 2. Launch

Two modes, and they are not the same thing. Pick deliberately.

### 2.1 MOCK only — no backend at all

```bash
cd engineering_gui
node serve.mjs                 # or: PORT=9000 node serve.mjs
# open http://127.0.0.1:8080
```

Fixtures only. The shell performs no request to any backend, and the SIMULATION and
HARDWARE_MONITORING profiles are reported as unavailable rather than approximated.

### 2.2 SIMULATION — the real backend, the real stores

```bash
cd engineering_gui
AGRISENSE_PYTHON=/path/to/.venv/bin/python node scripts/launch_local.mjs
# optional: --scheduler-once   run exactly one durable worker cycle before handing over
# optional: --mock-only        illustrative only; same as 2.1 with the launcher's own checks
```

The launcher, in order:

1. resolves Python (`AGRISENSE_PYTHON`, then `../.venv`, `./.venv`, `python3` with fastapi+uvicorn);
2. creates the state directory and the `0700` allocation;
3. provisions the local operator (`scripts/dev_account.py --allocation <allocation>`) — a random
   password, `0600`, no secret in the repository;
4. installs the durable scheduler schema (`python -m services.g02 --root <allocation>
   --environment broker --install`, idempotent);
5. starts uvicorn on a free loopback port with `AGRISENCE_G01_DB`, `AGRISENSE_DB_PATH`,
   `AGRISENSE_G02_ROOT` and `AGRISENSE_G02_ENV=broker` all pointing at that one allocation;
6. starts the studio, which proxies `/api/**` with the R1.1 allowlist and attaches the session
   server-side.

It prints three lines worth keeping:

```text
[studio] Engineering Studio:  http://127.0.0.1:<studio>
[studio] Backend (proxied):   http://127.0.0.1:<backend>
[studio] Durable worker:      python -m services.g02 --root <allocation> --environment broker --once
```

Stop with `Ctrl+C`; both processes are stopped and nothing is left listening.

### 2.3 If the studio refuses to start or the profile looks unavailable

| Symptom | Cause | Fix |
|---|---|---|
| `no Python interpreter with fastapi+uvicorn was found` | no venv the launcher can see | create `.venv` next to the lane, or set `AGRISENSE_PYTHON` |
| SIMULATION unavailable with `AGRISENSE_API_ORIGIN is not set` | you started `node serve.mjs` directly | use `scripts/launch_local.mjs` |
| shell says `backend: "refused"` | `AGRISENSE_API_ORIGIN` is not `http://` loopback with an explicit port | it is refused on purpose; point it at `http://127.0.0.1:<port>` |
| `503 G02_BINDING_MISMATCH` | the two databases are not inside `AGRISENSE_G02_ROOT` | use the launcher allocation; do not hand-roll sibling directories |
| `503 G02_SCHEMA_NOT_INSTALLED` | the scheduler schema was never installed | `python -m services.g02 --root <allocation> --environment broker --install` |
| a `403 PROXY_ROUTE_NOT_ALLOWED` in the action log | the studio does not forward that route | intentional (R1.1); the allowlist is `engineering_gui/lib/proxy_policy.mjs` |

---

## 3. Exercise the R1 corrections (about ten minutes)

Open the studio, choose **SIMULATION**, and confirm `#profile-banner` names the backend.

### 3.1 The proxy (R1.1)

```bash
# a route the studio does not offer: refused, and nothing reaches the backend
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:<studio>/api/v1/admin/export
# → 403
curl -s -H 'origin: http://evil.example' http://127.0.0.1:<studio>/api/v1/g01/me
# → {"refused":"PROXY_ORIGIN_NOT_LOOPBACK",...}
```

### 3.2 The scheduler (R1.2)

```bash
curl -s http://127.0.0.1:<studio>/api/v1/g02/scheduler/status | head -c 300
# → 200 with contract g02-scheduler-http/1, schedules/workers/camera_requests
```

### 3.3 Capture: request → upload → receipt → inference (R1.3)

1. Diagnostics page: the scheduler status row is **implemented** and lists the durable state.
2. Arm a camera schedule (the studio offers the route; it never executes it):

```bash
curl -s -X POST -H 'content-type: application/json' http://127.0.0.1:<studio>/api/v1/g02/scheduler/schedules \
  -d '{"schedule_id":"sch-local-camera","job_family":"camera.capture.request","interval_s":300,
       "mode":"automate","due_in_s":0,"farm":"Riverside","plot":"p1",
       "payload":{"scope":{"farm":"Riverside","plot":"p1"}}}'
```

3. Run the worker, **outside the GUI** — this is the point of R1.2:

```bash
.venv/bin/python -m services.g02 --root <allocation> --environment broker --once
```

4. Camera page → **List pending requests**: a `pending_consumer` request appears with
   `consumer_state: UNAVAILABLE` (no physical camera). The page says so.
5. Choose a JPEG and press **Upload against the selected request**: G03 returns a durable
   receipt (`evidence_tier: DURABLE_UPLOAD_RECEIPT`, `physical_capture_claimed: false`).
6. Press **Run the registered inference job**: either `completed` with the model's own label, or
   `unavailable · MODEL_RUNTIME_UNAVAILABLE` if §1.3 is not installed. It never invents a label.

### 3.4 Alerts (R1.3)

1. Alerts page → **Sync from durable producers**: `admitted` is non-empty when the capture
   degraded (which it does on a host without the runtime); G04 re-read the receipt itself.
2. **Refresh alerts** → the S2 `inference_degraded` alert with its scope.
3. **Acknowledge the selected alert** → `ACKNOWLEDGED` with a bumped `state_version`; a second
   acknowledgement with the old version is refused `STATE_CONFLICT`.
4. A resolution is refused `NO_RECOVERY_EVENT` unless the producer recorded a durable recovery.
   That is the contract, not a limitation of the studio.

### 3.5 The preserved database (R1.4)

```bash
sha256sum data/agrisense_state.sqlite3
# 3bd8b718be6b85579c1645f92023d1b9bddabf07282eb295b9dd8be390ed9d4d
.gitignore does not ignore data/: the file is untracked and must stay that way.
```

The invariant "ingress never creates the repository database" is reproduced in a clean checkout:

```bash
cd /path/to/clean-checkout-of-e36181b0
.venv/bin/python -m pytest tests/test_f02_b4_ingest.py -q      # 41 passed
```

In a workspace where the file is preserved, the same suite reports 40 passed / 1 failed: the
failing test asserts the file's *absence*. Preserve the file; read that failure as the artifact
it is.

---

## 4. Tests

```bash
cd engineering_gui
node --test tests/*.test.mjs                     # 205 (12 of them are the R1.1 proxy controls)

# browser qualification needs a RUNNING allocation (2.2) and its two ports
CHROMIUM_PATH=... STUDIO_URL=http://127.0.0.1:<studio> BACKEND_URL=http://127.0.0.1:<backend> \
  npm --prefix tests/browser run qualify:backend  # 25

cd ..
.venv/bin/python -m pytest tests/r1 -q                                   # 27
.venv/bin/python -m pytest tests/r1 tests/g01/test_route_coverage.py \
    tests/g02/test_g02_s02_api.py tests/g04 -q                           # 157
```

Do not run the whole `pytest tests` tree on a working host: several suites are long-lived
soak-style checks and are not part of this increment.
