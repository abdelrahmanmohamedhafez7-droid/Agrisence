# CP02B-R2A checkpoint report — `P2_CP02B_R2A_MOCK_CONTRACT_QUALIFICATION`

Disclosure: this report answers the twelve reporting areas of the checkpoint instruction in order (§1–§12). The literal template text was not present in this session's context and the instruction forbids searching Google Drive for it, so each section names the requirement it answers instead of reproducing headings that cannot be verified verbatim. Every number below was produced by the scripts named in the section that quotes it; none is copied from memory.

## §1 Checkpoint identity and entry anchor

| Field | Value |
|---|---|
| Checkpoint | `P2_CP02B_R2A_MOCK_CONTRACT_QUALIFICATION` |
| Entry commit | `c6c0a45a31bf609d3f670be6f29b6f134c14d1f1` |
| Entry tree | `1d15391472083f0c88cda610b2b002da304836bd` |
| Entry parent | `bf6bd0807774c9263e3a6aa161b09cc89897ede7` |
| Pinned backend base | `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` |
| Working branch | `arena/39c0fe61-agrisence` (local, uncommitted, unpublished) |
| Publication target | `refs/heads/parallel/p2-flutter-handoff`, unchanged at the entry |
| OpenAPI SHA-256 | `8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8` |

Identity was measured with `git rev-parse` inside `conformance/results_cp02b_r2a.py` and recorded in `execution-results.json` (`identity.entry_matches_record=true`).

## §2 Authorization matrix actually exercised

| Authority | Granted | Exercised | Evidence |
|---|---|---|---|
| `MOCK_CONTRACT_CORRECTION` | true | yes | `mock/server.py`, `mock/protocol-error-schema.json` |
| `SYNTHETIC_FIXTURE_CORRECTION` | true | yes | 78 fixtures, `fixture-corrections.json` |
| `LOOPBACK_HTTP_TESTING` | true | yes | `catalog-results.json`, `negative-controls.json` |
| `SCOPED_CONFORMANCE_IMPLEMENTATION` | true | yes | `conformance/{audit,repair,evidence,catalog_runner,validate,test,package,results}_cp02b_r2a.py` |
| `SHARED_SOURCE_CHANGE` | false | not exercised | 0 files changed outside the P2 root (`package_cp02b_r2a.py` scope root is the P2 directory) |
| `GENERAL_CENTRAL_WRITE` | false | not exercised | nothing written outside the P2 root; no commit, no push |
| `OTHER_REMOTE_BRANCH_CREATION` | false | not exercised | branch `arena/39c0fe61-agrisence` only |
| `MERGE` | false | not exercised | `MERGE_PERFORMED=false` |
| `FORCE_PUSH` | false | not exercised | no push of any kind |
| `PULL_REQUEST_CREATION` | false | not exercised | no PR created |
| `PHYSICAL_ACTUATION` | false | not exercised | synthetic idempotency registry only; no device, MQTT or actuator |
| `PRODUCTION_DEPLOYMENT` | false | not exercised | bind is loopback-only and refuses anything else (CTL-01) |
| `EXTERNAL_TEAM_RELEASE` | false | not exercised | `external_team_released=false` |
| `A7_REEXECUTION` | false | not exercised | no A7 artefact touched |

No owner database, real credential, external network call, production backend, MQTT broker, device or model inference was used.

## §3 Fixture semantic audit (requirement: correct synthetic fixture inconsistencies, measured against the entry)

Produced by `conformance/audit_cp02b_r2a.py --source entry` and `--source worktree`; recorded in `fixture-semantic-audit.json` and `FIXTURE_SEMANTIC_AUDIT.md`.

| Measure | Entry `c6c0a45a…` | This package |
|---|---|---|
| fixtures | 263 | 263 |
| schema-valid (strict Draft 2020-12 + formats) | 263 | 263 |
| semantically consistent | 185 | 263 |
| inconsistent fixtures | 78 | 0 |
| defects | 83 | 0 |
| verdict | `SEMANTIC_DEFECTS_FOUND` | `CONSISTENT` |

Entry defects by rule: `SEM-01` 18, `SEM-03` 1, `SEM-12` 64. By classification: `REQUEST_DEFECT` 64, `RESPONSE_DEFECT` 19. Rules are documented in `FIXTURE_SEMANTIC_AUDIT.md`; the resource-addressed exception was narrowed to `window_id` during this checkpoint, which is what surfaced the last 10 authentic `RESOURCE_NOT_FOUND` addressing defects instead of hiding them.

## §4 Fixture corrections and preserved identities

