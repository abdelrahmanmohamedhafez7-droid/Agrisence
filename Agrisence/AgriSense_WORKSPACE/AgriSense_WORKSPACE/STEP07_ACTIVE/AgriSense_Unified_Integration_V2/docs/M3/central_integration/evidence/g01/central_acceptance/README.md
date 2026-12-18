# GC-G01 FINAL ACCEPTANCE — record of Central's decision (additive)

This record is published **after** the fact and adds nothing to the S17 evidence. It exists
because a milestone closeout is only useful if the next milestone can cite the decision that
opened it. No file under `s17-r1/`, `s17-r2/`, `s17-cp00/`, `s17-cp04/` or `s17-cp05/` was
edited, moved or re-generated to produce it.

## Decision

```
DECISION_ID=GC_G01_FINAL_ACCEPTANCE_01
G01_ACCEPTED=TRUE
G01_SCOPE_COMPLETION=100_PERCENT_BOUNDED
G01_MANDATORY_RESIDUALS=NONE_WITHIN_ACCEPTED_SCOPE
G01_FINAL_NATIVE_RESULT=679_PASS_0_FAIL_0_ERROR_0_SKIP
G01_NEW_CORRECTION_CYCLE_REQUIRED=FALSE
G02_NEXT_PHASE_AUTHORIZED=TRUE
```

## Accepted identities

| role | commit | tree |
| --- | --- | --- |
| published HEAD (accepted entry) | `f73672066b8ea88e525ef21f36035301261dd6f2` | `7060f2e4b47f5fa79697061c05869bc47763d4f2` |
| qualified executable HEAD | `44640ff85e0bc056764ad824712cacbff02ff769` | `c12f078d4ff6158ed95a7d05b4ba04ed63c5f18f` |
| prior accepted base (S17-R1) | `0574bfcc67dd1e13f17c86ed4f537f8bade0d1d7` | `2df8c8cc98d319fdc5deb9c7a3dfa3a5db814c59` |

Executable source is identical in the frozen and published trees; the published tree differs
from the qualified executable tree only by evidence.

## Closeout accounting correction (11, not 10)

The S17-R2 closeout stated that the frozen→published delta was **10** evidence files. It was
**11**: the ten files named there plus `s17-r2/PUBLICATION_RECEIPT.md`, which was written and
committed after the closeout text was drafted. The executable delta is **zero** — the
correction is to the accounting only, and no evidence file is altered by this record.

Exact enumeration, machine-readable, in `frozen_to_published_delta.json`:

```
44640ff8 / c12f078d  ->  f7367206 / 7060f2e4
evidence files added : 11
executable files     : 0
```

| # | evidence file | blob |
| --- | --- | --- |
| 1 | `s17-r2/PUBLICATION_RECEIPT.md` | `bde5fd43dee605dcd2fc386f5a35ac050e6946ad` |
| 2 | `s17-r2/README.md` | `9f6b891f430a4470b717f3770aa0ab629f7700ef` |
| 3 | `s17-r2/fingerprint-after.json` | `8246e0f3667ef12f6a2de3196e36a0f0994cea1a` |
| 4 | `s17-r2/fingerprint-before.json` | `8246e0f3667ef12f6a2de3196e36a0f0994cea1a` |
| 5 | `s17-r2/junit-a06-native.xml` | `a4579341505d0d85942e1be208cea38d593d80a5` |
| 6 | `s17-r2/junit-b07-native.xml` | `f08ca76129ada357c36c92163ca726548e65dcad` |
| 7 | `s17-r2/junit-f02-native.xml` | `52919e3512b1dccddb5300d7fd4d78b6e5bddd6c` |
| 8 | `s17-r2/junit-f04-native.xml` | `32c8d1b17e6378b165948c63416850266fd4475a` |
| 9 | `s17-r2/junit-g01-native.xml` | `f3fc09a9c496e0d6c28a5a32e533265bbe8caa3a` |
| 10 | `s17-r2/measure_fingerprint.py` | `(evidence script)` |
| 11 | `s17-r2/run_campaign.sh` | `aef215cdaeb0ed2aeee6790a9c04b38b9357e952` |

## Conservation statement

* `s17-r1/` files changed since the R1 publication (`0574bfcc`): **0**.
* Executable files (`*.py`, `*.sh`, configuration) changed between frozen and published:
  **0**. The two scripts in the delta are evidence reproduction scripts inside `s17-r2/`.
* Runtime: `2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860`, 73,340
  entries, byte-identical before/after the R2 campaign.

## What this record does *not* do

It does not re-open G01, restate G01's findings as new work, or authorize a new correction
cycle (`G01_NEW_CORRECTION_CYCLE_REQUIRED=FALSE`). G02 proceeds from this acceptance.
