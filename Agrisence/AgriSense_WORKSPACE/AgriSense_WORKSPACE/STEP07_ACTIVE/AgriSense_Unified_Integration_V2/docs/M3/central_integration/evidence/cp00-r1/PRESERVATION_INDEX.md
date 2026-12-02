# CP00-R1 preservation index

This directory preserves the material Central CP00-R1 discovery artifacts for
`CENTRAL-INTEGRATION-CP01-A`. The original private artifact root was
`/home/user/central-integration-cp00-r1-arena-d047b5b9/`.

## Original verification

Before any content was consumed, CP01-A verified:

- coordination packet SHA-256 `a12fa2d0652fdd627555a397b3820856d1b09c6c3062e7ec5d42b35f92f3dc41`;
- proposed command file SHA-256 `7646dc6f9e9588382620a6b18bae0d33aeac2f36d72ff03165b795967c8d77e6`;
- payload manifest SHA-256 `f3cc70142555d08ad1d628a7950533129d52f470e2ee234f51d0dcfe6f5c9475`;
- original `SHA256SUMS` SHA-256 `981d4aa970666c830e9228fcb12805488b9bb9c02715835c3218715471b2f6cd`;
- every one of the 313 entries in that original checksum manifest.

See `ORIGINAL_VERIFICATION.txt` for the complete verification and preservation
reconciliation. The original root contained 314 files when the original checksum
manifest itself is included: 313 manifest-covered files plus `SHA256SUMS`.

## Preserved original files: 144

- All 42 original top-level files, including the original packet, exact payload
  manifest, 126-path protected identity manifest, original proposed commands,
  verification helpers, static analyses, patches, runtime/package metadata,
  final verification, and original checksum manifest.
- All 48 files under `inventories/`: complete raw NUL Git records, NUL path sets,
  current-path sets, and parsed transition records.
- All 54 files under `intersections/`: all 18 same-transition and 36 additional
  cross-transition intersection results.

Thus 143 manifest-covered original files plus the original checksum manifest are
preserved byte-for-byte. No historical proposal file was edited to reflect CP01-A.

## Omitted nonessential files: 170

The following read-only exports were not republished because their exact contents
remain available from the immutable Git commits recorded in the packet and payload
manifest. They are redundant inspection copies, not omitted acceptance evidence:

| Original export | Files | Immutable basis / reason |
|---|---:|---|
| `a2_source/` | 29 | exact A2 executable `71a9df1fabd70e75d938c0ddedcd270b30f7605c` and frozen `73075c2952d1fc4d42a82735e09a883f5443d150` |
| `a3_source/` | 107 | exact A3 executable `697f140e8cdc3cb4715f5704aedce6ba84b636c0` and frozen `2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4` |
| `a2_reports/` | 7 | immutable A2 executable historical reports |
| `a2_frozen_reports/` | 7 | immutable A2 frozen historical reports |
| `a3_frozen_reports/` | 5 | immutable A3 frozen historical reports |
| `a4_frozen_reports/` | 15 | immutable A4 executable/frozen historical reports |

`313 manifest-covered - 143 preserved manifest-covered = 170 omitted` exactly.
No file was omitted for containing a credential, database, owner-private content,
or runtime binary. No unsafe content was identified in the preservation set.

## CP01-A preservation metadata

- `ORIGINAL_VERIFICATION.txt`: original 313-file verification and mapping result.
- `SCREENING.txt`: credential, sensitive-content, database, model, and binary scan.
- `PRESERVATION_INDEX.md`: this index.
- `PRESERVATION_SHA256SUMS`: checksums of every preserved/generated file except
  the checksum file itself.

`SANITIZATION_REQUIRED=NO`. Every preserved original is byte-identical; there are
no redacted copies and no original-digest claims attached to modified content.
The proposed helpers remain labeled not executed during CP00. CP01-A performs
only newly authorized static verification; it does not execute the historical
command file wholesale.
