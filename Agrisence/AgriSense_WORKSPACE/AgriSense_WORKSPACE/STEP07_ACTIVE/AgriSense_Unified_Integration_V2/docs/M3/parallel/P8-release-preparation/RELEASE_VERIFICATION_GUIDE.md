# Trusted release-manifest verification guide

## Two different operations

`inspect_release_content(root, manifest_relative=...)` and its backward-compatible alias `verify_release_artifact(...)` perform **bounded content-only inspection**. They check a simple schema-1 manifest's exact file set, size and SHA-256. Their result is explicitly `CONTENT_ONLY_NOT_RELEASE_QUALIFICATION`, with `release_qualified=false` and `release_authorized=false`. A self-declared manifest digest is not a trust anchor.

`verify_release_candidate(root, trusted_expected_identity=..., manifest_relative=...)` adds strict release-candidate identity checks. It requires a separate expected identity supplied by a trusted channel independent of the package and manifest. The expected identity binds:

- strict integer schema version, release ID and release version;
- repository name and numeric repository ID;
- exact executable Git commit and tree;
- contract and registry SHA-256 identities bound to listed artifact bytes;
- exact required artifact set, paths, byte lengths, SHA-256, regular-file type and POSIX mode;
- exact nonempty required qualification-evidence identities, including their file hashes, modes and classifications.

The manifest itself must match the separately supplied expected values and exact required sets. The tree may contain only the manifest plus the expected artifacts/evidence. JSON duplicate keys, duplicate rows, bool masquerading as integer, reduced/expanded sets, missing evidence, path aliases/traversal/absolute paths, symlinks, unsupported file modes/types, altered source commit/tree, contract/registry changes, wrong version, length/hash mismatch, and byte/file-count bound violations fail closed.

The trusted expectation is **not authenticated by this utility**. The caller must obtain it from an independent trusted release-control source and protect its custody. Passing a new expected identity derived from the untrusted package defeats the trust boundary. This CP03 verifier never grants owner release, deployment, merge, tag, integration, or production authority; it always returns `release_authorized=false`, `deployment_authorized=false`, `merge_authorized=false`, and `release_qualified=false`. The synthetic positive control verifies identity/content only and intentionally remains unqualified.

## Schema and command

The manifest structural schema is in `RELEASE_MANIFEST_SCHEMA.json`. Runtime validation is stricter in several areas than a generic JSON Schema validator, notably duplicate keys, exact candidate file-set equality, and bool/int distinction.

Synthetic-only command, run from repository root:

```bash
D=Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
python "$D/scripts/parallel/p8_release_preparation/run_synthetic_rehearsal.py"
```

The command creates its own temporary private campaign allocation and a synthetic release directory. It does not use a real release commit, contract or registry; the identity strings in the fixture are deliberately synthetic placeholders and must never be reused as actual release expectations.

## Qualification evidence and open integration

Trusted evidence identities must be explicitly listed and hash-bound. Missing/altered evidence fails candidate identity verification; synthetic-only evidence does not promote a release to qualified. A future real release process must define which independently accepted runtime, contract/registry, cross-lane, security and owner-acceptance records are mandatory, how their trusted identities are acquired, and how revocation/expiry is handled. That process does not exist in this CP03 artifact verifier.

No final release subject is invented here. No release tag, owner acceptance, deployment authorization, Central integration or M5 completion is asserted.
