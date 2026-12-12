# P3-03D-R1 — Scenario-bound alert timeline

`src/pages/alerts.js` no longer reads `snapshot.alerts.sequence` unconditionally.
The timeline is built from the selected scenario's records (`ctx.snapshot.alerts[variant]`,
or the injected `ctx.alerts` for the selected variant), so selecting another
scenario cannot leave a stale timeline. Event identity is
`${alert.id}-${alert.lifecycle}`, distinct from the alert/incident identity and
never invented for fields the fixture does not expose.

The filter bar now exposes `All sources`, `All severities` and
`All lifecycle states`, plus a Clear filters control. Source, severity,
lifecycle, resource and event-type filters are applied individually and
collectively; resource and event-type selects are present but disabled and
labelled as unavailable because this fixture does not expose those fields.
Duplicate accounting still distinguishes incident identity, lifecycle
transitions, duplicate records, acknowledgement, resolution, expiry and
unknown feedback; no notification-delivery or G04 incident-store claim is made.
