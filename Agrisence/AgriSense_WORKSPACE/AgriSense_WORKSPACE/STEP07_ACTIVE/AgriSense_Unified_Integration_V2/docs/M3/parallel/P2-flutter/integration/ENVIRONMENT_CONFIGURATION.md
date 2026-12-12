# Environment configuration — mock and approved-staging-candidate profiles (CP02B-R3)

**Status: NOT ACCEPTED.** R3 candidate document. Proposed exchanges are `MOCK_ONLY`; current-route payloads are `CURRENT_OBSERVED` or `CURRENT_SOURCE_DERIVED`; no production eligibility is claimed and no staging or production host was contacted.

Two profiles exist. Exactly one is active per build. There is no third "auto" mode, no live→mock fallback, and no code path that upgrades a build from one profile to the other at runtime.

| Profile | Status | Endpoint | Purpose |
|---|---|---|---|
| `mock` | available now | `http://127.0.0.1:8765` (loopback only) | development against the synthetic mock; both current-route and proposed-contract behaviour is simulated locally where possible |
| `approved_staging_candidate` | **unavailable** | none | reserved until General Central supplies an approved endpoint, contract version, authentication scheme and scope |

No real backend, staging or production request was made in CP02B-R3, and none may be made from this package.

## 1. Example configuration (no secrets)

```jsonc
// config/development.mock.json — safe to commit: contains no credential.
{
  "profile": "mock",
  "contractProfile": "PROPOSED_MOCK_ONLY",
  "baseUrl": "http://127.0.0.1:8765",
  "pinnedContractVersion": "1.0.0",
  "pinnedSchemaVersion": "1.0.0",
  "requestTimeoutSeconds": 20,
  "pageSize": 50,
  "mock": {
    "mode": "scenario",
    "journey": null,
    "showProfileBanner": true
  },
  "logging": { "level": "info", "redactAllowlistOnly": true }
}
```

The mock access token is the synthetic constant `mock-access-token-0001`. It is not a credential, it authenticates nothing outside the loopback mock, and it must never appear in a production or staging configuration. The staging candidate deliberately has **no** credential field: an approved credential arrives later through secure storage, never through a committed file, an environment variable baked into a build, or a chat message.

## 2. Running the mock

```sh
cd <P2>/mock
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python mock/server.py --host 127.0.0.1 --port 8765           # mode label: both
python mock/server.py --host 127.0.0.1 --port 8765 --mode scenario
curl -s http://127.0.0.1:8765/mock/health | python3 -m json.tool
```

`--host` must be `127.0.0.1` and `--port` 1024–65535; anything else refuses to start. `--mode` only changes the advertised label in `/mock/health`; the effective mode is negotiated per request.

## 3. Mock mode headers (exact)

| Header | Values | Effect |
|---|---|---|
| `X-Mock-Mode` | `replay` (default) \| `scenario` | replay reproduces a recorded synthetic fixture; scenario derives the response from synthetic state |
| `X-Mock-Journey` | `J1`…`J6` | names the journey context used for product rules (pre-planting never actuates, open field never vents) |
| `X-Mock-Fixture` | `<contract>__<variant>__<case>` | replay-mode only; **refused** in scenario mode (`422 FIXTURE_INPUT_MISMATCH`) |
| `X-Mock-Scenario` | `apply-local-only` | required to change synthetic state |
| `X-Mock-Reset` | `reset-local-only` | required to reset |
| `X-Request-Id` | any short string | echoed as `request_id`; required by every proposed contract |
| `X-Idempotency-Key` | any short string | required on mutations; repeat with the same key to observe `DUPLICATE_OPERATION` |

An unregistered `X-Mock-Mode` value is refused, not downgraded.

## 4. Replay versus scenario behaviour

- **Replay** answers with the recorded synthetic fixture for the contract, provided the submitted path, query, body and headers equal the recorded request. It proves determinism, not authorization or lifecycle.
- **Scenario** answers from synthetic state: sessions, roles, membership, farm/unit scope, operation lifecycles, captures, receipts, jobs, alerts, scheduler. Refusals are state-derived and expressed only with codes the addressed contract declares.
- Both label every response `MOCK_ONLY` / `PROPOSED_MOCK_ONLY` with `production_approved: false`. Neither is a backend.

## 5. State control and reset semantics

```sh
# apply a documented precondition (local to the mock process)
curl -s -X POST http://127.0.0.1:8765/mock/scenario/state \
  -H 'X-Mock-Scenario: apply-local-only' -H 'Content-Type: application/json' \
  -d '{"precondition":"membership-suspended"}'

# reset everything, including mock-local idempotency records
curl -s -X POST http://127.0.0.1:8765/mock/reset -H 'X-Mock-Reset: reset-local-only'
```

