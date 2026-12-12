# P3-02 — Remote inventory at entry

Captured with `git ls-remote --heads origin` immediately after the entry fetch.

| Item | Value |
|---|---|
| Heads | 30 |
| Tags | 0 |
| Target ref | `refs/heads/parallel/p3-engineering-gui` |
| Target SHA | `0b8f9c17e5c90bed00f4ff51e4ec4d19bae105ce` |
| `main` | `d80f903eb4d980c8e21d64447c31fc904f860a86` (unchanged) |
| `arena/b7904c38-agrisence` | `d62fd8313f1ff9d566c381ac1e784a943cdc9d33` (unchanged) |

One ref present in the inventory but absent from the P3-01 entry inventory is
`refs/heads/parallel/p2-flutter-handoff` at
`ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`. It points at the immutable base, was
not created by this checkpoint, and is recorded only so that a head-count change
is not misattributed to this lane.

The per-ref comparison is the authoritative check; a bare head count is not.
