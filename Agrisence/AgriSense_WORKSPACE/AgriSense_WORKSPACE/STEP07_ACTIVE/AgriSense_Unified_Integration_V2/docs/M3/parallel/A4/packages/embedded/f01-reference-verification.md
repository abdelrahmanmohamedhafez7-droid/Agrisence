# F01 JCS / SHA-256 Reference Verification (A4-03)

Status: REFERENCE_OFFLINE_ONLY. This document records how the embedded lane
re-verifies the accepted F01 canonicalization/integrity references WITHOUT
creating a second canonicalization authority. Three independent reuse paths
are documented; all three ran offline against the frozen baseline
`d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`.

## 1. Authority chain (no new JCS implementation)

| Layer | Authority | Reuse mode |
|---|---|---|
| Canonicalization spec | RFC 8785 (JSON Canonicalization Scheme) | Cited, never reimplemented |
| Reference implementation | cyberphone/json-canonicalization `node-es6/canonicalize.js` @ commit `32a48195b9b20fe67b1795e39e4509f14d860b45` (sha256 `f9f498b55c99eefe348c99018ddcfe08efa6f7ff96b9ba9dce4b7090b33c4438`), fetched via GitHub codeload to lane-isolated `/tmp` | Pinned reference, NOT vendored into the repo |
| Python JCS library | `rfc8785` PyPI package (the same library family the backend validator imports) | Installed in a lane-isolated venv (`/tmp/a4-venv`), never into the repo |
| Backend validator | `iot/f01_contracts.py` (sha256 `2798037d…`, read-only) | Loaded by file path; its JCS use is the authority for digest semantics |
| Vector verifiers | `contracts/f01/vectors/{v1,v2}/verify-node.cjs` (sha256 `c9eebde2…`, both identical) | Run as-is from the backend root |

A4 writes NO canonicalization code of its own. Every digest below comes from
one of the authorities above.

## 2. Node verifier re-run at this baseline (evidence)

Recorded in `evidence/a4-03/node-vector-verification.txt` (run 2026-12-02,
node v22.22.3):

```
v1: 47 canonical byte and SHA-256 comparisons passed; 7 malformed raw cases not tested by JSON.parse
v2: 51 canonical byte and SHA-256 comparisons passed; 3 malformed raw cases not tested by JSON.parse
```

These match the counts recorded in the E2-R1 evidence
(`docs/M3/M3_F_F01_E2_R1_FINAL_CONTRACT_EVIDENCE.md`) for the same baseline,
confirming the vector suites and verifiers are unchanged and still green.
The "malformed raw cases not tested by JSON.parse" are raw-byte vectors the
Node JSON.parse cannot even represent; they are exercised instead by the
Python validator path (section 4).

## 3. Python reference-check driver (evidence)

`conformance/tools/run_f01_reference_checks.py` (lane tool, run under
`/tmp/a4-venv/bin/python`) reuses `iot/f01_contracts.py` read-only and
produces `evidence/a4-03/f01-reference-check-results.json` +
`f01-reference-check-run.txt`. Result at this baseline (exit 0):

| Part | Scope | Result |
|---|---|---|
| 1 | All 108 repository vectors (v1: 54, v2: 54) validated with each vector's own `selected_version` and `Deployment("simulation","lab-sim")`, compared to recorded `expected_outcome` | 108/108 pass, 0 fail |
| 2 | Python JCS digest re-verification for every accepted vector with a non-null `canonical_content_utf8`: `sha256(rfc8785.dumps(content))` vs vector `sha256`, plus exact string comparison vs `canonical_content_utf8` | 69/69 sha256 match; 69/69 canonical string exact match; 0 representation diffs |
| 3 | 9 A4-added synthetic negative probes (labeled, NOT repository vectors): duplicate JSON key, unsafe integer 2⁵³+1, NaN constant, naive timestamp, v3-payload-selected-as-v1, v1-payload-selected-as-v3, deployment mismatch, oversized document (>65,536 B), invalid UTF-8 bytes | 9/9 rejected as expected |

Part 3 probes exist to prove the checker FAILS on tampered input (negative
control); their results are recorded, never hidden.

## 4. Digest semantics reused verbatim

- Content-only SHA-256: the digest covers the JCS-canonicalized `content`
  object; the outer `session_id` is EXCLUDED from the digest input (it is
  transport correlation, not content).
- Limits: raw document ≤ 65,536 bytes (`MAX_DOCUMENT_BYTES`); image
  `byte_length` ≤ 15,728,640 bytes (`MAX_IMAGE_BYTES_V2`); integers within
  2⁵³−1 safe range; lowercase-hex digests only.
- No negotiation/downgrade: each message is validated against exactly one
  explicitly selected `expected_protocol_version`; a v3 payload selected as v1
  (or vice versa) is rejected (probe `a4-probe-v3-payload-selected-v1` /
  `a4-probe-v1-payload-selected-v3`).

## 5. Reproduction (offline)

```bash
# 1. Node verifier path (needs the pinned reference outside the repo):
#    fetch cyberphone canonicalize.js @32a48195 to /tmp, then from backend root:
node contracts/f01/vectors/v1/verify-node.cjs /tmp/a4-jcs-reference/node-es6/canonicalize.js
node contracts/f01/vectors/v2/verify-node.cjs /tmp/a4-jcs-reference/node-es6/canonicalize.js

# 2. Python reference-check path (needs rfc8785 in an isolated venv):
python3 -m venv /tmp/a4-venv && /tmp/a4-venv/bin/pip install rfc8785
/tmp/a4-venv/bin/python docs/M3/parallel/A4/conformance/tools/run_f01_reference_checks.py <backend_root> <a4_dir>

# 3. Embedded package static checks (stdlib-only, no venv):
python3 docs/M3/parallel/A4/conformance/check_embedded_package.py <a4_dir> <backend_root>
```

## 6. What is NOT claimed

- NOT a live protocol run, NOT transport authentication, NOT a C/C++/ESP32
  target-language proof (Gate C NOT_VERIFIED).
- NOT evidence of physical actuation (Gate D NOT_VERIFIED).
- The `rfc8785` package is unavailable in the system interpreter; where it is
  missing the Python path is recorded as UNEXECUTED/BLOCKED, and the Node
  verifier path alone is cited — checks are never faked.
