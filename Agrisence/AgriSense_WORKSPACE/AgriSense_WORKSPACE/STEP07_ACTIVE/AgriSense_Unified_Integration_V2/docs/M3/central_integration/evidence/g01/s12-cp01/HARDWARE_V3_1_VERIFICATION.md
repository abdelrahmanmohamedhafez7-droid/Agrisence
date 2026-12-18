# Hardware Catalog V3.1 — verification of the three required artifacts (S12-CP01)

`CHECKPOINT`: `S12-CP01`
`REQUIREMENT` (GC-S12 §3): verify the three named artifacts and import them **additively** into
the existing inventory/documentation namespace; if absent, report the missing exact input and
continue G01; never reconstruct catalog bytes; preserve historical records and hashes.

## 1. Result: all three are present, byte-identical, imported additively

They were imported in `S01-CP01_VERSIONED_HARDWARE_V3_1_IMPORT` with the same supplied names
and the same hashes. This checkpoint **re-verified** them by re-hashing the files in the
working tree; it did not re-import, rewrite, or reconstruct any bytes.

| Supplied name | Repository path | Expected SHA-256 | Measured SHA-256 | Bytes | Result |
| --- | --- | --- | --- | --- | --- |
| `AgriSense_Owner_Hardware_Catalog_V3_1.json` | `docs/M3/OWNER_HARDWARE_INVENTORY_V3_1.json` | `7ffc73d92e31624515e5f67a97283cece81a4860e05b866bcfadc2690ce7a7de` | identical | 7350 | MATCH |
| `AgriSense_Hardware_V3_1_Backend_Alignment.md` | `docs/M3/central_integration/hardware_v3_1/AgriSense_Hardware_V3_1_Backend_Alignment.md` | `cbc0ebc33860414e7d9cf2921855d034e8748a19c6ff65e2a64ec9ce381388c7` | identical | 14279 | MATCH |
| `AgriSense_Embedded_Practical_Coding_Guide_V2_1.md` | `docs/M3/central_integration/hardware_v3_1/AgriSense_Embedded_Practical_Coding_Guide_V2_1.md` | `8f312b97e2f1f1d8c24defef5fe9446c13fe8e273416e698c06da326860ca052` | identical | 58959 | MATCH |

Commands used (read-only):

```
sha256sum docs/M3/OWNER_HARDWARE_INVENTORY_V3_1.json \
          docs/M3/central_integration/hardware_v3_1/AgriSense_Hardware_V3_1_Backend_Alignment.md \
          docs/M3/central_integration/hardware_v3_1/AgriSense_Embedded_Practical_Coding_Guide_V2_1.md
stat -c '%s %n' docs/M3/OWNER_HARDWARE_INVENTORY_V3_1.json
```

`HARDWARE_CATALOG_IMPORTED=TRUE` — present, byte-identical, additive namespace unchanged.

## 2. Provenance chain preserved

* `docs/M3/central_integration/hardware_v3_1/PROVENANCE.json` records the supplied names, the
  repository paths, the exact hashes, the byte counts and the Git blobs
  (`be847467…`, `40fdeb7c…`, `f4979af2…`).
* Historical inventories `docs/M3/OWNER_HARDWARE_INVENTORY_V1.json` and
  `…_V2.json` remain `PRESERVED_UNMODIFIED`; nothing in this checkpoint touches them.
* The import receipt at
  `docs/M3/central_integration/evidence/g01/s01-cp01-hardware-v3-1/CP01_IMPORT_RECEIPT.md`
  remains the evidence of the original byte-identical import.

## 3. Semantics that bind later work

The V3.1 documents are the current procurement/implementation scope and are read as
constraints, not as authorization:

* camera `OV3660` (not OV2640);
* exactly two independent float switches (lower and upper); as-built positions unverified and
  owner-specified; **no invented tank percentage** from switch states;
* three `LM2596` adjustable buck converters;
* four LED colours with white LED night illumination;
* independent `Window A` / `Window B`;
* `BH1750` measures lux — it is **not** `Iglob` and **not** `PPFD`;
* `MQ-135` reports a raw value — it is **not** a calibrated CO2 ppm;
* `YF-S401` reports raw pulses — it is not a calibrated flow unless a calibration exists, and
  none is fabricated;
* pump `ACK` is not flow, and a paired profile is not pump authorization.

## 4. Mapping (no new lane)

| Element | Affected work |
| --- | --- |
| OV3660 camera, white-LED night illumination | `G03` (perception), `M4-B05` GUI display |
| Two independent float switches, no tank percentage | `G04` water/irrigation logic, `G06` safety |
| LM2596 ×3, LED colours | `G06` documentation, `M4-B05` HMI |
| Independent Window A/B | `G04`, `M4-B05` |
| BH1750 lux-only, MQ-135 raw-only, YF-S401 pulses | `G02` (sensing/rules), `G03` |

No such implementation is performed in this G01 closure directive.

## 5. Non-claims

Physical commissioning, wiring, calibration and actuator behaviour remain unverified and
unauthorized. `PHYSICAL_ENABLEMENT=FALSE`. No hardware was connected for this verification.
