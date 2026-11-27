# Frozen legacy vent fixtures (pre-dual-window schema)

These SQLite files are **genuine pre-migration (schema v1) databases** built by
the real M3-E service lifecycle over HTTP (TestClient) at accepted CP03C-A
SHA `1b94b2c0d34063d8dabab373bf7d172e015a8d46` — BEFORE the CP03C-B
dual-window migration existed. They are frozen evidence: regeneration requires
checking out that SHA; post-migration code would create schema v2 databases
and must never be used to rebuild these files.

| File | Contents | sha256 |
|---|---|---|
| `vent_legacy_v1_moving.sqlite3` | 1 state row (closed→open lifecycle), 3 operations (confirmed v5, pre-movement-failed v3, **moving v3 = active/ambiguous**), 12 events, 1 pump operation + 1 pump event, 1 irrigation state; `user_version=0` | `fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8` |
| `vent_legacy_v1_awaiting.sqlite3` | 1 state row, 1 operation (**awaiting_ack v1 = active**), 2 events; `user_version=0` | `616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c` |
| `vent_legacy_v1_manifest.json` | Machine-readable manifest (ids, versions, event ids, counts, shas) | — |

Operation ids are derived from the create event id (`vent-op-fx-c1`, …), so the
manifest values are stable. Tests must copy a fixture to a temporary path
before opening it — the migration mutates the database it opens, and these
assets must stay byte-identical.

Provenance generator (run only at the SHA above):

```python
# /tmp/gen_vent_legacy_fixture.py — full script content preserved in the
# CP03C-B session record; it installs the deterministic test clock, drives
# initialize -> create -> acknowledge -> movement_start -> result_pending ->
# confirm (op1), create -> acknowledge -> fail (op2), create -> acknowledge ->
# movement_start (op3, left moving), plus a pump operation and an irrigation
# state, then WAL-checkpoints and writes both fixtures + this manifest.
```
