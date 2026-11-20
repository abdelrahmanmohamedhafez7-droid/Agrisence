# AgriSense AI — Master Baseline & Workflow Reference Before Rule-to-Rule Integration

> **وثيقة تثبيت الوضع السابق قبل البدء في مراحل الربط الجديدة (Step07 / Step08)**  
> **تاريخ التوثيق:** 17 نوفمبر 2026  
> **الحالة:** سجل مرجعي للحالة المنفذة والمثبتة حتى Step06، ونسخة العمل Step07، وتحليل أولي لمتطلبات الـWorkflow الجديدة والقديمة. **هذه الوثيقة ليست دليلًا على إنجاز مراحل Rule-to-Rule السبع؛ لم يبدأ تنفيذها بعد.**

---

## 0. القرار التنفيذي في سطرين

- **نسخة التطوير الوحيدة:** `STEP07_ACTIVE/AgriSense_Unified_Integration_V2`؛ نطبق عليها التعديلات والاختبارات الجديدة. وقد نجح اختبارها بعد النقل على Windows.
- **المرجع الثابت/النسخة الاحتياطية المعتمدة تقنيًا:** `AgriSense_Unified_Integration_V2_Step06_Windows_Accepted.zip` داخل `system/6/FINAL_HANDOFF`؛ **لا نعدّل الـZIP**. النسخ Step01–Step05 تؤرشف ولا تستخدم للتطوير الجاري.

**مهم:** قبول هندسة التكامل لا يساوي اعتمادًا زراعيًا أو تشخيصًا علميًا موثوقًا أو صلاحية تشغيل مضخات وأجهزة حقيقية.

---

## 1. هدف المشروع ونطاق العمل

AgriSense AI نظام زراعة ذكية لمحصولَي **الخيار (Cucumber)** و**الطماطم (Tomato)** في الإصدار الحالي. يدعم:

1. **Open Field** — أرض زراعية مفتوحة.
2. **Greenhouse** — صوبة.
3. في كل بيئة: **Recommend Crop**، أو **Plant Selected Crop**، أو **Monitor Existing Crop**.
4. دمج بيانات التربة والطقس وقياسات الصوبة والصور، مع تشغيل الموديل والـRule المناسبين عند توفر المدخلات.
5. تقديم تحليل وتوصيات وتحذيرات، وإتاحة عقود برمجية للـSimulation والـEmbedded/ESP32 والـFlutter.

### حدود مسؤولية تسليم AI/Backend

الهدف من Step07 وStep08 هو إتمام **AI Models + Rules + Cross-Rule Orchestration + Backend/API Contracts + Tests + Handoff** برمجيًا؛ **ليس** الادعاء باكتمال تطبيق Flutter أو تنفيذ Embedded أو Simulation ديناميكية أو تأهيل الإنتاج الحقلي. سنجهز واجهات قابلة للربط مع الفرق، من غير أن نَعِد أن الأجهزة ستعمل تلقائيًا بمجرد نسخ المشروع.

---

## 2. المصادر التي استندت إليها هذه الوثيقة وترتيب الرجوع إليها

### 2.1 ملفات الـWorkflow التي قدمها صاحب المشروع

| المرجع | ما يتضمنه | كيفية استخدامه |
|---|---|---|
| `AgriSense_Final_Workflow_AR (1).png` | رسم عربي مجمّع: اختيار المستخدم، أرض جديدة/نبات موجود، قراءات وصورة، محرك قرار، فرق Open Field والصوبة، حلقة قياس ومحاكاة، Dashboard/DB | مرجع بصري للهدف النهائي، **لا يُفهم منه أن كل صندوق منفّذ بالفعل** |
| `final flow(2).jpeg` | رسم إنجليزي قديم/تفصيلي لمسارات New Land وExisting Plant، ويذكر Severity وActuators وClosed Loop | مرجع متطلبات تاريخي؛ نُظهر الاختلافات بدل دمجها بالافتراض |
| `text flow(2).txt` | 4 مسارات نصية A/B/C/D: جديد/موجود × أرض مفتوحة/صوبة، مع Soil/Weather/Image/Severity/Decision/Feedback | وصف مطوّل للمسارات والوظائف المستهدفة |
| `نص ملصق(20261117-204600).txt` | **System Integration & Workflow Requirements**: ثلاث عمليات في بيئتين، مسؤوليات Rules، قابلية الإدارة، الاختبارات، دعم ESP32 المستقبلي | قائمة متطلبات رسمية نتحقق منها بندًا بندًا؛ لا نخلط بين «مطلوب» و«منفّذ» |

### 2.2 مصادر الكود والإصدارات

- `AgriSense_AI_V1.2.4_Patch01_CLEAN_HANDOFF .zip`: مصدر فريق المناخ، قواعد **1–4**، ومكونات الحساسات والخدمات الأساسية.
- عمل الأمراض السابق **V1.5**: موديل الخيار والطماطم + **Rule 5**، مع Guidance **integrated_v1_6 (Draft)** والرجوع إلى v1.4.
- `AgriSense_Unified_Integration_V2_Step06_Windows_Accepted.zip`: **مصدر الحقيقة البرمجية للنسخة المقبولة تقنيًا قبل تطوير Rule-to-Rule**؛ هذه الوثيقة راجعت أيضًا ملفات منه، منها `api/unified_workflow.py` و`services/preplanting_service.py` و`config/workflow_graph.json`.
- تقارير المراحل: `AgriSense_Step01_Integration_Baseline_Checkpoint_AR.md` إلى `AgriSense_Step06_Windows_Acceptance_Handoff_AR.md`.
- أدلة التشغيل التي أرسلها صاحب المشروع من Windows: الاختبارات العامة، الـPreflight، الصور الحقيقية، الـ10 Workflows، دورتا المناخ، فحص Rule 3 وأمان Rule 4، والتحقق من Step07 بعد النقل.

