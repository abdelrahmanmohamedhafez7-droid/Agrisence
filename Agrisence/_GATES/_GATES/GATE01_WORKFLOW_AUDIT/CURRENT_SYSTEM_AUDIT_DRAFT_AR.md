# AgriSense Step07 — Gate 1 / Current System Audit (Initial, Read-Only)

**الحالة:** `IN_PROGRESS — baseline source reviewed; Step07 on-device inventory pending`  
**المرجع البرمجي:** `AgriSense_Unified_Integration_V2_Step06_Windows_Accepted.zip`  
**نطاق المشروع:** Tomato + Cucumber؛ Open Field + Greenhouse؛ 3 عمليات (10 حالات)؛ Rules 1–5.  
**مستبعد صراحة:** Disease Severity؛ لا يتم تنفيذه أو اعتباره فجوة.  
**قاعدة أمان:** لا تشغيل مضخات/مراوح/شبابيك/إضاءة حقيقية؛ لا اعتماد زراعي لمجرد نجاح الاختبارات.

## 1) ما تم التحقق منه من الملفات الفعلية

| القسم | مكانه في الـBaseline | نتيجة القراءة |
|---|---|---|
| Unified FastAPI | `api/app.py` | سيرفر واحد يضم Core ومنافذ الأمراض؛ `buffer = DataBuffer()` مشترك في هذه النسخة |
| Workflow selection | `api/unified_workflow.py` | `evaluate` للسيناريوهات، `monitor` للصورة + اختيار المناخ المشروط؛ `WorkflowRequest` يتحقق من المدخلات |
| Graph / ordering | `config/workflow_graph.json`, `services/workflow_graph.py` | 6 مجموعات (بيئتان × 3 عمليات)، تنشئ 10 حالات بعد التفصيل حسب المحصول؛ تثبت ترتيب الاعتماديات **ولا تنفذ Graph عام ديناميكي بنفسها** |
| Preplanting | `services/preplanting_service.py` | Rule1 ثم Rule2؛ بيانات الصوبة تدخل Rule2؛ Rule3/4 غير منفذتين هنا عمدًا |
| Core rules | `rules/rule1_soil_analysis.py`, `rule2_crop_suitability.py`, `rule3_dynamic.py`, `rule4_dynamic.py` | قواعد الفريق الأصلية مستدعاة عبر `services/core_component_registry.py` |
| Climate | `api/app.py`, `models/prediction_pipeline.py`, `models/crop_model_router.py` | دورة Greenhouse بست قراءات؛ Model→Rule3→Rule4 مع `irrigation` الاختياري |
| Disease | `agrisense/api.py`, `agrisense/rules_bridge.py` | صورة حقيقية→تصنيف→Rule5؛ في `api/unified_workflow.py` تمرير Advisory محدود من Rule5 للمراجعة البيئية |
| IoT | `iot/contracts.py`, `iot/adapters.py` | Contract + DisabledESP32Adapter + SimulatedESP32Adapter؛ المحاكي غير موصل بدورة `/cycle` |
| Dependency change guard | `services/integration_dependency_gate.py` | يحمي حالات حذف/تبديل Crop Model/Profile النشطة؛ ليس دليلًا على اعتماديات عامة لكل المكوّنات |
| Persistence | `services/persistence.py` + `api/app.py` | حالة/أحداث الري وبيانات الضوء؛ غير مثبت سجل قرار موحد لكل سيناريو |

## 2) روابط القواعد الموجودة بالفعل

- `Rule1 → Rule2`: قبل الزراعة في البيئتين، مع استخدام Weather Advisory للأرض المفتوحة، وGreenhouse Observations داخل Rule2 للصوبة.
- `Greenhouse Climate Model → Rule3`: عند طلب دورة مراقبة ووجود 6 قراءات حديثة، وملف المحصول مدعوم.
- `Rule3 → Rule4`: مشروط بإرسال إعداد `irrigation`؛ عدم إرساله يجعل Rule4 متخطاة.
- `Disease Model → Rule5`: في متابعة نبات قائم مع رفع صورة حقيقية، لا يتم استدعاء نموذج الأمراض في تحضير الأرض.
- `Rule5 → environmental review`: إشارة استشارية فقط؛ لا تتحول إلى قرار تشغيل Device، ولا يستدعي الصورة وحدها Rule4.

