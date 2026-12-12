# Environment boundary (partial)

`mock` uses explicit loopback configuration and mock envelope decoding. `approved_staging_candidate` requires a separately authorized TLS endpoint, verified contract, scope and authentication; this package contains no approved staging configuration. Never fall back silently from staging to mock. No production mutations are permitted. The two profiles must have distinct transport decoders; the current mock replay is not interchangeable with a live DTO.