**قاعدة ترتيب الاختلافات:** العقود والكود الموثّق في Step06 تحدد **ما هو منفّذ حاليًا**؛ الرسومات والنصوص تحدد **ما هو مطلوب نهائيًا**. أي تعارض أو ميزة تاريخية غير مثبتة يدخل قائمة فجوات/قرارات Step07، ولا نضيفها تلقائيًا وكأنها متفق عليها وظيفيًا.

---

## 3. سجل الإنجاز — من أول الدمج إلى Step06

| المرحلة | العمل المنجز | دليل القبول/حدوده |
|---|---|---|
| **Step01 — Integration Baseline** | اختيار مصادر الفريق Rules1–4 والمناخ، ومصادر الأمراض وRule5؛ دمج في حزمة منفصلة، وحفظ ملفات الفريق دون حذف | تطابق البصمات، **319 passed** في النسخة المعزولة الأولى؛ ليس Windows |
| **Step02 — Unified Architecture & API** | تطبيق FastAPI واحد `api.app:app`، دمج Routes الفريق والأمراض، صحة المسارات وCORS اختياري لـFlutter Web | **324 passed** في بيئة الدمج، و**41 Method+Route فريدًا** وفق تقرير Step02 |
| **Step03 — Workflow 10 Scenarios** | ست مجموعات منطقيًا وعشر حالات قبول فعلية؛ Rule1→Rule2 قبل الزراعة؛ متابعة مع فروع مرض/مناخ اختيارية؛ التحقق من الـWorkflow Graph | **354 passed** في بيئة الدمج؛ أمثلة سيناريوهات وتقارير JSON |
| **Step04 — Disease + Rule5** | توجيه صور المحصول للموديل المناسب، إرشادات Rule5، دعم تحديد إصدار مرض مسجل، وإشارة بيئية استشارية لا تشغل أجهزة | **378 passed** في بيئة الدمج؛ اختبار صور حقيقي لاحقًا على Windows |
| **Step05 — Lifecycle & Guidance** | فحص تغطية Guidance لفئات المرض الـ16، طبقة Release/Preflight/Activate/Rollback/Recover، حماية الاعتماديات وCrop Profiles | **394 passed** في بيئة بناء Step05؛ التبديل متعدد السجلات ليس Atomic مع خادم حي |
| **Step06 — Windows Technical Acceptance** | إصلاح توافق اختبارين مع FastAPI الأحدث **فقط في الاختبارات**، تشغيل بايثون/TF/PyTorch/CUDA والنماذج والـ10 Workflows والتحقق من Rule3/Rule4 | Windows: **393 passed + 1 skipped + 1 warning، 0 failed**؛ اختبارات Live منفصلة نجحت؛ تحذير اعتمادات زراعية |
| **Step07 — Active Workspace** | فك نسخة Step06 للعمل ثم نقلها إلى مسار العمل الجديد؛ **لم يبدأ تنفيذ Orchestration الجديد بعد** | Windows بعد النقل: **393 passed + 1 skipped**؛ Preflight `failures=0, warnings=1, blocked=0` وSHA256 PASS |

**سبب الـSkipped المؤكد بعد فحص `pytest -rs`:** `tests_disease/test_integration_contracts.py:181` — `Ultralytics installed; test the full cucumber model separately`. تم إجراء Smoke فعلي مستقل للخيار. تحذير Starlette/httpx هو Deprecation Warning وليس فشلًا.

---

## 4. خريطة النسخ والمجلدات — لمنع الرجوع للخطأ

### 4.1 النسخة التي تُستخدم لكل تطوير جديد

```text
C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\AgriSense_Unified_Integration_V2
```

- **هذه نسخة العمل الوحيدة** لإضافة ربط Rule-to-Rule ثم تهيئة الـSimulation/Embedded/Flutter.
- توجد داخل **OneDrive**؛ يُراعى اكتمال المزامنة وعدم تشغيل تعديلين متزامنين على ملف واحد.
- بيئة Python تبقى خارج OneDrive:

```text
C:\Users\Abdelrahman Mohamed\AgriSense_Envs\Step06\.venv\Scripts\python.exe
```

### 4.2 المرجع النهائي الثابت

```text
C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\6\FINAL_HANDOFF\AgriSense_Unified_Integration_V2_Step06_Windows_Accepted.zip
```

وبجانبه:

```text
AgriSense_Step06_Windows_Acceptance_Handoff_AR.md
```

المسار الذي ينتهي بـ`.zip\AgriSense_Unified_Integration_V2` هو عرض داخل الأرشيف في Windows Explorer، **وليس مسار مشروع مفكوك**.

### 4.3 الإصدارات السابقة

`ARCHIVE_OLD_VERSIONS` للنسخ Step01–Step05 والمصادر/الـPatches التاريخية. **لا حذف للأرشيف إلى أن توجد نسخة احتياطية مستقلة ومكتملة.** لا نُطبق Patch قديم فوق Step07.

---

## 5. الـArchitecture الحالية — حقيقة التنفيذ في Step06

