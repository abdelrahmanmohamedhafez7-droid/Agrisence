# Exact BASE F01 schemas — 0.1.0-dev.1
Copies under f01/v1,v2,v3 are byte-identical committed message.schema.json files.
Source paths, Git blobs and SHA256 are in CONTRACT_MANIFEST.json. Draft2020-12.
These JSON schemas do not implement strict raw parsing, duplicate-key detection,
all cross-field rules, digest checking or authenticated admission. The pinned Python
validator is controlling. Never use schema-only validation to authorize a command.
V3 is explicit; no negotiation/downgrade. Image metadata is not image upload API.