`conformance/repair_cp02b_r2a_fixtures.py` is deterministic and idempotent; it rewrites fixture bytes together with the in-file `integrity.sha256` and the manifest `bytes`/`sha256`/`integrity_sha256`.

| Correction class | Fixtures | Meaning |
|---|---|---|
| `NEGATIVE_PRECONDITION` | 64 | the negative request could not trigger the refusal it records |
| `RESPONSE_VALUE` | 7 | the recorded response contradicted the recorded request |
| `ADDRESSED_RESOURCE` | 6 | the response described a different resource than the request addressed |
| `REQUEST_CONSTRAINT` | 1 | the request could not satisfy a required constraint of its own contract |

78 is the measured byte-diff count. The repair script was run three times and re-applied overlapping operations; the 107 figure is an operation count and is not a fixture count.

Preserved deliberately: the 9 observed `fixtures/current/` files (0 modified, byte-identical, verified by `check_current_immutability`), all 27 proposed contracts, all 128 proposed schemas, the 18 `UNRESOLVED_FAIL_CLOSED` field classifications, and every prior evidence and transfer inventory. Intentionally invalid negatives stayed invalid and no failure scenario was converted into a happy path.

## §5 Mock HTTP contract qualification (27 contracts)

`mock/server.py` version `2.0.0` is the single adapter (no competing second server was created). For every one of the 27 registered proposed contracts it enforces, in this order:

1. exact parameterised path matching and method dispatch (unknown path → protocol `UNKNOWN_ROUTE`, wrong method → protocol `METHOD_NOT_ALLOWED` with the allowed set);
2. body framing: 1 MiB limit, `Transfer-Encoding` refused, `application/json` required, JSON must parse;
3. synthetic authentication for contracts whose index entry sets `authentication_required`;
4. request-schema validation of path parameters, typed query values and body, with a property-level pointer (`/body/identifier`);
5. farm and unit scope against the catalogue, refusing unknown units (404) separately from catalogue units owned by another farm (403);
6. referential identifiers, derived only from the recorded positive fixtures, so a request cannot be answered with a payload describing a different resource;
7. actuation context (`X-Mock-Journey` plus matching unit), refusing pre-planting actuation and open-field ventilation;
8. deterministic fixture selection (variant order `success`, `pending`, `failure`, `unavailable`, then fixture id), with optional-query defaults taken only from the recorded happy-path request;
9. request/response identity re-verification against `ECHO_RULES` before a payload is sent;
10. idempotency registry: repeated key with the same operation → `DUPLICATE_OPERATION`, repeated key with a different operation → `CONFLICT`; `POST /mock/reset` clears state;
11. response schema validation before send, strict `Z`-suffixed UTC timestamps, and an explicit `MOCK_ONLY` / `PROPOSED_MOCK_ONLY` provenance block;
12. loopback-only bind: any other host refuses to start.

## §6 Error-schema conformance (requirement: contract-specific errors, separate protocol schema, 13 categories, never 200)

- Contract failures and unavailabilities are built in the contract's **own** `failure`/`unavailable` schema and validated before send. A code the contract index does not declare is refused (`declared_code`), and an invalid operation is never answered with 200 — measured by CTL-02…CTL-14 and by the 263-entry HTTP run (0 unexpected 200s).
- Unresolved protocol failures use the separate versioned schema `urn:agrisense:p2:mock:protocol-error:1.0.0` in `mock/protocol-error-schema.json` (classification `MOCK_PROTOCOL_ONLY`, 12 codes, `provenance.live_fallback_used` const `false`). No protocol code is ever presented in a contract envelope, and the test `test_protocol_error_schema_is_separate` proves the two code sets are disjoint.
- Thirteen refusal categories are distinguished: (1) `UNAUTHENTICATED`/`INVALID_CREDENTIALS`/`SESSION_EXPIRED`; (2) `UNAUTHORIZED_SCOPE`; (3) `INVALID_INPUT`; (4) `RESOURCE_NOT_FOUND`; (5) `UNSUPPORTED_CAPABILITY`; (6) `CONFLICT`; (7) `DUPLICATE_OPERATION`; (8) `PROVIDER_DEGRADED`; (9) `SERVICE_UNAVAILABLE`; (10) routing (`UNKNOWN_ROUTE`, `METHOD_NOT_ALLOWED`); (11) framing (`UNSUPPORTED_MEDIA_TYPE`, `MALFORMED_JSON_BODY`, `INVALID_BODY_FRAMING`); (12) replay protocol (`UNKNOWN_FIXTURE`, `FIXTURE_INPUT_MISMATCH`, `REPLAY_MODE_REQUIRED`, `REPLAY_REQUEST_MISMATCH`, `RESET_DENIED`, `UNDECLARED_CONTRACT_ERROR`); (13) internal mock defect (`INTERNAL_INVALID_MOCK_FIXTURE`).
- No secret, filesystem path, stack trace or exception text appears in any response; the details arrays carry only a JSON pointer and a short issue string.