```mermaid
flowchart TD
  U[Flutter / API Client / Simulation source - external clients] --> API[Unified FastAPI api.app:app]
  API --> WF{Environment + Scenario}
  WF -->|Pre-planting| S1[Rule 1: Soil validation]
  S1 --> S2[Rule 2: Crop suitability]
  WF -->|Existing plant + image| DM[Disease model for crop]
  DM --> R5[Rule 5: guidance and abstention]
  WF -->|Greenhouse existing plant + explicit climate request| BUF[6 timestamped readings]
  BUF --> CM[Crop climate model]
  CM --> R3[Rule 3: greenhouse assessment]
  R3 -->|irrigation context explicitly provided| R4[Rule 4: guarded irrigation recommendation]
  S2 --> OUT[Unified advisory response]
  R5 --> OUT
  R3 --> OUT
  R4 --> OUT
  OUT --> UI[Future dashboard / logging consumer]
  OUT -. No actuation .-> DEV[ESP32 adapter disabled by default]
```

**ملاحظة:** المخطط يوضح الفروع الممكنة، وليس قاعدة أن كل فرع يعمل في كل طلب. قد تُشغّل أجزاء دون غيرها حسب البيئة والسيناريو والمدخلات. الـGraph الحالي يفحص ترتيب العقد المطلوبة ويمنع تسلسلات غير صحيحة؛ تغيير JSON وحده **لا يعني** تركيب محرك تنفيذ ديناميكي جديد.

### أين يعيش المنطق الآن؟

- `api/app.py`: API الفريق للمناخ/القراءات/الدورة/الملفات والإدارة + تجميع الـRouters.
- `api/unified_workflow.py`: توجيه السيناريو، منع الأجزاء غير المناسبة، متابعة الصورة/المناخ، الاستجابة الموحّدة.
- `services/preplanting_service.py`: Rule1 ثم Rule2، مع Observations الصوبة في **تقييم الملاءمة** فقط.
- `config/workflow_graph.json` و`services/workflow_graph.py`: عقود تتابع العقد والتحقق من ترتيبها.
- `rules/rule1_soil_analysis.py` و`rules/rule2_crop_suitability.py` و`rules/rule3_dynamic.py` و`rules/rule4_dynamic.py`: تنفيذ فريق القواعد الأساسية.
- `agrisense/` + `components/rule5_guidance/`: أصول موديلات الأمراض وRule5 والـGuidance وإدارتها.
- `iot/contracts.py` و`iot/adapters.py`: Contract للرسائل، Adapter مغلق افتراضيًا، ومحاكي Telemetry مفصول عن Actuation الحقيقي.
- `services/unified_release.py`: إدارة نسخ عدة مكونات من CLI مع Preflight/Backup/Rollback؛ ليست استبدالًا ذريًا حيًّا لكل منظومات المناخ والقواعد.

---

## 6. كل Rule في أي جزء؟ (قائمة مرجعية قبل التدقيق التفصيلي)

| المكوّن | أين يدخل؟ | أهم المدخلات | أهم المخرجات | الوضع الحالي/الحدود |
|---|---|---|---|---|
| **Rule 1 — Soil Analysis** | أرض جديدة/متابعة نبات في Open Field أو Greenhouse | قراءات 7-in-1 أو Payload محاكاة؛ moisture, soil temp, pH, EC, N, P, K؛ بيانات طريقة القياس حيث يلزم | Validated soil result، أسباب النقص/عدم الصحة، بيانات مهيأة للقواعد التالية | **مدمجة ومختبرة**؛ وجود Payload لا يعني وصول بيانات من حساس فعلي |
| **Rule 2 — Crop Suitability** | New Land: `recommend_crop` أو `plant_selected_crop` في البيئتين | نتيجة Rule1، Crop Profiles، طرق قياس pH/EC، Observations الصوبة للزراعة داخلها؛ الطقس في Open Field سياق واستشارة جزئية | ترتيب محاصيل أو تقييم المحصول المختار، أسباب وشروط معلقة | **مدمجة**؛ ترتيب التربة ليس حكمًا زراعيًا نهائيًا جامعًا للطقس؛ `planting_clearance.authorized=false` |
| **Tomato/Cucumber Climate Models** | `monitor_existing_crop` في **Greenhouse** فقط حين يُطلب المناخ ومعه سجل صالح | 6 قراءات على 5 دقائق في ترتيب 10 Features المحدد | Predicted_Tair, Predicted_Rhair وDiagnostic | **اشتغلت فعليًا على Windows**؛ لا تنفذ أثناء Pre-Planting أو Open Field |
| **Rule 3 — Greenhouse Assessment** | Existing Plant + Greenhouse بعد Climate Model | قيم المناخ/المرحلة وبيانات الصوبة/الضوء حيث تتوافر | عامل حرارة/رطوبة/إضاءة، درجة جاهزية/تحذير، أسباب تقييم | **اشتغلت**؛ `profile_status=unverified` ولذلك القرار استشاري/غير حاسم |
| **Rule 4 — Irrigation Decision** | Existing Plant + Greenhouse **فقط عند إرسال `irrigation` مناسب** بعد Rule3 | بيانات رطوبة الوسط وطريقة قياسها، مستوى الخزان، Irrigation config، حالة الحدود | قرار ري استشاري أو Block، `pump_on=false` عند عدم توثيق الحدود | **اختبار أمان حقيقي ناجح**: `blocked_unverified_threshold`؛ لا مضخة حقيقية |
| **Tomato/Cucumber Disease Model** | Existing Plant + Open Field أو Greenhouse **مع صورة** | صورة ورقة + `crop` + سياق المرحلة/البيئة وإصدار اختياري | Disease class + confidence/version؛ قد يكون inconclusive | **صورة حقيقية لكل محصول اختُبرت على Windows**؛ لا اعتماد دقة خارجي |
| **Rule 5 — Disease Guidance** | بعد Disease Model في مسار الصورة | نتيجة مرض/ثقة وفئة، Guidance Registry ومعطيات السياق | حالة كفاية/امتناع وإرشادات بحثية وملاحظة بيئية اختيارية | **مدمجة**؛ Draft و`automatic_treatment=false`، ولا تأمر Rule3/4 مباشرة |

