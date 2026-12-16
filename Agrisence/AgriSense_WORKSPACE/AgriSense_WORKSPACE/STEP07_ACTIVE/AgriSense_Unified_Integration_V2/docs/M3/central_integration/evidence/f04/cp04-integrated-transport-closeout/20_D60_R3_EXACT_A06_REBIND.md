# Directive 60-R3 — Exact A06 Runtime Rebind Record (`F05_D60_R3_EXACT_RUNTIME_REBIND_01`)

**Decision ID:** `F05_D60_R3_EXACT_RUNTIME_REBIND_01`  
**Execution Branch:** `arena/803721a2-agrisence`  
**Entry Head:** `88fdf6d80dd491e59d78c24e9a0e1826760ff773`  
**Amended File:** `tests/f04_a06_binding.py` (prior blob `a0ddc6071c9699fd7a40af7a65571ca4c92dc2f8`)  
**Previous D57 Binding:** Historical and preserved in Git (`f5cb06b238c66437e085cf0f3aed6d04830bae5b`).

---

## 1. Authorized Replacement Binding Constants

- **RUNTIME:** `/home/user/p1-runtime-d60r2`
- **BROKER:** `/home/user/p1-broker-d60r2`
- **EVIDENCE_RELATIVE:** `docs/M3/central_integration/evidence/f04/cp04-integrated-transport-closeout/d60r2-p1-r7f-export`
- **RUN_ID:** `r7-export-20261216T125158Z-bd7553b0`
- **ENTRY / CONTRACT:** `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` / `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a`
- **EXPORT_MANIFEST_SHA256:** `f0a92b79755715618919e8cb0f191fd0ab7b5d72756d561e2ec15fc8567003b5` (`1052` files, `373628` bytes)
- **EXPORT_VERIFICATION_SHA256:** `0da23d8de11b02f41da0ea578e898650b21d181527f89f42c07cea48ec32a253`
- **TARGET_JSON_SHA256:** `c09eabad9b774f94cdef06400f12a4355017549d3e41778e620971161419de5b`
- **C09_JSON_SHA256:** `ef700d7c217c9418b93ec52bc2169a9fc58271957d28c192bb4781422f548f5c`
- **C13_JSON_SHA256:** `a1cce04ddc6c2efe513fe1f4a47fa5950db19b1cca02edb2c37dd07f2d76a142`
- **CAMPAIGN_SUMMARY_SHA256:** `58238ae6d2da47f60508d45e48f5e36e6126966ec278f704275c302993e5c551`
- **C13_FINGERPRINT:** `776c08005688841cf93d44dd8f023c27db8e0e01abf171eac6e1743ff35564ec`
- **BROKER_SHA256:** `2aa24a76f5d7089c4969ef8a895b9830cb472fbe3c510f6569c2a8a53ba40032`
- **PLUGIN_SHA256:** `a045d491372adf163c917c6b6fb93ae2239c8e374f64fe9e886bee3ed924a1b6`
- **PAHO_CLIENT_SHA256:** `5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a`

---

## 2. Mandatory A06 Gate Execution

**Command:**
```bash
PYTHONDONTWRITEBYTECODE=1 \
LD_LIBRARY_PATH=/home/user/p1-runtime-d60r2/deps/lib:/home/user/p1-runtime-d60r2/deps/lib64 \
PYTHONPATH="$WT:$WT/tests:/home/user/p1-broker-d60r2/client/lib/python3.12/site-packages" \
/home/user/p1-runtime-d60r2/venv/bin/python -B -m pytest -o cache_dir=/tmp/pytest_cache_d60r3 \
  tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one \
  tests/test_f04_d40_a06_binding.py \
  --junitxml=".../junit-d60r3-a06-rebind.xml" -v
```

**Outcome:** `10 passed, 0 failed, 0 errors, 0 skipped` (`51.42s`).  
All live identity checks (`3.12.12`, `3.50.4`, `3.0.20`, `1.3.1`, `/proc/self/maps`, `12` C09 native binaries, `1052` manifest entries, full `C13` fingerprint recomputation) and all `9` negative refusal guards passed cleanly.
