# CP06-R5 — exact LightGBM tag-mismatch correction (focused evidence)

## Identity and disposition

R5 is a local, focused correction based on published CP06-R4 `3ce20934f233f597e012716e7cbadc412b8ae3c3` (tree `716d093bdcf3e8644e6ad538e3c4e1c9d7ab9dec`, parent `80566961087b781c12fe86725f4d2ade1109ed22`) on `arena/fc6ee1ee-agrisense`. It is **not** a remote publication, full cold recovery, runtime qualification, P1-04 acceptance, or authorization for P1-05.

Historical R4 remains unchanged: cold recovery stopped at C08 after 37 of 122 locked wheel candidates because the locked LightGBM wheel filename tags and its internal WHEEL metadata tags have an empty intersection; C09–C13 were not reached. The R4 partial runtime and its private roots were not modified or rerun.

## Correction

`verified_wheels.py` now recognizes only the exact lock-derived `lightgbm==4.6.0` artifact whose URL, filename, 3,569,831-byte size, archive SHA-256, filename tag set, WHEEL tag set, raw WHEEL byte count, and raw WHEEL SHA-256 all match the recorded exception. The exception produces a structured receipt. It does not relax target compatibility: the filename tag set and internal WHEEL tag set must each be independently supported by the target interpreter. Every other wheel remains subject to the original strict filename/WHEEL intersection and target-tag checks.

Locked archive identity: `cb19b5afea55b5b61cbb2131095f50538bd608a00655f23ad5d25ae3e3bf1c8d`; filename tag `py3-none-manylinux_2_28_x86_64`; WHEEL tag `py3-none-linux_x86_64`; strict intersection: empty. CPython 3.12.12 exposed 987 supported tags and independently supported both tags. The static ABI inspection found the observed ELF dependencies and symbol versions resolvable on this host; that static inspection alone is not a functional-runtime claim.

## Focused validation results

- Implementation syntax/import checks passed; synthetic wheel-helper controls: **35/35**.
- Read-only exact-LightGBM exception and negative controls: **10/10**. These controls did not install the wheel or execute its payload.
- Preserved cold protocol controls: **22/22**; recovery controls: **10/10**; mocked cold wheel-path controls: **4/4**. These are implementation controls, not completed cold stages.
- A fresh owner-private venv was created at `/tmp/p1-cp06-r5-focused.INl5qjgY/lightgbm-install-venv`, separate from the retained R4 partial venv. It used the preserved CPython 3.12.12 interpreter under the R4 runtime root as its base; wheel installs were confined to the disposable venv and private staging root. R4 roots and the lock/canonical freeze were not modified.
- The actual `install_named_wheels` path acquired and installed the exact locked `numpy==2.1.3`, `scipy==1.18.1`, and `lightgbm==4.6.0` candidates. The recorded installed inventory matched those pins plus seeded `pip==25.0.1`; `pip check` passed. The short raw freeze is a focused-subset record, **not** the canonical 123-package freeze.
- LightGBM 4.6.0 imported and loaded both existing cucumber LightGBM model artifacts (`Tair` and `RHair`), verified their 122-feature manifest contract, and produced finite predictions. `ldd` reported all observed native dependencies resolved.
- The existing `tests/test_cucumber_prediction_pipeline.py` regression passed **5/5** in the disposable CPython 3.12.12 venv, including real pipeline artifact inference and XGBoost native-handle cleanup. The first collection attempt lacked the test fixture's locked `rfc8785==0.1.4` dependency; that exact locked wheel was installed via the same verified named-wheel path, then the same test command passed. The successful run used the recorded 12-pin focused inventory and passed `pip check`.
- The historical WHEEL text was reconstructed from the preserved CP06-R4 JSON field `archive_metadata.raw_wheel_metadata_text`, not recovered from a separate original file. The 106 reconstructed bytes match the recorded SHA-256 `f7500c694fe3499b3db6a0c36dbc1ef817ab28f9e62d2c561fd7481a0283a2d3`. CP06-R4 evidence was not edited.

## Still untested / not claimed

No full `recover --cold` or `resume --cold` was run for R5. The complete 123-package lock, C01–C13, the canonical full-environment freeze, C08's full 122 external wheel sequence, C09–C13, broker/Paho, transport/startup, full new-runtime qualification, and clean-host/cross-host transfer remain untested. The focused LightGBM install and five-test application regression are supporting evidence only, not C08 or qualification passes. P1-04 remains not technically candidate-ready and not accepted. No remote write, push, merge, deployment, physical actuation, or P1-05 work occurred.

The read-only R5 ref snapshot contains 30 remote heads and confirms that the P1 ref matched the published R4 entry. No previous snapshot or independent attestation was available to verify protection or preservation of the other 29 heads. The unsupported earlier claim of independent confirmation has been removed from `publication-and-refs.json`.

## Evidence index

- [`publication-and-refs.json`](publication-and-refs.json) and [`remote-refs-at-r5-entry.tsv`](remote-refs-at-r5-entry.tsv): published R4 identity and read-only remote-head snapshot, with the unsupported preservation assertion corrected.
- [`r4-root-survival-and-archive-revalidation.json`](r4-root-survival-and-archive-revalidation.json): read-only R4 root, receipt, and 11 native-archive survival checks.
- [`artifact-abi-inspection.json`](artifact-abi-inspection.json): hash-verified wheel metadata, filename/WHEEL tags, CPython target tags, and static ABI observations.
- [`wheel-helper-controls.json`](wheel-helper-controls.json), [`lightgbm-exception-controls.json`](lightgbm-exception-controls.json), [`cold-protocol-controls.json`](cold-protocol-controls.json), [`recovery-controls.json`](recovery-controls.json), and [`cold-wheel-path-controls.json`](cold-wheel-path-controls.json): focused control receipts and exact reconciled counts.
- [`focused-lightgbm-installation.json`](focused-lightgbm-installation.json) and [`focused-lightgbm-raw-freeze.txt`](focused-lightgbm-raw-freeze.txt): actual named-wheel installs, receipts, `pip check`, native import, and two real LightGBM model smoke checks.
- [`focused-cucumber-regression.json`](focused-cucumber-regression.json) and [`focused-cucumber-raw-freeze.txt`](focused-cucumber-raw-freeze.txt): exact focused inventory and five existing application regression tests.
- [`implementation-validation.json`](implementation-validation.json): source digests, syntax/import pass, and reconciled control receipt hashes/counts.
- [`lightgbm-4.6.0.WHEEL.reconstructed.txt`](lightgbm-4.6.0.WHEEL.reconstructed.txt) and [`documentary-wheel-reconstruction.json`](documentary-wheel-reconstruction.json): explicitly labeled documentary reconstruction and verified digest.
- [`evidence-manifest.json`](evidence-manifest.json): size/hash inventory of this R5 evidence set (self-excluded).
