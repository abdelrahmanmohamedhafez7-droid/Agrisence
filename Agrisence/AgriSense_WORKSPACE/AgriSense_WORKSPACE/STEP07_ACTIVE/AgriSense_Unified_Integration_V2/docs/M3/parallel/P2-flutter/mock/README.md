# CP02B-R2A loopback synthetic mock — qualified for the 27 proposed contracts, R2 not complete

This is the single loopback mock adapter `mock/server.py` (version `2.0.0`). It is NOT a backend, a release, an acceptance or a hardware interface. Python 3.11 and the locked dependencies are required. From this P2 directory:

```sh
python3 -m venv .venv
. .venv/bin/activate                  # Windows: .venv\Scripts\activate
pip install -r mock/requirements.txt
python mock/server.py --host 127.0.0.1 --port 8765
# separate terminal:
curl http://127.0.0.1:8765/mock/health
python conformance/catalog_runner_cp02b_r2a.py       # all 263 fixtures over HTTP + 9 observed replays
python conformance/validate_cp02b_r2a.py            # 19 semantic negative controls
```

Health reports `MOCK_ONLY`, `checkpoint: P2_CP02B_R2A_MOCK_CONTRACT_QUALIFICATION`, the protocol schema id, `production_approved: false` and `live_fallback: false`. Bind is restricted to `127.0.0.1` and a port from 1024 to 65535; any other bind refuses to start. No external network, service, database or device is contacted. To clear synthetic idempotency state:

```sh
curl -X POST -H 'X-Mock-Reset: reset-local-only' http://127.0.0.1:8765/mock/reset
```

## Contract responses

The 27 proposed routes match `contracts/proposed/contract-index.json` exactly: method dispatch, parameterised path matching, typed query validation, required headers and body/no-body enforcement are all checked before a fixture is selected. Success and pending responses carry `contract.classification: PROPOSED_MOCK_ONLY`, `production_approved: false` and `actual_backend_implementation_claim: false`.

```sh
curl -H 'x-request-id: req-00000001' -H 'authorization: Bearer mock-access-token-0001' \
  http://127.0.0.1:8765/api/v2/farms
```

Deterministic fixture selection: the adapter fills only *omitted optional* query parameters from the recorded happy-path request, then selects the first matching fixture in the fixed order `success`, `pending`, `failure`, `unavailable` by fixture id. Optional `X-Mock-Fixture` selects one fixture explicitly; the submitted path, query, body and authorization must equal that fixture exactly, otherwise the request is refused rather than answered with a different payload.

## Order of checks and the refusals they produce

1. Transport: body length limit 1 MiB, `Transfer-Encoding` refused, `application/json` required, JSON must parse.
2. `authentication_required` contracts: `Bearer mock-access-token-0001` only.
3. Request schema (`schemas/proposed/<contract>/{request,no-body}.json`): path parameters, query types and body, with a property-level pointer such as `/body/identifier`.
4. Farm/unit scope: catalogue farms and units, `farm-nile-delta-01`, `unit-greenhouse-01`, `unit-open-field-01` authorized; `farm-other-99`, `farm-fayoum-02`, `unit-other-99` refused.
5. Referential identifiers: identifiers unknown to any recorded positive fixture are refused instead of being answered with a payload for a different resource.
6. Actuation context: `X-Mock-Journey: J3` with `unit-open-field-01` or `J6` with `unit-greenhouse-01`; `J1`, `J2`, `J4`, `J5` refuse actuation and an open-field unit refuses window ventilation. This header selects synthetic context, not real authority.
7. Idempotency: a repeated key with the same operation is `DUPLICATE_OPERATION`, a repeated key with a different operation is `CONFLICT`.

Every refusal after step 2 is returned in the **contract's own** `failure` or `unavailable` schema and is validated before it is sent; a code the contract does not declare is never emitted, and no invalid operation returns `200`. Unresolved protocol failures (unknown route, wrong method, unknown fixture, request/fixture mismatch, replay mode required, replay mismatch, reset denied, framing, malformed body, internal fixture defect) use the separate versioned schema `urn:agrisense:p2:mock:protocol-error:1.0.0` in `mock/protocol-error-schema.json`. They are never presented as contract errors. No secret, filesystem path or exception text is returned.

## Observed replays

Observed fixtures require `X-Mock-Replay: observed` and the exact recorded request:

```sh
curl -H 'X-Mock-Replay: observed' http://127.0.0.1:8765/api/v1/health
```

The replay envelope has `environment`, `provenance: OBSERVED_CURRENT_FIXTURE_REPLAY`, `fixture_id`, `production_approved: false` and `data`. **Unwrap `data`** for the exact historical response; this is not a backend call. The one historical POST is allowed only for the exact recorded invalid request and replays its 422 without evaluation.

## Boundaries

Mutations only track in-memory idempotency keys; there is no state machine, no device and no physical actuation. No fallback to a live backend exists, and none can be enabled by a header. Flutter may parse only marked mock envelopes with an explicit mock profile and must not queue offline commands or infer hardware success. Android emulators normally have host networking indirection, but loopback on a host is not reachable through that alias unless a separately approved, appropriately bound proxy is configured; this server intentionally refuses non-loopback binds. iOS simulators and physical devices have platform-specific network boundaries; do not claim reachability or automatically open networking. No production use, no real credentials, no owner database.

## Qualification state

`263` synthetic fixtures were exercised over loopback HTTP: `255` matched the recorded outcome, `8` recorded refusals that a deterministic adapter cannot derive from the request are replayed with an explicit fixture and a stated reason, `0` failed, and `263` responses were schema-validated. `9/9` observed fixtures replayed with exact payload equality, and `19/19` semantic negative controls pass. **R2 is not complete**: the six journeys are still read-only prefixes and R2B journey lifecycle qualification is outstanding. See `evidence/cp02b-r2a/` and `SCENARIO_MATRIX.md`.
