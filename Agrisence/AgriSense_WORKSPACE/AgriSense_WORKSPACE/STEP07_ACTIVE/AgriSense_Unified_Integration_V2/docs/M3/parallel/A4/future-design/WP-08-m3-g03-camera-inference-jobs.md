# WP-08 — M3-G03 — Camera capture scheduling, durable storage, inference jobs

Status: PLANNED (future work package; design/test plan only) · Lane: A4 (preparation) · Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/integration-preparation`).

> This is a downstream work package prepared by the A4 integration lane. It performs NO executable production change (NO_DOWNSTREAM_IMPLEMENTATION). Execution happens only at its named gate with owner/coordinator authorization. Contract status vocabulary: `IMPLEMENTED_AT_R12` / `REFERENCE_OFFLINE_ONLY` / `PLANNED` / `BLOCKED` / `FIXTURE_ONLY` (implementation vs evidence status always kept separate).

## 1. Purpose and scope

M3-G03 prepares the downstream stage named by V4 and the A4 handoff §A4-05 table. Scope of THIS package: an exact, source-grounded crosswalk (current assets, prerequisites, open decisions, candidate data/contracts, test obligations, DoD) so the future stage executes without re-discovery or re-design. Handoff-doc §A4-05 table text transcribed at A4-05 execution time (the uploaded handoff document lives outside the repository); quotations below are the lane's recorded copy.

## 2. Source paths and symbols to reuse — source paths and symbols to reuse

All paths are relative to the backend root at the frozen baseline; hashes computed at build time (a missing citation fails the build):

| Path | Role | sha256 @ baseline | Bytes |
|---|---|---|---|
| `agrisense/images.py` | existing image validation/preprocessing path (reuse base) | `fdaf1aa3524050a60a1f8ec078d2028d0ec2d35e93717ca07b8bb37ac0e87f3f` | 3238 |
| `api/app.py` | R12 synchronous multipart POST /api/v1/disease/predict (+ workflow /monitor image path) | `aae28c6dd1b0b028f24971cb5832bde28fd6c13b9c7b722c297eb4ad72686ce2` | 120591 |
| `contracts/f01/vectors/v2/vectors.json` | image_upload/image_receipt/capture_* vectors (15 MiB bound, durable-receipt semantics) | `2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848` | 88387 |
| `docs/M3/M3_F_F01_OWNER_BASELINE_ACCEPTANCE.md` | Gate A: JPEG receipt vs inference distinction preserved | `dfb808fe117056b70d5430643cd69ecb64391b9fc6c83b53a73956658a27bfe6` | 3360 |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | V4 §6.7 G03 row | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` | 71112 |

## 3. Current code/assets at the R12 baseline

R12 image path is synchronous multipart disease prediction + workflow monitor image branch (A4-01: M3-G03 PLANNED; image capture storage + async inference pipeline BLOCKED). F01 defines capture_request/capture_status/image_upload/image_receipt with the 15,728,640-byte bound and durable-receipt semantics. No capture scheduler, job queue, or protected image storage exists.

## 4. Accepted predecessors and evidence

Named prerequisites (handoff gate): 'actual secure transport + reviewed storage' — F04 transport and B4/G01-class storage decisions. A2 lane owns the isolated disease implementation; its provisional interface changes require central review before update (handoff).

## 5. Prerequisites and execution gate

Execution gate (handoff): after actual secure transport + reviewed storage. V4 G03 acceptance: JPEG size limit per F01 15 MiB, verify actual bytes/metadata/digest; duplicate upload dedup; invalid/wrong device/crop rejected; restart/retry; upload receipt != inference success; no invented image or diagnosis; storage retention/access review.

## 6. Boundaries and prohibitions

No capture transport implementation in A4 (no new camera capture transport — V4 S4 note). No invented diagnoses or automatic treatment. Receipt must never be presented as inference. No crop substitution (unsupported crop never receives another crop's model).

## 7. Open decisions (owner/coordinator)

Owner/coordinator: retention policy; storage engine decision (ties to G01 engine decision); A2 provisional-interface central review outcome; camera hardware specifics stay M4-C.

## 8. Candidate data and contract changes (proposals only)

Candidate (proposal only): capture/job IDs; authenticated device/scope/time/crop binding; streamed JPEG size/type/quality checks; protected image storage with hash; durable receipt; independent inference job consuming receipts; Rule5 guidance linkage (synchronous at R12 via existing routes until G03 lands).

## 9. Test obligations

Handoff G03 'Outputs now' (transcribed): camera capture/job IDs, ownership/storage retention/auth/digest, duplicate/lost receipt vs inference, real model/R5 test plan. Concretely: duplicate-upload dedup; lost-receipt retry; wrong-device/wrong-crop rejection; digest mismatch rejection; >15 MiB rejection; restart mid-job; receipt-vs-inference separation tests; real tomato/cucumber model + Rule5 boundary tests; corrupt/unsupported image propagation (invalid errors not hidden as model absence).

## 10. Evidence and definition of done

DoD: every s9 case specified; receipt/inference distinction provable in UI+API surfaces; real-model tests use actual frozen artifacts (no invented inference); A2 central-review dependency tracked; evidence on integration SHA.

## 11. Dependencies on other lanes/workstreams

A2 lane: disease implementation (provisional interfaces need central review); F04: transport for camera streams; G01: storage/ownership; G02: capture job scheduling; external ESP32-CAM team: actual capture device (pending, never claimed).

## 12. Risks and failure modes

Receipt-as-diagnosis confusion (mitigation: explicit status separation tests); storage growth (mitigation: retention review); crop substitution bugs (mitigation: negative vectors); invented images (mitigation: real-bytes-only rule + digest checks).

## 13. Distinctions from similarly named or related work

G03 != S4 (the isolated A2 disease candidate is accepted and frozen as separate candidate identities — accepted executable 71a9df1fabd70e75d938c0ddedcd270b30f7605c, frozen evidence HEAD 73075c2952d1fc4d42a82735e09a883f5443d150 — but it is NOT integrated into the immutable R12 baseline and integrated S4 acceptance remains pending; G03 owns capture scheduling + durable jobs); G03 != F01 image vectors (accepted reference, reused not redefined); G03 != M4-C camera hardware verification (physical gate).

## 14. Status vocabulary and non-commitment

Package status: PLANNED. Evidence status of THIS document: source-grounded crosswalk at `d57dfd05`; no execution evidence exists or is claimed. Preparation artifacts (A4-01 inventory, A4-02/A4-03 packages, A4-04 GUI fixtures) are REFERENCE_OFFLINE_ONLY / FIXTURE_ONLY inputs, never acceptance evidence for this package. Nothing here commits any lane, gate, owner or timeline; the central coordinator and owner decide execution. PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.
