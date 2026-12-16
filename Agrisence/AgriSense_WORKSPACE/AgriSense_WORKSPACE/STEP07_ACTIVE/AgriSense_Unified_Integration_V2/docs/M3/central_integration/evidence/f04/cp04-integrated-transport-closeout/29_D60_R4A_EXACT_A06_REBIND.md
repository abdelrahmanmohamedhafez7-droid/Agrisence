# Directive 60-R4A — Conditional Exact A06 Runtime Rebind (`CP01-B`)

- **Decision ID:** `F05_D60_R4A_CONTINUOUS_RECOVERY_01`
- **Central Authorization ID:** `F05_D60_R4A_CONDITIONAL_EXACT_REBIND_01`
- **Binding File:** `tests/f04_a06_binding.py` (new SHA-256 `542a1086b764ca6cd03663bb35f56fe1ac61a9351387291c6ee39962d7c3ef11`; replaced exact prior SHA-256 `4225d78de9d9923b31e642c5a776fc3d0ac876a0c172b43b139512b931b085f0` / blob `3c8556432e2c53204e13bd2c51703f34aab7b8da`)
- **Export Reference:** `docs/M3/central_integration/evidence/f04/cp04-integrated-transport-closeout/d60r4a-p1-r7f-export` (`run_id=r7-export-20261216T165426Z-d60r4a`)
- **C13 Fingerprint:** `1d3207178a95280b40c31096c029d9d68eb3dd9364a0b302509d5b66e659d2a0`
- **Mandatory 10-Node A06 Suite:** `tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one` + `tests/test_f04_d40_a06_binding.py`
- **Outcome:** **`10 passed, 0 failures, 0 errors, 0 skips`** in `27.60s`
- **JUnit XML:** `junit-d60r4a-a06-rebind.xml` (SHA-256 `b244c39603787d9e468a834a62d76e69bae6292d1b745b919e38baeba013b285`)
- **Control Integrity:** Exact literal target/fingerprint/hash pinning preserved; no generic runtime selector, no environment override, and no weakened refusal checks.
