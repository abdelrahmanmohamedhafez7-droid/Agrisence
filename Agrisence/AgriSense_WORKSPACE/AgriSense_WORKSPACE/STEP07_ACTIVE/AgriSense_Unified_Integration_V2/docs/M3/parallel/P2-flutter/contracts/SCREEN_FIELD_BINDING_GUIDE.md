# Screen field binding review (partial)

112 mappings from 40 screens; 9 uniquely matched to an observed current fixture, 103 unresolved. Single fixture values do not establish exhaustive types, nullability, units or authorization. Never treat an unresolved mapping as a verified wire property. Dotted aliases require a documented adapter before use. The matrix deliberately does not infer fields from proposed contract names.

SCR-A01: `/api/v1/health` returns `version` (not `api_version`); `/api/v1/integration/status` returns `component_registry` (not `components`). Registry entries are diagnostic, not authorization gates. Both corrections derive from the pinned observed fixtures.