## §7 Catalogue-wide HTTP exercise (requirement: data-driven exercise of the complete catalogue)

`conformance/catalog_runner_cp02b_r2a.py` executes every fixture over real loopback HTTP, resetting mock-local state between independent cases. Recorded in `catalog-results.json`.

| Measure | Value |
|---|---|
| baseline catalogue | 263 |
| active catalogue | 263 |
| contracts covered | 27 of 27 |
| HTTP attempts | 263 |
| matched the recorded outcome | 255 |
| replay-only with a stated reason | 8 |
| failed | 0 |
| not executed | 0 |
| responses schema-validated | 263 |
| variants covered | success 54, pending 6, failure 149, unavailable 54 |
| generated-mode re-issues | 99 (91 confirmed the same refusal without a fixture header) |
| observed fixture replays | 9 of 9 exact payload equality |
| server exit code / port released | 0 / true |

The 8 `REPLAY_ONLY` entries are refusals whose recorded request is byte-identical to a positive fixture of the same contract, so the difference can only come from synthetic session state that a deterministic adapter cannot derive from the request; each is replayed with an explicit fixture, carries its measured generated outcome in the record, and is listed with its reason in `catalog-results.json`. They are not silent passes and not failures.

## §8 The 19 semantic negative controls

`conformance/validate_cp02b_r2a.py`, recorded in `negative-controls.json`: **19 of 19 pass**.

| # | Control | Observed |
|---|---|---|
| CTL-01 | unsafe bind refused | non-zero exit, `127.0.0.1` required on stderr |
| CTL-02 | unknown route refused | 404 `UNKNOWN_ROUTE`, protocol schema, `live_fallback_used=false`, no contract envelope |
| CTL-03 | wrong method refused | 405 `METHOD_NOT_ALLOWED` with allowed methods |
| CTL-04 | malformed JSON refused | 422 `INVALID_INPUT` in the `G01-AUTH-LOGIN-V1` envelope, category `VALIDATION` |
| CTL-05 | unsupported content type refused | 422 `INVALID_INPUT` naming the content type |
| CTL-06 | missing required property refused | 422 `INVALID_INPUT` with a `/body/…` pointer |
| CTL-07 | wrong response type refused | strict validator reports the violation; clean fixture reports none |
| CTL-08 | impossible timestamp refused | 4 substitutions rejected (Feb 31, hour 25, non-UTC offset, missing `Z`) |
| CTL-09 | unauthorized scope refused | 403 `UNAUTHORIZED_SCOPE` for `unit-other-99` |
| CTL-10 | wrong path parameter refused | 422 `INVALID_INPUT` for `unit-` |
| CTL-11 | duplicate and conflict refused | 200 → 409 `DUPLICATE_OPERATION` → 409 `CONFLICT` |
| CTL-12 | pre-planting actuation refused | 403 `UNAUTHORIZED_SCOPE`, issue cites the pre-planting journey |
| CTL-13 | open-field ventilation refused | 403 `UNAUTHORIZED_SCOPE`, issue cites the open-field unit |
| CTL-14 | window identity mismatch refused | 422 `FIXTURE_INPUT_MISMATCH`; no window-A payload under a window-B path |
| CTL-15 | coupled window A/B false success refused | recorded fixture passes its identity rules; a rewritten window identity is schema-rejected |
| CTL-16 | capture identity mismatch refused | 404 `RESOURCE_NOT_FOUND` for `cap-9999`, `cap-0001` echoed for `cap-0001` |
| CTL-17 | receipt is not a diagnosis | no diagnosis keys on the capture/upload receipts; classification only on the disease-job contract with `SUCCEEDED`, `prediction: null` and `diagnosis_confirmed: false` while `RUNNING` |
| CTL-18 | proposed marked live refused | classification override is a schema violation; served payloads stay `PROPOSED_MOCK_ONLY` |
| CTL-19 | unapproved production exposure refused | health `MOCK_ONLY`, no production approval, no live fallback; every production-shaped path is `UNKNOWN_ROUTE` |

## §9 Test and validation results (measured, including what did not pass)

`conformance/results_cp02b_r2a.py`, recorded in `execution-results.json`:

