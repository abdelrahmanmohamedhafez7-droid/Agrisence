# S07-CP01 — accepted exporter, complete C13 export, live identity

## The S06 "paho blocker" was not established — Central was right

`paho` is deliberately **excluded** from the scientific venv; C10 installs it in a
separate broker-client environment. Verified live on the existing qualified target:

| property | observed |
|---|---|
| executing interpreter | `/home/user/p1s04-runtime/venv/bin/python` |
| resolved interpreter | `/home/user/p1s04-runtime/python312/bin/python3.12` |
| `sys.prefix` | `/home/user/p1s04-runtime/venv` |
| `sys.base_prefix` | `/home/user/p1s04-runtime/python312` |
| CPython / SQLite / OpenSSL / zlib | 3.12.12 / 3.50.4 / 3.0.20 / 1.3.1 |
| **paho module file** | `/home/user/p1s04-broker/client/lib/python3.12/site-packages/paho/mqtt/client.py` |
| **paho version** | **2.1.0** (`paho_mqtt-2.1.0.dist-info`) |
| numpy | 2.1.3 |
| launch | `PYTHONPATH=<broker client site-packages> <runtime venv python> -B -m pytest` |

The scientific venv links no `paho` `.pth`; C13 recorded only
`distutils-precedence.pth`. Import provenance is exactly the contract in
`tests/f04_a06_binding.py::verify_live`.

## Runtime mutation discovered and reversed

Running the S06 A06 collection with that interpreter wrote **30 pytest-tagged
bytecode artifacts** (`cpython-312-pytest-9.2.0.pyc`, mtime 00:38:38) into
`venv/lib/python3.12/site-packages`. That changed the qualified file payload and
made the recomputed fingerprint `74816a4d…` differ from C13's `c4405921…`.

Exact reversal: those 30 files (all with mtime after the C13 closeout at 00:31)
were removed, empty `__pycache__` directories pruned, and every subsequent
invocation uses `-B` plus `PYTHONDONTWRITEBYTECODE=1`. The fingerprint then
**reproduced exactly**: `c4405921dd7648b7154820b42ce082f3cf4123ad80558054c0211ccb7c13ba25`.
`C13_LIVE_IDENTITY_VERIFIED=TRUE` — the identity is now verified by recomputation,
not by trusting a receipt.

## Complete export via the accepted P1 exporter

`scripts/parallel/p1-runtime/export_cold_evidence.py` from the immutable P1 source
(`parallel/p1-runtime-recovery`, HEAD `ad830a79…`), invoked with a pinned clean
checkout of the executable:

```
git clone --shared --no-checkout … /tmp/exec-f2b79
git -C /tmp/exec-f2b79 checkout --detach f2b79f4580686f2c9b71614b335bb06bd35d9e1f
/home/user/p1s04-runtime/venv/bin/python export_cold_evidence.py \
  --evidence /home/user/p1s04-evidence \
  --dest docs/M3/central_integration/evidence/g01/s07-cp01/p1-runtime-export \
  --entry f2b79f4580686f2c9b71614b335bb06bd35d9e1f \
  --exec-repo /tmp/exec-f2b79 --pub-repo /home/user/Agrisence \
  --run-id r7-export-20261218T005000Z-p1s04
```

Exporter result: `status=EXPORTED`, `verification.status=PASS`,
`exact_byte_identity_verified=true`, `manifest_coverage_exact=true`,
**830 verified files**, schema `p1-cold-export-manifest-v1`,
`campaign_disposition=FULL_COLD_RUNTIME_QUALIFIED`,
`evidence_origin=ACTUAL_RUNTIME_EVIDENCE`.

The export carries `target.json`, `stages/C01…C13` (attempt + stage), `history/`,
`progress/`, `qualification/` (C09 native, C10 broker/client, C11 transport, C12
models), `campaign-summary.json`, `export-manifest.json`, `export-verification.json`.
No native binary, runtime environment, credential or private key is committed —
the exporter refuses those extensions and scans for secrets.

**Old-to-new replacement tuple**

| field | historical (D60R4A) | current (p1s04 / S07) |
|---|---|---|
| runtime | `/home/user/p1-runtime-d60r4a` | `/home/user/p1s04-runtime` |
| broker | `/home/user/p1-broker-d60r4a` | `/home/user/p1s04-broker` |
| evidence | `…/f04/cp04-integrated-transport-closeout/d60r4a-p1-r7f-export` | `…/g01/s07-cp01/p1-runtime-export` |
| manifest | `574a07f8…` (373626 B, 1052 files) | `c12774eb…` (285616 B, 830 files) |
| fingerprint | `1d320717…` | `c4405921…` |
| broker binary | `67dc6f5e…` | `7903e530…` |
| plugin | `e2946edb…` | `3647494f…` |
| paho client | `5a3f0f73…` | `5a3f0f73…` (unchanged) |