### حقيقة مهمة بخصوص «Rule 3 وRule 4 أثناء تجهيز الصوبة»

بعض نصوص الـWorkflow تصف استخدام قراءة حساسات الصوبة «من Rule3/4» في مرحلة الأرض الجديدة. **الكود الحالي لا يشغل دوال التحكم Rule3 أو Rule4 أثناء Pre-Planting**؛ بل يمرّر `greenhouse_observations` إلى Rule2 لتقييم الملاءمة، ويُظهر Rule3/4 على أنهما `observation_only` ولم يُقيّما. هذا فصل مقصود لمنع قرارات التحكم أثناء تجهيز الأرض، ويجب توثيق الموافقة عليه ضمن Audit. **الاستفادة من بيانات حساس تعني شيئًا مختلفًا عن استدعاء Rule تحكم**.

### حقيقة مهمة بخصوص Rule 5 والمناخ

الكود يضيف `disease_environment_advisory` عندما تظهر ملاحظة مناسبة، **دون أن يبدأ Rule3/4 من مجرد صورة مرض**. المطلوب في Step07 تحديد هل نحتاج فقط تجميع نتائج مناخ متاحة ومستقلة، أم **إعادة تقييم محكومة بقراءات حديثة**؛ ممنوع أي مسار `مرض → Pump ON`.

---

## 7. السيناريوهات العشرة: الموجود والمطلوب للربط الكامل

| # | البيئة | السيناريو | ما يُنفّذ في النسخة الحالية | المطلوب التحقق منه في Step07 |
|---|---|---|---|---|
| 01 | Open Field | Recommend Crop | Rule1 → سياق طقس/مخاطر نوعيّة → Rule2 | تجميع أسباب ترتيب المحاصيل والتربة والطقس من غير تحويله إلى تصريح زراعة |
| 02 | Open Field | Plant Tomato | Rule1 → Rule2 للطماطم + فحص طقس استشاري | حفظ سياق اختيار المحصول ورسالة readiness/blocked |
| 03 | Open Field | Plant Cucumber | Rule1 → Rule2 للخيار + فحص طقس استشاري | نفس السابق مع Config الخيار |
| 04 | Open Field | Monitor Tomato | Soil اختياري + طقس سياق + صورة → Tomato Disease → Rule5 | Data Fusion/Report آمن؛ لا Rule3/4 صوبة |
| 05 | Open Field | Monitor Cucumber | السابق بموديل الخيار | نفس الضوابط مع مرض الخيار |
| 06 | Greenhouse | Recommend Crop | Rule1 + Greenhouse Observations → Rule2 | تأكيد أن الإضاءة/CO₂/الرطوبة مأخوذة من المصدر الصحيح؛ لا تحكم أجهزة قبل الزراعة |
| 07 | Greenhouse | Plant Tomato | Rule1 + Observations → Rule2 للطماطم | فصل توصيات التجهيز عن التشغيل الفعلي |
| 08 | Greenhouse | Plant Cucumber | Rule1 + Observations → Rule2 للخيار | نفس السابق |
| 09 | Greenhouse | Monitor Tomato | Soil اختياري؛ طلب مناخ اختياري → Tomato Climate → Rule3 → Rule4 بشرطه؛ صورة → Disease → Rule5 | Cross-Rule Fusion، منع التعارض والتحكم غير المعتمد، حالة freshness |
| 10 | Greenhouse | Monitor Cucumber | نفس مسار 09 بموديلات الخيار | اختبار المرض والمناخ والري معًا وحالات النقص |

**اختبارات تمت بالفعل:** `10/10` على Live HTTP باستخدام أمثلة محاكاة؛ اختبار صورة طماطم وخيار منفصل؛ دورتا مناخ منفصلتان؛ Rule4 بالطلب الصريح. **لكن لا نعادل ذلك بمرور كل تركيبة شرطية وتضارب قرارات عبر 10 مسارات**؛ دي من أهداف Step07.

### نقاط الدخول إلى الـAPI المثبتة

| الغرض | واجهة API |
|---|---|
| تقييم/ترشيح/توجيه Workflow | `POST /api/v1/workflow/evaluate` |
| متابعة نبات مع صورة اختيارية | `POST /api/v1/workflow/monitor` عبر Multipart: `request_json` و`file` |
| تحليل مرض منفصل | `POST /api/v1/disease/predict` |
| تقييم Rule5 منفصل | `POST /api/v1/rules/5/evaluate` |
| تجهيز الأرض الأصلي للفريق | `POST /api/v1/pre-planting/evaluate` |
| استقبال سلسلة قياس للمناخ | `POST /api/v1/readings` أو `POST /api/v1/readings/batch` |
| تشغيل دورة مناخ/قواعد صوبة | `POST /api/v1/cycle` |
| عرض خطة وروابط واعتماديات | `GET /api/v1/workflow/plan`، `GET /api/v1/workflow/dependencies` |
| حالات النظام والمكونات | `GET /api/v1/integration/status`، `GET /api/v1/components`، `GET /api/v1/iot/status` |

**التفاصيل الدقيقة لكل JSON/HTTP Error Codes تؤخذ من `openapi.json` والكود الفعلي قبل API Freeze**؛ الجدول ليس بديلًا عن Schema كاملة.

---

## 8. نتائج Windows الفعلية — قاعدة القبول الموثّقة