| Run | Result |
|---|---|
| Current package | 16 failed, 66 passed |
| Entry snapshot (`git archive c6c0a45a…`) | 14 failed, 29 passed |
| Git-dependent entry measurement | 2 CP01-R4/R1A checks already failing at the entry |
| New failures introduced by R2A | **0** |
| Failures resolved since the entry | 0 (the 14 R1B and 2 CP01-R4 checks are unchanged) |

The 16 remaining failures are pre-existing and checkpoint-pinned: 14 in `conformance/test_cp02b_r1b.py` assert the R1B checkpoint text, status value, next action and manifest identity, and 2 in `conformance/test_cp01_r4_conformance.py` assert the CP01-R4 transfer inventory and a credential-pattern scan that already matched the R2-era `mock/README.md`. Both groups are proven pre-existing by direct measurement against the entry commit (the CP01-R4 inventory already differed from the R4-to-entry delta by 459 paths, and the entry `mock/README.md` already matched the credential pattern). This checkpoint does not re-author those historical validators, and it does not claim a green suite.

New and updated tests: `conformance/test_cp02b_r2a.py` (27 tests, all passing) and four superseded expectations in `conformance/test_cp02b_r2.py` (13 tests, all passing) whose old assertions encoded the removed generic failure envelope and two undeclared refusal codes.

## §10 Coordination-record corrections

- `STATUS.md` / `STATUS.json`: the R1B headline, subject and next action are replaced by the R2A checkpoint, entry `c6c0a45a…`, branch `arena/39c0fe61-agrisence`, and measured counts; `next_action` is `P2_CP02B_R2B_JOURNEY_LIFECYCLE_QUALIFICATION`; `r2_complete=false`.
- `HANDOFF_MANIFEST.json`: checkpoint, remote head, `r2a_entry`, `r2a_snapshot`, `scope.proposed_contract_mock_server_implemented=true` (the adapter now implements the proposed contracts) and `next_action` updated; acceptance flags stay false.
- `CHANGELOG.md`: R2A entry added above the R1B entry.
- `mock/README.md`: rewritten to describe version `2.0.0`, the check order, the two error schemas and the qualification state.
- Nothing in `evidence/cp02b/`, `evidence/cp02a*`, `evidence/cp01*`, `evidence/cp02b-r1a/`, `evidence/cp02b-r1b/` or `evidence/cp02b-r2/` was rewritten.

## §11 Preservation, integrity and transfer

- `manifests/artifact-manifest.json`: 552 artifacts, `manifest_self_hash: NOT_RECORDED_SELF_REFERENTIAL`, all acceptance flags false; every entry verified by bytes, SHA-256 and Git blob. The recorded byte total includes this report's final bytes and is not restated here, because quoting it would invalidate it.
- `evidence/cp02b-r2a/transfer-inventory.json`: the entry-to-package delta relative to `c6c0a45a…`, with self-referential exclusions (`transfer-inventory.json`, `manifests/artifact-manifest.json`). Measured: 103 entries — 17 added, 86 modified, 0 deleted. Every changed file is inside the P2-owned root.
- The 9 observed fixtures, `contracts/openapi-current.json`, the 128 proposed schemas and the 27 contract index entries are unchanged or corrected only as recorded above.
- Publication: nothing was committed, pushed, published or merged; the validated patch remains in the working tree (Arena Diff viewer) for Central to publish.

## §12 Acceptance state, deviations and next action

| Flag | Value |
|---|---|
| `lane_accepted` | false |
| `project_accepted` | false |
| `external_team_released` | false |
| `MERGE_PERFORMED` | false |
| R2 / CP02B complete | **false** |

Deviations and limitations, stated plainly:

1. The eight `REPLAY_ONLY` catalogue entries are exercised by explicit fixture replay only; a deterministic adapter cannot reproduce a refusal that depends on synthetic session state, and forcing one would mean fabricating state.
2. The 16 pre-existing checkpoint-pinned failures listed in §9 remain; this checkpoint corrects the R2A records rather than re-authoring the R1B and CP01-R4 validators.
3. Four `conformance/test_cp02b_r2.py` expectations were updated because they asserted the removed generic envelope, two now-undeclared refusal codes and two fixture-consistency conditions that the fixture correction resolved; the R2 evidence itself was not modified.
4. The R2A report follows the twelve reporting areas of the checkpoint instruction; the literal template text was unavailable in this session, and it was not fetched from Google Drive as instructed.
5. R2B is untouched: the six journeys remain read-only prefixes and no journey lifecycle is qualified here.

`NEXT_ACTION = P2_CP02B_R2B_JOURNEY_LIFECYCLE_QUALIFICATION`. No R3 or CP03 work may begin from this checkpoint.