Preconditions: `default`, `membership-suspended`, `credential-rotated`, `session-expired`, `session-revoked`, `session-other-owner`, `alert-foreign-owner`, `farmer-role`.

Reset is local-only: it restores the synthetic accounts, sessions, operations, windows, captures, uploads, jobs, alerts, scheduler, counters and timeline inside the process and forgets idempotency fingerprints. It touches nothing outside the process, never a database and never a device. A reset mid-test is therefore safe, and tests must reset at the start of every scenario rather than rely on ordering.

## 6. Networking per platform

| Platform | Loopback rule | What the team must do |
|---|---|---|
| Desktop (Linux/macOS/Windows) | `127.0.0.1:8765` reachable directly | run the mock locally; that is the supported development path |
| Android emulator | `127.0.0.1` is the **emulator**, not the host | either run the mock inside the emulator's network namespace (not supported by this package) or configure a separately approved, explicitly bound proxy. `10.0.2.2` maps to the host, but this server refuses non-loopback binds, so a host-side mock on `10.0.2.2` is **not** provided |
| iOS simulator | shares the host loopback on macOS | `127.0.0.1` generally works; verify per macOS version |
| Physical devices (Android/iOS) | no route to the developer machine's loopback | not qualified. No port forwarding, reverse tethering or tunnel is authorised by this package |

Consequence: mobile-on-device development against this mock is **not** qualified. Do not claim reachability that was not measured, and do not weaken the loopback bind to make a device work.

## 7. Approved remote endpoints (future)

When General Central supplies an approved endpoint:

- HTTPS only; TLS certificate validation **on**; no pinning bypass, no `badCertificateCallback` that returns true, no `HttpOverrides` that disables verification.
- The host must be in the approved allowlist for the build; unknown hosts are refused at startup, not at request time.
- Credentials live in the platform keystore (`flutter_secure_storage`: Keychain / EncryptedSharedPreferences) with an access-group/scoped-storage policy agreed with the team; refresh tokens are rotated on use.
- The contract profile switches to `CURRENT_AND_PROPOSED` only when the endpoint serves the pinned contract version; otherwise the app refuses to start (`VersionIncompatible`).
- The mock profile must be impossible to select in a release build: compile-time flag plus a startup assertion that the base URL is loopback.

## 8. Contract version compatibility

- Pins: `contractVersion = 1.0.0`, `schemaVersion = 1.0.0`, `contractProfile = PROPOSED_MOCK_ONLY` for the mock; the staging candidate pins the version Central approves.
- Every response is checked (`integration/FLUTTER_ADAPTER_CONTRACT.md` §6). A mismatch discards the payload and shows "this build expects 1.0.0, the service answered X".
- Missing features are not errors: a contract the build knows but the service does not answer with `404`/`UNSUPPORTED_CAPABILITY` disables that feature with a reason, and the rest of the screen still works.
- A newer build with an older service is treated the same way as an older build with a newer service: refuse, explain, do not degrade silently.

## 9. Secure storage and redaction

- Tokens: secure storage only. No `SharedPreferences`, no plain file, no log line, no crash report field.
- Logs: contract id, path template, status, declared code, correlation id, duration. Never headers, tokens, image bytes or free-text notes.
- Crash reporting (if ever added): must be configured to strip the request body and headers before upload, and must be approved separately.

## 10. Profile visibility and switching

- Debug builds show a persistent banner: `MOCK — synthetic data, no physical effect` or `STAGING CANDIDATE — NOT PRODUCTION`.
- Switching profiles requires a restart and an explicit developer action; it is not reachable from a normal user flow.
- A profile switch clears the scoped read cache, the session and the secure token store.

## 11. What is explicitly not provided here

- No staging or production URL, certificate, credential or client id.
- No MQTT broker, database, model server or device access.
- No mobile connectivity qualification, no device farm, no VPN or tunnel instructions.
- No fallback path of any kind between profiles.

## 12. Checklist for the Flutter team before any real-endpoint work

1. Mock profile runs on a desktop host; all six journeys replay with the same ordering as `integration/API_INTEGRATION_SEQUENCES.md`.
2. The profile banner and the contract profile are visible in debug builds.
3. `VersionIncompatible` is reachable in a test by pinning a wrong version.
4. Secure storage holds the mock token only in the mock profile, and no token is printed at `info` level.
5. A build with the staging candidate profile refuses to start without an approved endpoint and credential — that refusal is a passing test, not a bug.
