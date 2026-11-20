# AgriSense Gate04 — M09A (Read-only crop research catalog)

**Scope:** creates one optional read-only, loopback-only crop research preview. It does **not** add or activate Crop Profiles in Rule2. No new crop is recommended, selected, monitored by AI or used for irrigation. No numeric thresholds are introduced.

Prerequisites: M08 HF01 Windows regression PASS + actual model smoke PASS, from the **same** Step07 project. The installer pins both M08/HF01 code hashes and source manifest. Step06 is immutable.

New route (disabled unless `AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW=1`):
- `GET /api/v2/catalog/crops?environment=open_field`
- `GET /api/v2/catalog/crops?environment=greenhouse`
- `GET /api/v2/catalog/crops/pepper`

Only loopback and `testclient` callers are permitted. The API lists 8 research candidates plus the existing dynamic profiles. It does not imply crop suitability; `can_recommend_v1 = false` for each research candidate.

**Install on Windows:** open PowerShell inside `STEP07_ACTIVE\_GATES`. Put this ZIP there, expand into `GATE04_IMPLEMENTATION\M09A_CROP_CATALOG_PREVIEW`; do not overwrite existing folders. Stop the local API server before installing. Run `GATE04_M09A_INSTALL.py` first with `--dry-run`, then normally, with `--project`, `--prior-evidence` pointing to M08 HF01 Windows Evidence and `--real-model-evidence` pointing to M08 HF01 real model Evidence.

**Acceptance:** run `GATE04_M09A_VERIFY_WINDOWS.py --project ... --output ...` and then `GATE04_M09A_SMOKE_REAL_MODELS.py --project ... --m08-smoke-script ... --output ...`. Expected regression >=524 tests passed, plus 1 intentional skip; actual results must be checked. Do not run the smoke if regression failed.

**Future work:** research/review crop-specific species/soil/EC/pH/temperature/season + measurement protocols and local agronomic validation; only then promote to verified Crop Profiles with reviewed comparability/ranking. Integrate actual crop capabilities through registry, then Gate05 contracts; M09A alone is not the final recommendation engine.

**Sources used for *candidate discovery*, NOT agronomic threshold evidence:**
- Egypt Ministry of Agriculture, Agricultural Income Estimates 2023 (vegetable production tables): https://agri.gov.eg/uploads/topics/17393604757353.pdf
- FAO GIEWS Egypt country context: https://www.fao.org/giews/countrybrief/country.jsp?code=EGY
- FAO Ecocrop: https://www.fao.org/geospatial/data-and-tools/data-portals/ecocrop/en
- FAO Crop Calendar: https://cropcalendar.apps.fao.org/?language=en&pagename=/welcome.do