### 8.1 الاختبارات الشاملة

```text
393 passed, 1 skipped, 1 warning, 0 failed
SKIPPED tests_disease/test_integration_contracts.py:181
Reason: Ultralytics installed; test the full cucumber model separately
Preflight: failures=0, warnings=1, blocked=0
SHA256 release manifest: PASS
```

- Python `3.12.10`، PyTorch CUDA على NVIDIA RTX 5050 Laptop، وTensorFlow 2.20.0 يعمل على CPU في Windows.
- CatBoost/GRU/Ensemble smoke checks نجحت؛ نتائجها إثبات تشغيل وليست قياس دقة زراعية.
- نفس الاختبارات والـPreflight نجحت **بعد النقل إلى STEP07_ACTIVE** في المسار الحالي.

### 8.2 صور أوراق حقيقية

| المحصول | صورة الاختبار المحلية | النتيجة | حالة Rule5 | معنى الاختبار |
|---|---|---|---|---|
| Tomato | `early_blight_leafcux1200.jpg` | `Tomato___Early_blight`, confidence `0.538731` | `insufficient_data` | HTTP 200، ثقة غير كافية لحسم إرشاد مرضي مخصص؛ الموديل `validation_blocked_development_only` |
| Cucumber | `p1.jpg` | `Powdery_Mildew`, confidence `0.9996` | `suitable_per_available` | HTTP 200، Rule5 تعمل، لكن الموديل `development_only_external_validation_pending` |

كلتاهما `safe_non_actuating=true`، Guidance `integrated_v1_6`، ولم يحدث تشغيل أجهزة. **Confidence لا تساوي Accuracy**.

### 8.3 الـLive API

- تشغيل `uvicorn api.app:app` على `127.0.0.1:8000`: نجح.
- `10/10` أمثلة Workflow عبر HTTP: نجحت دون Pump/Actuation.
- دورات المناخ باستخدام 6 قراءات بفاصل 5 دقائق:
  - **Tomato:** حرارة متوقعة `25.000°C`، رطوبة متوقعة `65.540%`.
  - **Cucumber:** حرارة متوقعة `24.798°C`، رطوبة متوقعة `67.621%`.
- **Rule3:** `insufficient_data` بسبب `profile_status=unverified`، مع `readiness=conditional`؛ الحرارة `high` في مثال الخيار، والرطوبة/الإضاءة/CO₂ `ok`، والتربة `not_assessed`.
- **Rule4:** بعد 6 قراءات حديثة وإرسال طلب ري صريح: `status=insufficient_data`, `missing=[verified_moisture_threshold]`, `decision=blocked_unverified_threshold`, `pump_on=false`, `executed=false`, `esp32_connected=false`.
- رُفضت محاولة سابقة لـRule4 لأن أحدث قراءة قديمة (`677.3s` مقابل حد `600s`)؛ هذا فحص Freshness يعمل، **وليس اختبار Rule4 ناجحًا**. النجاح كان بعد إدخال قراءات حديثة وإعادة المحاولة.

---

## 9. نقاط الفرق بين الفلو القديم/الجديد وتنفيذ Step06 — لا تُحسم تلقائيًا

| الفكرة من الرسومات أو النص | هل هي موجودة الآن؟ | موقف Step07 |
|---|---|---|
| اختيار البيئة + 3 سيناريوهات | نعم | الحفاظ على المسارات العشرة ورفض المدخلات غير المناسبة |
| التربة + طقس Open Field + توصيات تسميد/تحضير | موجود تقييم تربة/محصول وسياق طقس جزئي | تقييم مدى كفاية توصيات التسميد والتحضير والطقس الحقيقي؛ لا اختراع جرعات |
| صورة النبات داخل مسار متابعة النباتات | نعم | المحافظة على Disease→Rule5 والامتناع في الشك |
| **Disease Severity Model منفصل** في الرسم الإنجليزي | **لم يثبت وجود موديل Severity مستقل منشور داخل Step06** | تحديد هل مطلوب فعلًا؛ لا نستنتج Severity من Confidence ولا ندّعيه كمكوّن منجز |
| **Plant Species Classification من الصورة** | الـCrop يحدده المستخدم حاليًا؛ موديل مرض مرتبط بالمحصول | لو مطلوب اكتشاف نوع النبات تلقائيًا، فده Scope مستقل ويحتاج Dataset/Model/Validation |
| صورة تُصنّف «المناخ الداخلي» في الرسم العربي | **غير مثبت كموديل رؤية منفصل** | تحديد المقصود وتحقق إمكانية تنفيذه، وعدم الخلط مع قراءة حساسات |
| Rule3/4 «جمع بيانات الصوبة» في Pre-Planting | قراءات الصوبة تدخل Rule2؛ Rule3/4 Decision **غير منفذة** هنا | تثبيت الفصل بين Data Acquisition وRule Decision، والحصول على موافقة الـWorkflow |
| مرض + رطوبة/مناخ + قرار موحّد | إشارة `disease_environment_advisory` استشارية موجودة؛ المناخ فرع مستقل | Orchestrator لتجميع أسباب/أولويات/نواقص وتعارضات النتائج |
| تشغيل Pump/Fan/Window/Light تلقائيًا | **غير منفذ**؛ DisabledESP32Adapter/Recommendation-only | عقود ومخرجات Simulation مفصولة؛ التشغيل الفعلي مشروط بسلامة أجهزة مستقلة واعتماد |
| Closed-loop Measure→Actuate→Measure | موضح في الرسومات، **لم يثبت تشغيل حلقة Actuation حقيقية** | تصميم Simulation loop وآلية قياس feedback دون ادعاء Commissioned Actuators |
| Dashboard + Database + Historical Reporting | توجد APIs وبعض سجلات/Artifacts تشغيل | لا نفترض وجود Flutter/Dashboard وقاعدة بيانات لتاريخ كل السيناريوهات مكتملة؛ تحديد الـPersistence/Events المطلوب مع الفريق |
| الانتقال من New Land إلى Existing Plant بعد الزراعة | موجود تصور مفاهيمي | تحديد Transition event/state والمسؤولية وتاريخه وحفظه؛ لا نتجاوز `planting_clearance.authorized=false` |
| دعم إضافة/تعطيل/حذف Models/Rules | توجد Registries وLifecycle وRelease/Dependency Gates محدودة | اختبار Create/Disable/Delete/Swap/Rollback لكل نوع والتبعيات ومنع كسر العقد؛ لا ندّعي CRUD عام بلا اختبار |
| توجيه 7-in-1/IoT حقيقي | Config وAdapters موجودة | Simulation/ESP32 لا يزال يحتاج Transport/Auth/Calibrations/Hardware Tests |