## 3) فجوات مهمة لم تُعتبر مغلقة بعد

| ID | فجوة فنية | دليل من الكود | المطلوب حسمه في المراحل التالية |
|---|---|---|---|
| G01 | Decision Fusion and conflict policy | `api/unified_workflow.py` يجمع فرعين، ومعه Advisory محدود؛ لا Policy عامة لحسم التعارض | Policy بـ provenance + statuses + priority + human review |
| G02 | Conditional orchestrator runtime | `workflow_graph.py` validator لـ JSON، وليس محرك تنفيذ لكل Graph | Trigger/Skip/Block resolver مبني على الاستدعاءات الحالية |
| G03 | Context isolation for buffered readings | `api/app.py`: متغير عام `buffer = DataBuffer()`؛ `/cycle` يستخدمه حسب Crop في الطلب | عزل project/site/greenhouse/device/crop/session قبل تعدد العملاء |
| G04 | Unified data envelopes | Source/freshness في بعض الأجزاء وليس في جميع المسارات بنفس الصيغة | Timestamp, source, quality, units, versions مع reject stale/mismatch |
| G05 | Simulation feedback loop | `SimulatedESP32Adapter` موثق بأنه منفصل عن `/cycle` | تصميم Mock feedback / bounded re-evaluation بلا أجهزة حقيقية |
| G06 | Decision history/report | الموجود SQLite للضوء والري؛ سجل لكل Workflow غير مثبت | event/audit/report contract مع طلب IDs معتمدة |
| G07 | Safe component lifecycle coverage | Core registry وDisease lifecycle وModel/Profile guards منفصلون | Dependency-aware staging/disable/remove/rollback داخل النطاق المسموح |
| G08 | Integration handoff | endpoints موجودة لكن لا تكفي كـFlutter/Simulator/ESP32 contracts frozen | OpenAPI/versioned examples/failures/mocks |
| G09 | Weather scoring and agronomic approval | Open Field weather `provided_unscored`; Crop thresholds provisional | توثيق العجز ووصلات config لاعتماد لاحق دون اختراع قيم |
| G10 | Real hardware/security/field trials | ESP32 disabled؛ الحدود الزراعية غير معتمدة | تبقى خارج قبول Software Integration؛ نعطي عقود وحواجز أمان فقط |

## 4) نتائج Windows الواردة من المستخدم قبل هذه المراجعة

- `393 passed, 1 skipped`, `1 warning`؛ Skip متوقع عند وجود Ultralytics، وتم اختبار الخيار منفصلًا بصورة حقيقية.
- Preflight `failures=0, warnings=1, blocked=0`, SHA256 pass.
- 10/10 HTTP workflows؛ 2/2 climate cycles؛ Tomato/Cucumber image-based disease smoke؛ Rule4 unverified moisture threshold blocks pump.
- **هذه نتائج Step06/Step07 كما قدمها المستخدم، وليست اختبارات جديدة أعيد تشغيلها هنا.**

## 5) مطلوب من Windows لإغلاق Gate 1

1. شغّل `GATE01_COLLECT_EVIDENCE.py` على **المسار الحالي Step07** باستخدام Python البيئة المثبتة.
2. راجع أن الفحص `PASS` والمقارنة مع Baseline تطابق الملفات الأساسية؛ ظهور اختلاف ينتج `REVIEW_REQUIRED` ويُراجع قبل أي تعديل.
3. شارك **`GATE01_WINDOWS_EVIDENCE.json` فقط**؛ لن تحتاج رفع المشروع الكبير إلا إذا ثبت اختلاف مهم.
4. بعدها نكمل `CURRENT_SYSTEM_AUDIT` مع ربط الأدلة واختبارات صغيرة لـIsolation/Dependency قبل الموافقة على تصميم Gate 2.

## 6) قرار Gate 1 الآن

**NOT CLOSED**. هذه نسخة Audit مبدئية مبنية على الحزمة المعتمدة؛ لا تعديل على كود Step07، ولا تصريح بإعادة ترتيب Rule/تغيير Model. سيغلق Gate 1 بعد التحقق من النسخة الموجودة على جهازك ومصفوفة الاعتماديات النهائية.
