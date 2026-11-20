# AgriSense — Gate04 P6 Formal Closure Audit (Windows)

التاريخ UTC: 2026-11-18T20:57:01.564170+00:00

**القرار:** `CONDITIONAL_SOFTWARE_BASELINE_ACCEPTED_OPEN_LIMITATIONS`

هذا التقرير يعتمد على Evidence محفوظة في مجلد `_GATES` وفحص SHA-256 مباشر للـSource الحالي؛ لا يُعيد تشغيل الاختبارات أو Open-Meteo ولا يثبت دقة زراعية.

- Source hashes: **292 / 292**، Hardware adapter ما زال Disabled.
- Previous Windows regression (P5): **897 passed, 2 skipped**.
- Previous P5 Lifecycle: **54 passed**؛ P5 Matrix: **19 passed**.
- Current project source/reg DB not modified by P6. No model inference, sensor ingestion or network call during P6.

| Workstream | نتيجة قبول نطاق البرمجيات | القيود المعلنة |
|---|---|---|
| 04A Weather | `PASS_TESTED_SCOPE` | Live Cairo demo test; Weather is context, not approved planting scoring; future availability not guaranteed. |
| 04B Crop Ranking | `PARTIAL_RESEARCH_ONLY` | Opt-in sensor screening only. Eight research candidates not activated; no field-approved comparable multi-crop recommendation. |
| 04C Decision Engine | `PASS_STRUCTURAL_ONLY` | Branching and safety accepted; agronomic conflict resolution/field thresholds unvalidated; disease weights smoke not accuracy validation. |
| 04D Component Lifecycle | `PASS_TESTED_SCOPE` | Temporary profile/registry lifecycle and rollback only; new research crop promotion not tested as approved production activation. |
| 04E Simulation / IoT | `PARTIAL_TEST_DRIVER_NOOP` | Test driver with virtual no-op ACK; no production simulator ingestion bridge or external simulator, no agronomic dynamics, no physical commands. |

## قرار Gate04

**لا نعلن `FULL_GATE04_COMPLETE` أو صلاحية زراعية ميدانية.**
الجزء البرمجي الحالي ذو حدود محددة مؤهل للدخول في اختبارات Gate05 المشروطة، ولا يعني إغلاق البنود غير المنفذة.

## العناصر المفتوحة (لا تتحول إلى PASS باجتياز Tests)

1. Crop Profiles للمحاصيل الجديدة لم تعتمد لمصر أو Calibration; الـP2B Screening فقط بحثية وتعمل عند Opt-in.
2. تعارضات القواعد الزراعية والعتبات لم تُثبت بالميدان؛ Safety blocking ناجح على مستوى العقد البرمجي.
3. Simulator الفريق الخارجي / Production Ingestion Bridge / Feedback الزراعية الفعلية لم تنفذ؛ P4A مجرد Software Test Driver وNo-op.
4. أوزان Disease Models اختبرت تشغيليًا بصور صناعية فقط؛ لم تثبت دقة ميدانية.
5. 2 Skipped من Regression الأساسية قائمة في نتائج Windows المقبولة؛ يجب توثيق سببها في Gate05 ولا يُعدان Passed.
6. لا توجد موافقة لتشغيل Physical ESP32 أو مضخات أو أوامر ري.

## Gate05 — Next

تبدأ Gate05 باختبارات E2E للست رحلات/10 variations، وحالات weather failure, scope, stale samples, image/Rule5, climate guard, crop screening, history, lifecycle, virtual ACK، مع فصل external dependencies في التقرير النهائي.

## Evidence snapshots (SHA-256 of files read at audit time)

| Stage | SHA-256 |
|---|---|
| M11A | `3ef6819bb2dcc5ec4e74c729e1ebb444048f681f7431478b3f8747e88b414110` |
| M11B | `1c4937ccaa4445b4ec64c0d7f74185f9e4630d115d62057ea564ee1791e56a11` |
| M11C | `19d42df91f2f9420c9ebbf5edf0ba3331ad633cda88f00bf944bf110cbaf51ff` |
| M11D | `b811fbdac640e4d35f7e7474030d52d25f28d7cc5f1c196ef05ea9d99309c5b5` |
| P1A | `f00a4cb2620d05018e46126dc81319a382f6f1e4b2bb48e2d7b66ad86444b25b` |
| P1A_SMOKE | `b087b3e9716f265e10ca1adf8de4cd025d964b09740fec96fa3ea133b0587fcc` |
| P1B | `0afcec8e62c09a744d249d5277b7a0604a699553c1e39a1cd748ba471830b407` |
| P2B | `7f1cd43fd6de30196eb4b5a32214716833a0e2f4a5e1eaa2107bcb404b2ae8c1` |
| P2B_SMOKE | `5b973c88a43b9b16d7e74cfeb1a0d3e3c17fcc01fa8723ef520b86cf94c10db2` |
| P3 | `a6a116ce6db87a3164d25a0aac55b34cb29a33ea211badeb7737d9c92bd416e9` |
| P4A | `d14a0ef5f6cba6e286b524496f3be7dd3e2a7823823846f8627f66d670f736b9` |
| P5 | `58ed0ab03229a5379f9fbb15f43b0c4430ee242070a1be2dd5f76c6815dcdfb3` |

تقرير P6 لا يعدّل Step06 المرجعي أو الكود/الأوزان/قواعد بيانات Step07.
