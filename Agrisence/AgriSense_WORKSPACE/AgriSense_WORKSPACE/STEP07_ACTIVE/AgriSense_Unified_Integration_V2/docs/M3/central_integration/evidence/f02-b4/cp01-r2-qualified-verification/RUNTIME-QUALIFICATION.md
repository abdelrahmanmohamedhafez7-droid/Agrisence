# CP01-R2 — runtime reconstruction outcome and qualification

**CHECKPOINT** `F02_B4_CP01_R2_QUALIFIED_VERIFICATION`

## 1. Survival

```text
RUNTIME_SURVIVAL=FAILED_NOT_SURVIVED
```

The R1 runtime and its venv are absent. There was no surviving runtime to
revalidate, so the single authorized reconstruction was used.

## 2. Reproduced identity — every core pin matched

| Component | Required | Reproduced | Match |
|---|---|---|---|
| CPython | 3.12.12 | 3.12.12 | **yes** |
| SQLite | 3.50.4 | 3.50.4 | **yes** |
| OpenSSL | 3.0.20 | 3.0.20 | **yes** |
| zlib runtime | 1.3.1 | 1.3.1 | **yes** |
| platform | linux-x86_64 | x86_64 glibc | yes |

Independent corroboration: the reproduced
`SQLITE_SOURCE_ID` is
`2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3`,
which is **byte-identical** to the source id recorded in the repository's
`M3_F_F02_B3_2_CLOSURE_EVIDENCE.md` for the accepted runtime. That is an
independent match on something more specific than a version string.

## 3. What did NOT match — stated plainly

```text
PACKAGE_FREEZE_ENTRIES  required 123   reproduced 21
PACKAGE_FREEZE_SHA256   required 75d305cf…3597   reproduced 442be244…815f
PTH_SHA256              required 2638ce9e…d224   not reproduced
```

The exact 123-entry freeze list **is not preserved anywhere in this repository**.
Only its digest survives, in prose in the closure documents. A digest cannot be
inverted, so the original package set cannot be reconstructed from it. This is
reported as an unreproduced identity, **not** approximated or declared equal.

The R1 runtime carried a heavy scientific stack (Torch 2.11.0+cu130,
TorchVision, TensorFlow 2.20.0, Keras, OpenCV, CatBoost, LightGBM, XGBoost,
NumPy, pandas, Ultralytics, pi-heif), which is what makes 123 entries plausible.
Those packages are **not** installed here.

## 4. Why that gap does not contaminate the B4 result — measured, not assumed

The executed population was checked for heavy-stack dependence:

```text
grep for torch/tensorflow/cv2/numpy/pandas/keras/sklearn/catboost/lightgbm/xgboost
in all seven B4 modules and the five B3 neighbour modules  ->  NO MATCHES
in api/app.py, services/persistence.py, iot/f02_b23_executor.py,
   iot/f02_ingest.py                                       ->  NO MATCHES
```

So no executed node on the B4/B3 paths imports the packages that are missing. The
freeze mismatch is real, and it is **not** a confounder for these executions.

## 5. Executions on the reconstructed runtime

```text
B4 FULL POPULATION      96 passed (41 + 17 + 11 + 10 + 5 + 3 + 9)
  including the guard   test_repository_database_is_never_created_by_ingress  PASSED
  deselects             0
B3 NEIGHBOUR SET        146 passed
                        (17 + 43 + 27 + 32 + 27 incl. the previously excluded module)
DEFAULT DATABASE        ABSENT before collection and after execution
```

## 6. Broader sweep, and honest classification of its failures

A wider B3.1/B3.2 sweep measured:

```text
971 passed, 7 failed  (978 nodes)
```

The 7 failures are in `test_f02_b3_2_s2_r1.py`. They were classified by
**differential execution**, not by narrative:

| Runtime | Result on `test_f02_b3_2_s2_r1.py` |
|---|---|
| host (py 3.11.2 / sqlite 3.40.1) | 6 failed, 99 passed |
| reconstructed (py 3.12.12 / sqlite 3.50.4) | 6 failed, 99 passed |

Identical on both, so they are **pre-existing and runtime-independent** — not
caused by the reconstruction and not caused by R2 changes. They are outside the
B4 population and are **not** counted as passing.

## 7. Scope statement

This runtime is sufficient to execute the B4 population and the B3 neighbour set,
and it reproduces every core component pin including the SQLite source id.

It is **not** a byte-identical reproduction of the lost R1 runtime, because the
package freeze cannot be reconstructed from a surviving digest. No claim of
native equivalence is made. `ADDITIONAL_RECONSTRUCTIONS=0` is respected: this was
the single authorized build.