### ثلاث نقاط تحتاج حسم من صاحب المشروع في بداية Audit، وليس قبل إنشاء هذه الوثيقة

1. هل الـ**Disease Severity** و**Plant Species Recognition** مكوّنان مطلوبان لهذا الإصدار فعلًا أم ضمن تصور قديم؟ لا نضيف نماذج غير موجودة دون تصريح.
2. هل المطلوب من **New Land + Greenhouse** توصيات إعداد الصوبة فقط، أم تشغيل محاكاة افتراضية لاختبار الأوامر قبل الزراعة؟ الوضع الحالي يمنع Actuation في Pre-Planting.
3. هل **Dashboard/DB** ضمن تسليم فريق AI/Backend أم ضمن Flutter/Simulation في الفريق؟ نجهّز العقود المناسبة دون تنفيذ واجهة شخص آخر بلا اتفاق.

---

## 10. خريطة اعتماديات أولية — تنفّذ على أساسها مرحلة Audit ثم تعتمد

```text
Rule1(soil) ──► Rule2(crop suitability) [pre-planting]
Weather(open field) ──► qualitative risk screen / advisory ranking
Greenhouse observations(pre-planting) ──► Rule2(suitability)

6 fresh readings ──► Crop Climate Model ──► Rule3(environment)
Rule3 + explicit irrigation context ──► Rule4(irrigation review)

Crop + leaf image ──► Disease Model ──► Rule5(guidance)
Rule5 note ──► environment_review_advisory ONLY

Orchestrator (planned) ◄── results/statuses of multiple independent branches
Orchestrator ──► unified recommendations / conflicts / missing-data / safety
Simulation/Hardware transport (future) ◄── separate authorized-control boundary
```

**قاعدة الأمان:** `Rule5` لا يولّد `pump_on=true`، ولا تصبح تنبيهات المناخ أو المرض أو بيانات غير معتمدة قرارات تشغيل. أي مستقبل لاستخراج الأوامر يحتاج **authorization + independent interlocks + freshness + calibration + acknowledgments + manual override + commissioning** منفصلة ومختبرة.

### حالات محتملة لإدارة التعارض (تصميم مقترح، لم تنفذ بعد)

- مرض مشتبه به مرتبط بالرطوبة مع Rule3 تشير إلى رطوبة مرتفعة؛ توصية **مراجعة بيئية** مع مصادر وتوقيت، لا فتح مروحة تلقائيًا.
- ملاحظة مرض مع Run Climate غير مطلوب/قراءات ناقصة؛ إظهار `insufficient_evidence` بدل انتحال نتيجة Climate.
- Rule4 يطلب فحص ري مع `threshold_status=unverified`؛ الحظر يعلو على أي توصية تحسين من Rule5.
- قاعدة اعتماد على مكوّن معطل/محذوف؛ رفض طلب خطة مكسورة أو نتيجة غير مكتملة بوصف واضح، لا Silent Fallback.
- قراءات حديثة لكن متعارضة من مصدرين؛ رفض/وسم البيانات حسب عقود الـData Quality الحالية.

---

## 11. القابلية للتعديل والتوسعة — ماذا لدينا وماذا يلزم اختباره؟

### الموجود بنيويًا

- `config/core_component_registry.json`: نسخ Rules1–4 المعتمدة حاليًا `team_v1_2_4`؛ وبوابات توافق.
- Registries للأمراض وRule5 Guidance، مع Version Selection ضمن Workflow للأمراض.
- `services/unified_release.py`: CLI لـStatus/Preflight/Activate/Rollback/Recover، وتغيير النسخ المسجلة عند توقف السيرفر.
- Crop Profiles/Sensor Registry/Feature Mapping وواجهات تعديل/Reload محددة.
- `iot/contracts.py`: تعريف Telemetry مع Timestamp/Quality/Sequence؛ `iot/adapters.py`: Hardware disabled ومحاكاة محلية منفصلة.

### المطلوب في Step07–Step08 قبل إعلان «جاهز للتيم»

- اختبار **Add / Disable / Delete / Replace / Rollback** للمكونات المسموح بها؛ منع حذف مكوّن له Dependent نشط، وعدم التضليل بشأن حذف Model Weight دائمًا.
- إعداد Plugin/Adapter Contract واضح لإضافة Crop/Model/Rule، مع اختبار فشل safe when plugin missing.
- توثيق **توافق نسخ** نتائج Rule/Model عبر API، وفصل Config الإنتاج عن Simulation.
- توثيق مخطط **IoT Telemetry & Simulator Input** المستهلك في الـBackend، بلا تفعيل أجهزة أو ادعاء اتصال.
- فحص Stateful workflow (planting transition, measurement histories, follow-up events)، ومَن سيملك قاعدة البيانات وتخزين الصور.
- لا نشر شبكي أو Admin UI بلا **Authentication/Authorization**؛ CORS ليس بديلًا عنه.

