# R7 Final Actual Qualification Execution Packet (Authorized Gate Only)

**Status:** Development readiness packet only; actual cold recovery/resume, native build, package install, broker build/start, and model inference are **NOT authorized** by Directive 29.

## 1. Immutable Execution Pinning Setup

1. Publish/accept the immutable execution commit `<PINNED_COMMIT>` on `arena/f4ef7b58-agrisence` (and `parallel/p1-runtime-recovery`).
2. Create an isolated, detached read-only execution checkout outside `/home/user/Agrisence` and outside the three runtime/broker/evidence roots:
   ```bash
   git clone file:///home/user/Agrisence "<EXEC_CHECKOUT>"
   git -C "<EXEC_CHECKOUT>" checkout --detach "<PINNED_COMMIT>"
   git -C "<EXEC_CHECKOUT>" merge-base --is-ancestor 0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f "<PINNED_COMMIT>"
   git -C "<EXEC_CHECKOUT>" status --porcelain --untracked-files=all
   ```
3. Create three fresh, empty, non-overlapping `0700` owner-private directories (`<RUNTIME_ROOT>`, `<BROKER_ROOT>`, `<EVIDENCE_ROOT>`) outside `<EXEC_CHECKOUT>` and `/home/user/Agrisence`.
4. Keep `/home/user/Agrisence` on `arena/f4ef7b58-agrisence` solely as the evidence publication workspace so committing/pushing `R7-A..R7-F` exports never mutates `<EXEC_CHECKOUT>`.

## 2. Allocation Resource & Survivability Accounting

- **Filesystem:** `/home/user`, `/tmp`, and `/home/user/Agrisence` share `/dev/vda` (`ext4`). Observed at R7.3 preflight: `20,023,767,040` free bytes (~`18.65 GiB`), `5,688,799` free inodes.
- **CPU / RAM / Cgroup:** `CPU_AFFINITY_SLOTS=2` (`[0, 1]`), `AVAILABLE_RAM_KIB=3718468`, cgroup `memory.max=3997061120` (~`3.72 GiB`), `cpu.max=max 100000`.
- **Stage Space & Margin:** `C02` requires `16,106,127,360` B (`15 GiB`); `C03` downloads 11 archives (`~0.75 GiB`); `C05–C07` native build consumes ~`1.4–2.0 GiB`; `C08` requires `11,811,160,064` B (`11 GiB`) free *plus* `805,306,368` B floor *plus* `2x` unpacked wheel reserve; `C10` builds Mosquitto/plugin/Paho (`0.5 GiB` gate); progressive records and any quarantined failed attempt directories share this same filesystem. Execute `R7-A..R7-F` within **one surviving allocation** with immediate per-batch export; if target roots are lost after an idle boundary, do not claim same-target resume, do not relocate installed nonrelocatable prefixes, and do not rebind `target.json`.

## 3. Finite Six-Batch Execution Sequence (`--stop-after`)

Let `S_EXEC="<EXEC_CHECKOUT>/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/scripts/parallel/p1-runtime"` and `S_PUB="/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/scripts/parallel/p1-runtime"` and `OUT_BASE="/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P1-runtime/evidence/R7-CAMPAIGN/<RUN_ID>"`.

| Batch | Stages | Command (`recover_runtime.py`) | Expected Exit / Disposition | Durable Export Command (`export_cold_evidence.py`) |
| --- | --- | --- | --- | --- |
| `R7-A` | `C01–C03` | `python3 -B "$S_EXEC/recover_runtime.py" recover --cold --prefix "<RUNTIME_ROOT>" --broker "<BROKER_ROOT>" --evidence "<EVIDENCE_ROOT>" --entry "<PINNED_COMMIT>" --stop-after C03` | `10` / `PARTIAL_STOPPED_AFTER_C03` | `python3 -B "$S_PUB/export_cold_evidence.py" --evidence "<EVIDENCE_ROOT>" --dest "$OUT_BASE/R7-A" --entry "<PINNED_COMMIT>" --run-id "<RUN_ID>" --batch-id R7-A` |
| `R7-B` | `C04–C07` | `python3 -B "$S_EXEC/recover_runtime.py" resume --cold --prefix "<RUNTIME_ROOT>" --broker "<BROKER_ROOT>" --evidence "<EVIDENCE_ROOT>" --entry "<PINNED_COMMIT>" --stop-after C07` | `10` / `PARTIAL_STOPPED_AFTER_C07` | `python3 -B "$S_PUB/export_cold_evidence.py" --evidence "<EVIDENCE_ROOT>" --dest "$OUT_BASE/R7-B" --entry "<PINNED_COMMIT>" --run-id "<RUN_ID>" --batch-id R7-B` |
| `R7-C` | `C08` | `python3 -B "$S_EXEC/recover_runtime.py" resume --cold --prefix "<RUNTIME_ROOT>" --broker "<BROKER_ROOT>" --evidence "<EVIDENCE_ROOT>" --entry "<PINNED_COMMIT>" --stop-after C08` | `10` / `PARTIAL_STOPPED_AFTER_C08` | `python3 -B "$S_PUB/export_cold_evidence.py" --evidence "<EVIDENCE_ROOT>" --dest "$OUT_BASE/R7-C" --entry "<PINNED_COMMIT>" --run-id "<RUN_ID>" --batch-id R7-C` |
| `R7-D` | `C09–C10` | `python3 -B "$S_EXEC/recover_runtime.py" resume --cold --prefix "<RUNTIME_ROOT>" --broker "<BROKER_ROOT>" --evidence "<EVIDENCE_ROOT>" --entry "<PINNED_COMMIT>" --stop-after C10` | `10` / `PARTIAL_STOPPED_AFTER_C10` | `python3 -B "$S_PUB/export_cold_evidence.py" --evidence "<EVIDENCE_ROOT>" --dest "$OUT_BASE/R7-D" --entry "<PINNED_COMMIT>" --run-id "<RUN_ID>" --batch-id R7-D` |
| `R7-E` | `C11–C13` | `python3 -B "$S_EXEC/recover_runtime.py" resume --cold --prefix "<RUNTIME_ROOT>" --broker "<BROKER_ROOT>" --evidence "<EVIDENCE_ROOT>" --entry "<PINNED_COMMIT>" --stop-after C13` | `0` / `COLD_RUNTIME_QUALIFIED` | `python3 -B "$S_PUB/export_cold_evidence.py" --evidence "<EVIDENCE_ROOT>" --dest "$OUT_BASE/R7-E" --entry "<PINNED_COMMIT>" --run-id "<RUN_ID>" --batch-id R7-E` |
| `R7-F` | `C01–C13` resume | `python3 -B "$S_EXEC/recover_runtime.py" resume --cold --prefix "<RUNTIME_ROOT>" --broker "<BROKER_ROOT>" --evidence "<EVIDENCE_ROOT>" --entry "<PINNED_COMMIT>"` | `0` / `COLD_RUNTIME_QUALIFIED` | `python3 -B "$S_PUB/export_cold_evidence.py" --evidence "<EVIDENCE_ROOT>" --dest "$OUT_BASE/R7-F" --entry "<PINNED_COMMIT>" --run-id "<RUN_ID>" --batch-id R7-F` |

On any batch failure (`exit 20`), immediately run `export_cold_evidence.py` with `--batch-id <BATCH>-FAIL` to durably capture exact `first_failure`, progressive partial records, and receipt history before stopping.
