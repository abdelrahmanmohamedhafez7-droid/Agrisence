# CP01 evidence index

- `runtime-extraction.json`: sanitized in-process TestClient request/response record, route registrations, package identities, OpenAPI counts, and assertions.
- `runtime-verification.md`: readable account of the narrow safe probe and limitations.
- `CP01-evidence.json`: machine-readable checkpoint request and result summary.
- `remote-refs-prepublication.txt`: full redacted public-head inventory captured before any publication attempt; no remote ref was written.
- `pre-r1-existing-artifact-sha256.txt`: independent SHA-256 inventory of the 17 pre-existing P2 files before any checkout; matching recovery copy is outside the repository under the `/tmp` path recorded in `recovery-integrity.json`.
- `publication-precondition.json`: actual remote ref and local branch identities captured read-only.
- `recovery-integrity.json`: recovery-copy and pre-edit artifact-integrity record.
- `publication-blocker.md`: why this allocation did not create/push a commit.

The raw runtime record is sanitized by the capture helper; no authorization headers or credential values were collected. These checks do not establish Flutter runtime, live-network, model-inference, or physical-device behavior.
