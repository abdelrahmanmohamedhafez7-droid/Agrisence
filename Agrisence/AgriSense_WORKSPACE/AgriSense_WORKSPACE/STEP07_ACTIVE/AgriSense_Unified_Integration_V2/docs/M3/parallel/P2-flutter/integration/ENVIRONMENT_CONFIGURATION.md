# Environment boundary (partial)

`mock` uses explicit loopback configuration and mock envelope decoding. `approved_staging_candidate` requires a separately authorized TLS endpoint, verified contract, scope and authentication; this package contains no approved staging configuration. Never fall back silently from staging to mock. No production mutations are permitted. The two profiles must have distinct transport decoders; the current mock replay is not interchangeable with a live DTO.

## CP02B-R2 partial local mock

Use the locked setup, commands, example request, reset, replay unwrapping, JSON/error behavior and emulator cautions in `../mock/README.md`. Client profile must be explicitly `mock`; staging/non-loopback execution is rejected, never silently downgraded. Server is loopback-only, with no backend, MQTT, model or physical devices. The six JSON sequences are incomplete context prefixes, not full journeys. Generic error envelopes, scenario/state coverage and mobile networking qualification remain open. This is development-only and grants no production approval.
