# CP06-R2 fresh-allocation cold execution (bounded failure)

- Authenticated published entry: `8b8c345557965899daeaeec0193658f95b5cd51a`, tree `9d96136584e321a772762047c12b9a7b4182c432`, parent `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`.
- Actual local execution branch: `arena/fc6ee1ee-agrisence`.
- New independent roots were created empty, owner-private, mode 0700. No producing-allocation runtime was used.
- A first recover stopped at C01 because the checkout was shallow and lacked its declared parent object. A read-only one-parent fetch fixed ancestry; the supported resume then passed C01, C02 and C03. The failed C01 attempt is retained.
- C03 acquired and rehashed all 11 locked native archives, including the exact SQLite branch-response bytes (4,450,968 bytes, SHA-256 `33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4`).
- C04 installed all six exact-version build-tool candidates from their pinned URLs with hash enforcement. Its live freeze check failed: actual `pip freeze --all` emits PEP 508 direct-URL lines (SHA-256 `d1b12108beeac36d1472879fae4cd944ef333d1635686a276ebfa7218313b16e`) while the accepted canonical six-pin freeze is `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2`. See `build-tools-input-audit.json` for the exact six wheel digests and bounded correction proposal.
- The C04 defect blocked C05-C13. No new CPython/runtime, scientific package set, broker, transport, guarded startup, model smoke, or final preservation qualification is claimed.
- Cold recover exit: 20. Supported cold resume exit: 20. First incomplete stage: C04. P1-04 is not technically ready or accepted.
- Exact receipts: `C01.json`, `C02.json`, `C03.json`, `C04.attempt.json`, `target.json`, and the preserved `C01.previous-*.json`. External runtime, broker, and evidence roots remain intact and are not part of Git.
- Remote ref evidence is read-only; no remote writes, PR, merge, deployment, model training, or physical actuation occurred.

See `stage-disposition.json`, `invocations.json`, `resource-observations.json`, `target-identities.json`, `native-archive-audit.json`, and `C05-C13-not-reached.json`.
