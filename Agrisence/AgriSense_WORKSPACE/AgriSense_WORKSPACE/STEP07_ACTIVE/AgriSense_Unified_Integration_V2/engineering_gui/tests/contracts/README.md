# Bundled contract fixtures

These two JSON files are byte-for-byte copies of the canonical documentation
contracts at `docs/M3/parallel/P3-engineering-gui/` in the delivery root. They
exist so the dependency-free test suite remains runnable from a standalone
`engineering_gui/` extraction that does not include the documentation tree.

When the delivery root is present, `tests/contracts.test.mjs` reads these local
copies; the canonical documents remain the source of truth for publication.
If a contract changes, update both copies in the same commit.
