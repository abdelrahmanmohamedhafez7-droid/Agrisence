# S10-CP06 — crop sessions, and the residuals that remain open

## Crop sessions: an existing requirement, now implemented

The V7 handoff lists users, roles, memberships, farms, plots, crops, **crop
sessions**, device ownership and grants. Authority schema v7 adds `g01_crop_sessions`:
one persisted identity, farm/plot (the authoritative nested resource), crop, a
two-state lifecycle with `ended_at`/`close_reason`, `revision`, and the creating user
as a foreign key.

* **Ownership** is the existing membership resource — no second farm/plot authority. A
  farm-wide grant covers its plots; a plot grant never covers the farm-wide scope.
* **Nested selection**: resolving a session by id re-admits its own (farm, plot) scope,
  so a nested identifier is never a scope claim and another tenant's session is neither
  readable nor closable.
* One live session per (farm, plot, crop); an ended session no longer blocks a new one;
  double close is refused.
* Four governed routes, classified in the route census, audited; anonymous 401,
  cross-tenant 403, unknown id 404.
* No scheduling behaviour, no scientific decision, no hardware capability invented;
  durable autonomous scheduling stays with G02.

9 controls in `tests/g01/test_crop_sessions.py`, all passing, including conservation
through the coordinated backup.

## Residuals

| residual | state |
|---|---|
| A6 actual connection coverage | **not extended** to the new snapshot/backup/restore/recovery opens; those still open their own connections. The reconciler is conserved, not redesigned. |
| A6 native qualification | **FALSE** — no qualified runtime exists in this allocation |
| A6_INT_01 | `IMPLEMENTED_CANDIDATE` / host-tested / **NOT native qualified** |
| A5_R1_Q02 | **not qualified** |
| S06 class C | not re-derived here; no failure list is fabricated |
| S06 class E | **reproduced and named**: `tests/test_api_crop_routing.py` inference requires `lightgbm`/tensorflow/catboost, absent from this host environment. Model artifacts exist; the ML runtime does not. |
| S06 class F | **open** |
| R25_G02 | **open** |
| crop-session scheduling | reserved to G02 |

One legacy suite was **adapted rather than weakened**: `tests/test_api_crop_routing.py`
posted readings anonymously and asserted `200`; it now presents the configured trusted
adapter credential, and the no-credential refusal is proven separately in
`tests/g01/test_route_coverage.py`.
