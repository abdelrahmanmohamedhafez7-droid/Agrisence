# Current API schemas (CP01)

The component schema files in this directory were extracted from the complete raw source-import OpenAPI document at `../../contracts/openapi-current.json`, generated from pinned backend commit `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`.

`schema-manifest.json` records the schema names and original OpenAPI JSON pointers. Each individual file is a JSON serialization of the matching schema object; it is structurally derived from the raw document and is **not** claimed byte-identical to a substring of that document. The full OpenAPI file remains the authoritative source for operation-level references, inline schemas, parameters, and response declarations.

No new schema semantics are introduced here. Status/error completeness and public auth semantics remain limited as described by the CP01 contract notes.
