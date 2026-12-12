# CP02B-R2 local mock — partial, not qualified

This extends the existing loopback fixture adapter; it is NOT a backend, a release, or an acceptance. Python 3.11 and the locked dependencies are required. From this P2 directory:

```sh
python3 -m venv .venv
. .venv/bin/activate                  # Windows: .venv\Scripts\activate
pip install -r mock/requirements.txt
python mock/server.py --host 127.0.0.1 --port 8765
# separate terminal:
curl http://127.0.0.1:8765/mock/health
python conformance/sample_contract_client.py --profile mock --port 8765 --journey all
# stop server with Ctrl-C
```

Health reports `MOCK_ONLY`, contract version `1.0.0`, and `CP02B-R2-PARTIAL`. Bind is restricted to `127.0.0.1`, port 1024–65535; no external network/services. To clear synthetic idempotency state:

```sh
curl -X POST -H 'X-Mock-Reset: reset-local-only' http://127.0.0.1:8765/mock/reset
```

Observed fixtures require `X-Mock-Replay: observed`. Example:

```sh
curl -H 'X-Mock-Replay: observed' http://127.0.0.1:8765/api/v1/health
```

The replay envelope has `environment`, `provenance`, `fixture_id`, and `data`. **Unwrap `data`** for the exact historical response; this is not an actual backend call. The one historical POST is allowed only for the exact recorded invalid request, and replays its 422 without evaluation.

The 27 proposed routes match the index exactly and select the happy fixture by default. For example:

```sh
curl -H 'x-request-id: req-00000001' -H 'authorization: Bearer mock-access-token-0001' http://127.0.0.1:8765/api/v2/farms
```

Responses contain `contract.classification: PROPOSED_MOCK_ONLY`, `production_approved: false`, and `actual_backend_implementation_claim: false`. Optional `X-Mock-Fixture` selects a fixture ID for that route; the submitted path/query/body must match that fixture exactly. Request/response schema validation resolves references offline, enforces calendar-valid UTC timestamps, and rejects unrecognized synthetic scope. Missing/wrong request properties return `INVALID_INPUT`; unsupported or unmatched inputs fail closed, not fabricated. Generic transport errors are local envelopes, not the proposed failure schema; this is an outstanding R2 gap. A control requires `X-Mock-Journey: J3` or `J6` and a matching unit; preplant and open-field ventilation are refused. This header selects synthetic context, not real authority. Mutations only track in-memory idempotency keys; there is no complete state machine or device. `INCONSISTENT_FIXTURE` indicates a known baseline fixture whose requested and returned identity or target disagrees. No fallback to live.

The sample client requires `--profile mock`, uses fixed loopback, and prints health, replay, then six **incomplete read-only journey prefixes**, followed by `INCOMPLETE`; exit 0 means those prefixes ran, not integration success. Staging is rejected. See SCENARIO_MATRIX.md and R2 evidence for gaps and tests.

Flutter may parse only marked mock envelopes with explicit mock profile and must not queue offline commands or infer hardware success. Android emulators normally have host networking indirection, but loopback on a host is not reachable through that alias unless a separately approved, appropriately bound proxy is configured; this server intentionally refuses non-loopback binds. iOS simulators and physical devices have platform-specific network boundaries; do not claim reachability or automatically open networking. No production use.
