# GC-G02 — final bounded acceptance (CP00 correspondence)

**Recorded by:** the G02 engineering lane, at the closeout boundary, before GC-G03-S01.
**Change class:** record only. No engineering is reopened, no campaign is repeated, no
historical packet is edited, relabelled or regenerated.

## CP00 — publication correspondence (independently re-queried)

| item | expected | observed | verdict |
|---|---|---|---|
| branch | `arena/92fe256e-agrisense` | `arena/92fe256e-agrisense` | match |
| origin ref | `0e817db2` | `0e817db2d761a466c901c8343663333e4b75a814` (`git ls-remote`, `gh api .../git/ref`) | match |
| commit | `0e817db2d761a466c901c8343663333e4b75a814` | same | match |
| tree prefix | `d10bca88` | `d10bca88eb514d17d9aaefbbcfb8dad5ab36d7f3` | match |

The origin ref already equalled the final R2 commit, so **no publication change was made**
(no force push, no merge, no reconstruction, no fast-forward needed). Central's earlier read at
`6ea326ed` was the pre-R2 ancestor; `6ea326ed...0e817db2` is fast-forward-only (ahead 3,
behind 0, as recorded in `../s03-r2/publication_readback.txt` and its one additive readback
commit).

## Evidence correspondence (re-read from the published tree, not from a working copy)

`s03-r2/` contains the five JUnit artifacts and the fingerprint artifact, and the tallies
re-derived from those files at `0e817db2` are exactly the accepted ones:

| lane | artifact | collected | passed | skipped | failed/errors |
|---|---|---|---|---|---|
| G | `s03-r2/junit-g02-native.xml` | 170 | 166 | 4 | 0 |
| A | `s03-r2/junit-g01-native.xml` | 380 | 380 | 0 | 0 |
| B | `s03-r2/junit-f02-native.xml` | 231 | 231 | 0 | 0 |
| C | `s03-r2/junit-f04-native.xml` | 41 | 41 | 0 | 0 |
| F | `s03-r2/junit-f02c-api-domain.xml` | 392 | 392 | 0 | 0 |
| | **total** | **1,214** | **1,210** | **4** | **0** |

`fingerprint-after.json`: `2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860`,
73,340 entries — identical to the R1 fingerprint.

## Accepted acceptance scope (unchanged, preserved verbatim)

* R1 operational soak (`../s03-r1/operational_soak.json`, 1 passed / 329.59 s) and A06 (the
  literal 10-test S17-R2 selection, 10/10, `../s03-r1/junit-a06-native.xml`) remain
  **historical executed evidence**. They are not relabelled as newly executed for R2.
* R2: **1,210 passed, 4 skipped, zero final failures or errors.**
* The original D52 transient failure disclosure is preserved, with its verbatim log
  (`../s03-r2/lane-c-first-attempt.log.txt`); the lane passes on re-execution and the failing
  control passes in isolation.
* Unavailable sensor-profile capabilities (humidity, soil moisture, weather-safety authority)
  remain bounded unavailable capabilities: not fabricated, not reopened.
* No physical enablement: no actuator, no deployment, no hardware claim anywhere in the packet.

## Conservation

All historical packets are intact: `s01-cp*`, `s02/`, `s03/`, `s03-r1/`, `s05/` are untouched by
R2 (`git diff --name-only 6ea326ed 754ad471` lists nothing under them; the `s03-r1` blob ids are
identical, see `../s03-r2/R1_CONSERVATION.txt`). This record is additive.

```
G01_ACCEPTED=TRUE
G02_ACCEPTED=TRUE_BOUNDED
GC_G03_S01=ACTIVATED
```