---

## 12. ما الذي ما زال غير معتمد/غير مكتمل؟

1. **Crop Profiles** وThresholds الزراعية ما زالت Draft/Unverified؛ Rule3 Advisory وRule4 يمنع ري غير موثق.
2. **Open Field Weather** فحص جزئي/تحذيري، وليس محرك ملاءمة طقس موسمية مدرّبًا أو معتمدًا.
3. **Disease Accuracy** يحتاج Independent Dataset/Field Validation؛ طماطم `validation_blocked_development_only` وخيار external validation pending.
4. **Rule5** تغطية Guidance **16/16** بنيويًا فقط؛ النسخة `integrated_v1_6` Draft، لا وصفة مبيدات أو جرعات تلقائية.
5. **Hardware** غير موصل/غير معتمد؛ أي actuation يحتاج اختبارات حماية منفصلة. محاكاة Telemetry الحالية لا تمثل تنفيذ Closed-Loop فعلي.
6. **Model/Rule Releases** تغيير متعدد السجلات ليس Atomic أثناء تشغيل API؛ يتطلب Stop/Backup/Preflight وعمليات استعادة.
7. **Security** Endpoints إدارة التكوين بحاجة Auth/RBAC قبل مشاركة الشبكة؛ شغّل التطبيق محليًا فقط أثناء التطوير.
8. **Dashboard/History/Flutter** لم تثبت جاهزيتها End-to-End، حتى لو API تُرجع النتائج.
9. **Image severity/species** مذكورة في بعض المراجع التاريخية لكن ليست مثبتة كModels مستقلة في النسخة الحالية.

---

## 13. خطة العمل الجديدة: 7 مراحل متتابعة (لم تبدأ بعد)

| البوابة | العمل | المخرج | شرط إغلاق البوابة |
|---|---|---|---|
| **1 — Full Workflow Audit** | مراجعة السيناريوهات والكود ومتطلبات الصور والنصوص؛ تحديد Implemented/Partial/Missing | `CURRENT_SYSTEM_AUDIT.md` + Evidence Map | لا مكوّن «مكتمل» من غير دليل؛ حسم اختلافات الفلو |
| **2 — Rule Dependency Mapping** | Rule1→2، Climate→3→4، Disease→5، Rule5→advisory، حالات التعطيل والغياب | `RULE_DEPENDENCY_MATRIX.md` + Workflow Diagram Versioned | مراجعة العقد، المشغلات/الشروط، النطاق والأمان والموافقات |
| **3 — Orchestration Design** | تصميم Data Fusion وDecision Precedence وProvenance/Reason Codes وNo Actuation | `ORCHESTRATION_DESIGN.md` + Schemas/ADR | تصميم قابل للاختبار، Backward Compatibility واضحة |
| **4 — Implementation** | التنفيذ في STEP07_ACTIVE فقط، مع Tests موضعية وتحديث Config عند الحاجة | Code + Tests + Change Log | لا تغيير غير مبرر لأوزان Models/Rule Core Logic؛ الاختبارات المحلية PASS |
| **5 — Cross-Rule & E2E Tests** | 10 Scenarios + مرض/مناخ/ري + Missing/Stale/Conflict + CRUD/Disable/Rollback | `INTEGRATION_TEST_REPORT.md` + نتائج تنفيذ | 0 failed، لا تشغيل أجهزة، وسلوك آمن موثق لكل فرع |
| **6 — API Contract Freeze** | OpenAPI/Examples/Error Codes، Data Quality، Contracts للـSimulation/Flutter/ESP32 | `API_INTEGRATION_CONTRACTS.md` + Samples/Versioning | يستطيع كل عضو تنفيذ Mock Integration بالوثائق من غير تعديل جوهري للـCore |
| **7 — Final Handoff / Step08** | ZIP نظيف، Release Manifest، Hashes، Diff، Test Evidence، README، Known Gaps | Step08 ZIP + Final Handoff Report | إعادة فحص من ZIP مفكوك/Windows، نسخة Step06 مرجعية بلا تعديل |

**نظام البوابات:** لا نقفز إلى Stage 4 قبل تثبيت Stage 1–3، ولا نطبع `PASS` يدويًا إذا فشل أمر سابق؛ الاختبار يُعتبر Passed فقط بنتيجته وExit Code الفعليين. أي ملف Config مؤثر يدخل Release Manifest وفحص الاعتماديات.

### Definition of Done — «ممكن أسلّمه للتيم»

- [ ] Matrix صريحة لكل Rule وModel: Trigger/Input/Output/Dependencies/Failure/Skip.
- [ ] كل علاقة مطلوبة من الـWorkflow الحالي منفذة أو وُثّق أنها مؤجلة بمالك ومسار تكامل واضح.
- [ ] 10/10 Workflow acceptance + Cross-Rule combination tests ناجحة.
- [ ] حالات Missing/Stale/Conflict تؤدي إلى Abstention/Block مناسبة، ولا تولّد Hardware Command.
- [ ] اختبارات Add/Disable/Remove/Swap/Rollback المصرح بها تثبت حماية الاعتماديات.
- [ ] API Schemas/Versioning/Samples للـFlutter والـSimulation والـEmbedded واضحة.
- [ ] Simulation يستطيع إرسال القراءات والتقاط مخرجات موحّدة دون إعادة كتابة الـRules.
- [ ] ESP32 Adapter Contract وقواعد الأمان موثقة؛ Hardware Commands تبقى Disabled حتى Commissioning مستقل.
- [ ] تقرير الاختبارات + Preflight + SHA256 + Handoff Package موثّق في مكان واحد.
- [ ] قائمة Outstanding Agronomic/Security/Hardware/Validation Gates ظاهرة ولا تُوصف خطأ بأنها منتهية.

