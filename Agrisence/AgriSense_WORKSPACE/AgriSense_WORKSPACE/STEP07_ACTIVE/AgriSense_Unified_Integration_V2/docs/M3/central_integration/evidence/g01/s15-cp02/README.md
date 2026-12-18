# GC-S15 CP02 — D50/D52 corrected qualification

The correction and the root cause are documented in `../s15-cp01/README.md` §4. This
directory holds the re-run of the affected controls on the qualified runtime with the broker
actually configured.

| selection | command | result | JUnit |
| --- | --- | --- | --- |
| `tests/test_f04_d50_actual_review.py` + `tests/test_f04_d52_durable_coupled_recovery.py` | `pytest tests/test_f04_d50_actual_review.py tests/test_f04_d52_durable_coupled_recovery.py -q -p no:cacheprovider` | **15 passed / 0 failed / 0 errors / 0 skipped** | `junit-d50-d52-corrected.xml` |

Environment (both files): qualified interpreter `/home/user/p1s10-runtime/venv/bin/python`
(3.12.12), `-B`, `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`,
`PYTHONPATH=<approved broker client>`, `F04_MOSQUITTO=/home/user/p1s10-broker/mosquitto-2.0.23/src/mosquitto`,
`F04_PLUGIN_DIR=/tmp/f04plugin-s14`, `OPENSSL_CONF=/etc/ssl/openssl.cnf`.

Nothing was skipped, no timeout was increased, and no assertion was relaxed. The single
world change is disclosed in the CP01 note: the D52 WAL control drives the operational
gateway with real telemetry, so its world now carries the G01 ownership grant that gateway
requires.

The pre-correction result (19 passed / 13 failed across B07+D50+D52) remains published at
`../s14-cp02/junit-b07-signature-native.xml` and is not overwritten.
