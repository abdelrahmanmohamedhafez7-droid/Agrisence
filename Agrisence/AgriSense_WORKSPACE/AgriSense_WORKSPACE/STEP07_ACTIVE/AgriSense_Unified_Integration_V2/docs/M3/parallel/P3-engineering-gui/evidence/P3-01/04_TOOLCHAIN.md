# P3-01 Toolchain Observations

Recorded as measured. No dependency was installed and no canonical environment
was modified.

## 1. Host

| Item | Value |
|---|---|
| OS | Debian GNU/Linux 12 (bookworm) |
| Kernel | `Linux e2b.local 6.1.158+ #1 SMP PREEMPT_DYNAMIC Mon May 11 18:48:24 UTC 2026 x86_64 GNU/Linux` |
| Architecture | x86_64 |
| Working directory | `/home/user/Agrisence` |

## 2. Language runtimes

| Tool | Version | Present |
|---|---|---|
| Python | `3.11.2` | yes |
| Node.js | `v22.22.3` | yes |
| npm | `10.9.8` | yes |
| `git` | (system) | yes |
| `gh` | (system, configured) | yes — not used; no PR/merge authorisation exists |

## 3. Python packages relevant to the backend

All probed with `python3 -c "import …"`:

| Package | Result |
|---|---|
| `fastapi` | **not installed** (`ModuleNotFoundError`) |
| `pydantic` | **not installed** |
| `uvicorn` | **not installed** |
| `httpx` | **not installed** |
| `pytest` | **not installed** |

Consequence: the canonical FastAPI application could not be imported, booted, or
exercised in this environment. No claim of runtime behaviour is made for any
backend route. This is recorded as a limitation, not as a failure of the
repository.

## 4. Browser / headless tooling

`ls /usr/bin | grep -iE 'chrom|firefox|webkit'` → no matches. No Playwright,
Puppeteer, Selenium, or WebKit runtime is present. `node` is available.

Consequence: the A4 prototype was exercised only through its shipped Node
DOM-stub smoke test (`gui_smoke_test.cjs`), which asserts render behaviour
against a stub DOM. It is **not** evidence of real-browser layout, reflow, or
assistive-technology behaviour.

## 5. A4 local run and conformance options (from the A4 README)

Documented commands in `docs/M3/parallel/A4/gui-prototype/README.md`:

```bash
python3 -m http.server 8123 --bind 0.0.0.0 --directory <a4_dir>/gui-prototype
python3 conformance/check_gui_prototype.py <a4_dir> <backend_root>
python3 conformance/check_gui_prototype.py <a4_dir> <backend_root> --self-test
node conformance/tools/gui_smoke_test.cjs <a4_dir>
```

All four were executed against the extracted A4 tree; results are recorded in
`05_FOCUSED_VALIDATION.md`.

## 6. Dependency-installation limits

No package index was reachable through the sanctioned hosts for this task, and
the assignment forbids installing a broad dependency stack merely to complete
discovery. No `pip install`, `npm install`, or framework bootstrap was performed.
The prototype's "no build step, no framework" property was therefore both
documented and observable.

## 7. Sanctioned outbound hosts

`github.com`, `codeload.github.com`, `api.github.com`, `registry.npmjs.org`,
`pypi.org`, `files.pythonhosted.org`. Used only for authenticated Git object
fetching (`github.com` via the configured remote). No package registry was
queried.

## 8. Explicit non-observations

* No ESP32 toolchain, PlatformIO, Arduino-ESP32, or cross-compiler is present or
  probed; firmware compilation is out of scope for P3-01.
* No `mosquitto` broker was started; no MQTT behaviour was exercised.
* No real sensor, actuator, or camera was touched. Physical actuation was not
  attempted and is not authorized.