---

## 14. خارطة تسليم مختصرة لكل فريق

| الفريق | يستلم ماذا؟ | ما الذي **لا** يُعطى له كضمان؟ |
|---|---|---|
| **Flutter** | API Endpoints، OpenAPI، أمثلة Requests/Responses، Status/Reason Codes، سياسة الصور والنسخ | لا يُعرض `planting_clearance.authorized=false` كموافقة زراعة؛ لا `suitable_per_available` كتشخيص معتمد |
| **Simulation** | Schema قراءات، إيقاع 6 قراءات/5 دقائق، Crop/Stage/Environment، Output decisions/advisories، محاكاة Feedback | لا يُسمى Simulated ACK تشغيل Pump حقيقي |
| **Embedded/ESP32** | `iot/contracts.py` وData Mapping وTimestamp/Sequence/Quality وError Contract؛ تصميم Commands المستقبلي | لا تفعيل Actuators الآن؛ يلزم Safe Interlocks/Auth/Ack/Watchdog/Manual Override |
| **AI/Rules** | Registries، Profiles، Model Contracts، Dependency Graph، Test Matrix، أدوات Release | تغيير Model Feature أو Threshold غير موثق أو حذف Dependent ليس تحديثًا بسيطًا آمنًا |
| **Project Lead / Report** | Workflow الحالي، دليل الاختبارات، Known Limitations، جدول المكونات الفعلية مقابل المطلوبة | لا يصف هذا التسليم بأنه Crop Recommendation معتمد أو E2E Field Deployment مكتمل |

---

## 15. أوامر مراجعة مستقلة على Windows (قراءة/اختبار فقط)

> تُنفذ داخل نسخة Step07 الجديدة، لا داخل ZIP، مع Python خارج OneDrive؛ لا تشغّل أوامر إلغاء/تنظيف القراءات على خادم غير مخصص للاختبار.

```powershell
$ErrorActionPreference = 'Stop'
$Project = 'C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\AgriSense_Unified_Integration_V2'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$env:KERAS_BACKEND = 'tensorflow'
$env:PYTHONDONTWRITEBYTECODE = '1'
Push-Location -LiteralPath $Project
try {
    & $Python -m pytest -q -rs -p no:cacheprovider tests tests_disease
    if ($LASTEXITCODE -ne 0) { throw 'Regression failed' }
    & $Python tools\preflight.py
    if ($LASTEXITCODE -ne 0) { throw 'Preflight failed' }
    Write-Host 'STEP07 BASELINE CHECK: PASS' -ForegroundColor Green
} finally { Pop-Location }
```

للتشغيل المحلي فقط، في نافذة مستقلة من داخل Step07:

```powershell
& $Python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

يُوقَف أي Uvicorn سابق يعمل من Step05 قبل اختبار تغييرات Step07، حتى لا نُجري اختبارات بالخطأ على سيرفر نسخة مختلفة.

---

## 16. قواعد حاكمة للعمل القادم

1. لا تعديل على ZIP Step06 المعتمد، ولا حذف للنسخ المؤرشفة دون Backup مؤكد.
2. لا نُغيّر أوزان الموديلات أو قواعد الفريق الأصلية دون حاجة مثبتة، مراجعة، واختبارات منفصلة.
3. لا ندعي أن مجرد وصول البيانات إلى API يثبت أنها من ESP32 حقيقي؛ يُحتفظ بمصدر البيانات وتوقيتها وجودتها.
4. No Silent Fallback: صورة مفقودة ≠ Healthy؛ موديل معطل ≠ Model آخر؛ 6 قراءات مفقودة ≠ Forecast صالح.
5. الإرشاد البيئي من Rule5 لا يتحول وحده لقرار ري أو تهوية أو إضاءة.
6. أي Actuator فعلي يحتاج مسار موافقات وسلامة Hardware مستقل **خارج** هذا التسليم.
7. Safe Deletion/Swap واجب: افحص Dependents ثم Backups ثم Preflight ثم Activate مع توقف السيرفر ثم Re-test.
8. كل تعديل يحتفظ بتاريخ Change Log، وTest Evidence، وRelease Manifest.
9. لا نعتمد أي مواصفات Dataset أو وحدات حساسات أو قيم Threshold لم يثبتها مصدرها أو مالكها المختص.
10. الجاهزية المستهدفة بعد السبع مراحل هي **Software Integration Ready**، لا **Field Production Ready**.

---

## 17. أين نحن لحظة كتابة الوثيقة؟

**المُنجز:** تثبيت ووحدات Model/Rules/API الأساسية، نجاح السيناريوهات العشرة وWindows Smoke للأمراض والمناخ، قبول أمان Rule3/Rule4، نقل نسخة Step07 واجتياز Regression وPreflight من المسار الجديد.

**الخطوة التالية حصريًا:** **Stage 1 — Full Workflow Audit**: استخراج Map تفصيلي من الكود مقابل صور الـWorkflow والنصوص، ثم اعتماد Scope الاختلافات قبل أي Implementation جديد.

**حالة الوثيقة:** `PRE-STEP07 IMPLEMENTATION / BASELINE FROZEN FOR REVIEW`.
