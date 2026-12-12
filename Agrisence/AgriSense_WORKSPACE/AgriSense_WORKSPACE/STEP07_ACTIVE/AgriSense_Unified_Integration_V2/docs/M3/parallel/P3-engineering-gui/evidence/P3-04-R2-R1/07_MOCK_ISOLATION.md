# P3-04-R2-R1 — Mock isolation

The export path remains fixture-only. `main.js` still imports the single
`MockSource`; no endpoint, credential, token, filesystem path or owner data is
added to the payload. The synthetic marker remains true, and the export's
limitation list still states that commit identity is carried by the publication
receipt rather than embedded in the export.

The new DOM regression boots the committed `index.html` in jsdom and captures
the bytes produced by the real Download controls. jsdom is a development-only
test dependency declared in `tests/package.json`; it is not imported by the
application runtime and is excluded from the dependency-free test path.
