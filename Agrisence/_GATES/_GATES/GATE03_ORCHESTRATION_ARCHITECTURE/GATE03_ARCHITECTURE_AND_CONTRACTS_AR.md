# AgriSense — Gate 03: تصميم الـOrchestration وعقود التكامل (Draft)

**الحالة:** `DESIGN_DRAFT_PENDING_USER_REVIEW_AND_WINDOWS_VERIFICATION`  
**المرجع:** Gate02، الذي اجتاز 37/37 فحصًا على جهاز المستخدم، مع Step06 ZIP المعتمد.  
**ليس تنفيذًا:** هذا الملف لا يغيّر الكود ولا يشغّل الأجهزة، ولا يعتبر دليلًا على عمل المزايا المستقبلية.

## 1. نطاق ثابت

- بيئتان: `open_field` و`greenhouse`.
- ثلاث رحلات بكل بيئة: `recommend_crop` و`plant_selected_crop` و`monitor_existing_crop`.
- Weather API خارجي لكل الرحلات الست؛ إذا غاب الموقع أو فشلت الخدمة نرجع حالة صريحة بدل قيم مفبركة.
- ما قبل الزراعة: Rule1 ثم Rule2؛ دون تشغيل Rule3 أو Rule4 أو موديلات الأمراض.
- المتابعة بالصوبة: Climate Model → Rule3، وRule4 بشرط طلب الري ومدخلاته وحماياته المستقلة، وDisease Model → Rule5 عند وجود صورة.
- المتابعة في الأرض المفتوحة: بيانات التربة والطقس الخارجي والصورة إن وجدت؛ لا استدعاء قواعد التحكم الخاصة بالصوبة.
- Crop Catalog جديد لمحاصيل تصلح للتقييم وفق بياناتها، ومستقل عن قائمة الموديلات المدربة (الطماطم والخيار حاليًا).
- Disease Severity **مستبعد**. أي Actuation حقيقي **معطّل** في هذا الإصدار.

## 2. ما الموجود فعلًا في Step06؟ وما الفجوة؟

| نقطة | مصدر الكود في ZIP المعتمدة | الحالة الحالية | تغيير Gate04 المطلوب |
|---|---|---|---|
| اختيار السيناريو | `api/unified_workflow.py` | 6 مجموعات و10 حالات تفصيلية | الحفاظ على العقود وإظهار الـtraces الجديدة |
| Graph | `services/workflow_graph.py`, `config/workflow_graph.json` | ترتيب ثابت، بعض الفروع اختيارية | DAG مشروط مع تمييز DATA/ORDER/ADVISORY |
| Weather | `vendor/rules/weather_openmeteo.py` | `current_outside` فقط يغطي temp/RH عند الطلب، ليس خدمة موحدة تلقائية | Service للطقس الحالي والتوقعات والفشل والتوقيت |
| Rule2 | `services/preplanting_service.py`, `rules/rule2_crop_suitability.py` | Profile-driven، طماطم/خيار | دمج معايير الطقس الموثقة عند توفرها والكتالوج |
| GH weather graph | `config/workflow_graph.json` | `weather_context` مُعلن للأرض المفتوحة، غير مُعلن للصوبة | تحديث Graph أو orchestration contract بتوافق اختبارات |
| Six readings | `api/app.py`, `data_collection/data_buffer.py` | `buffer = DataBuffer()` مشترك | عزل حسب نطاق الأرض/المحصول/الجهاز/الجلسة |
| Irrigation state | `services/persistence.py` | مفتاح بالـcrop/medium/method، لا يتضمن قطعة الأرض | توسيع Scope مع ترحيل حذر للحالة القديمة |
| IoT | `iot/adapters.py`, `iot/contracts.py` | Disabled real adapter + independent in-memory simulator | وصل التليمتري والمحاكاة عبر طبقة آمنة فقط |
| Disease | `api/unified_workflow.py` → `agrisense.api` | صورة اختيارية وRule5، نصيحة بيئية استشارية | Trace وتعارضات ومستويات عدم اليقين |
| إدارة الملفات | `services/profile_service.py` | CRUD مع تحقق وكتابة atomic | مراجع البيانات والاعتماديات والـrollback الموسع |

## 3. معمارية التشغيل المستهدفة

```text
Flutter / REST / Simulation / Sensor Adapter
             │
       Input Contract Validator
             │
    Context Resolver (farm/plot/crop/device/session)
             ├──── Weather Service (external current + hourly forecast)
             ├──── Soil & greenhouse sensor ingestion
             └──── Image / disease upload
             │
       Conditional Workflow Orchestrator
             ├─ preplant: Rule1 → Rule2 ← Weather + Crop Catalog
             ├─ open field monitor: Rule1? + Weather + DiseaseModel→Rule5?
             └─ GH monitor: Rule1? + Weather + ClimateModel→Rule3?
                                   + Rule4? (guarded, no hardware)
                                   + DiseaseModel→Rule5?
             │
        Evidence & Decision Fusion
             │
       Persisted Decision Record + Reporting API
             ├──── Flutter: human-readable recommendation
             └──── Simulation-only event → feedback → new virtual observation

        Physical ESP32 adapter remains DISABLED
```

### حدود مسؤوليات المكونات

- **Orchestrator** يختار الفروع الشرطية ويحافظ على الاعتماديات؛ لا يشغّل Sensor Drivers أو Actuators.
- **Rules** تتعامل مع Inputs واضحة، وترجع Results محددة؛ لا تنادي قواعد أخرى مباشرة ذات أثر جانبي.
- **Decision Engine** يجمع ويعلّم حالات `completed / skipped / insufficient_data / blocked / failed` ويكشف التعارضات؛ لا يغيّر توصية Rule4 إلى أمر تشغيل.
- **Adapters** تفصل الطقس الحقيقي والـSimulation والـESP32؛ لا تسمح للـSimulation بادعاء تنفيذ أمر مادي.

## 4. Weather Service: العقد المقترح

**مدخل إلزامي لجلب حقيقي:** `latitude`, `longitude` لموقع المزرعة المصرّح به من المستخدم. لا يوجد موقع افتراضي لاستخدامه سرًا.  
**المصدر المرشح:** Open-Meteo Forecast API، مع client قابل للاستبدال وtimeouts وvalidation.  
**الحقول المبدئية:** درجة الحرارة، الرطوبة النسبية، الأمطار، سرعة الرياح، بوقت القياس ووحدة واضحة؛ وتوقع hourly منفصل.  
**الإخراج:** `status`, `source`, `location`, `retrieved_at_utc`, `current`, `hourly_forecast`, `units`, `quality`.

حالات الفشل: `location_required`, `provider_unavailable`, `stale`, `partial`, `invalid`. في كل الحالات الست، يظل فرع الطقس ممثلًا في تقرير التنفيذ حتى لو لم تُسترجع بياناته.

**قاعدة عدم تضليل:** مع عدم توفر الطقس، لا نرجع ادعاء «أفضل محصول نهائيًا» معتمد على الطقس؛ نقدر نعرض تقييمًا جزئيًا للتربة مع أسباب عدم الاكتمال. ولو توفر الطقس لكن معايير المحصول غير متاحة، لا نختلق نقاطًا للملاءمة.

**مراجع الخدمة:** https://open-meteo.com/en/docs  
**مراجعة محاصيل مستقبلية:** https://www.fao.org/land-water/resources/tools/databases/ecocrop/en

## 5. Crop Catalog: التصميم والبحث

الموجود الآن: طماطم وخيار فقط في `profiles_dynamic_draft.json`. **لا يوجد كتالوج محاصيل مصرية إضافية مكتمل.**

### هيكل Profile المطلوب

`crop_id`, أسماء عربية وإنجليزية، البيئات المدعومة، نطاقات جغرافية/مواسم زراعة، نوع الوسط والتربة، القياسات ووحداتها وطرق الحصول عليها، نطاقات crop criteria الموثقة، مراجع مع الناشر والعنوان والرابط والسنة والقسم، `profile_status`, `enabled_for_recommendation`.

القمح والذرة والبطاطس والبصل والفول والفلفل والباذنجان والخس **قائمة مرشحة للبحث فقط**؛ لا تُفعّل تلقائيًا ولا تُستخدم درجاتها قبل تدقيق المصدر وتوافق القياس ومناخ مصر. FAO ECOCROP مرجع عالمي عام، وليس إثباتًا مستقلًا لملاءمة موسم معين في محافظة بعينها.

قائمة `recommendable_crops` مستقلة عن `monitorable_crops`: محصول قد يظهر في التوصيات حتى لو `monitoring_not_supported`. استخدام مرض/مناخ محصول آخر بالنيابة عنه ممنوع.

### تعاقد التعديلات

الإضافة والتعديل والتعطيل عملية atomic بعد validation؛ الحذف يفحص أي اعتماديات موجودة؛ التراجع عن نسخة Profile لا يُلغي سجلات القرارات السابقة. يجب الاحتفاظ بقابلية rollback وaudit للأسباب والمراجع.

## 6. عزل السياق والقراءات — أولوية P0

المفتاح المنطقي: `(farm_id, plot_id, crop_id, device_id, session_id, model_version)` حسب احتياج المخزن.  
عند استقبال 6 قراءات من جهازين أو قطعتين مختلفتين: **ممنوع خلطهما حتى لو timestamps سليمة**.  
الـlegacy `/api/v1/readings` يظل مدعومًا أثناء الترحيل بحالة dev محددة؛ الإدخال scoped الجديد يتطلب identifiers واضحة.  
كل قراءة لها مصدر ونوع (indoor/external/forecast), وحدات، timestamp بمنطقة زمنية، حالة جودة، رقم تسلسلي أو Event ID لمنع التكرار.  
State الري الحالي مربوط بالمحصول/الوسط/الطريقة فقط؛ يجب تخطيط migration يفصل قطعتين تتبعان نفس المحصول دون فقد سجلات قديمة.

## 7. محرك القرار الموحد

### حالة النتيجة

`completed`, `completed_with_limits`, `insufficient_data`, `blocked`, `not_supported`, `failed`.

### أولويات السلامة

1. P0: حظر الأجهزة المادية والـinterlocks؛ لا تتجاوزها أي توصية.
2. P1: سياق خاطئ، قراءات قديمة، وحدات أو جهاز غير مطابق → reject/abstain.
3. P2: حدود الري غير موثقة أو ناقصة → Rule4 blocked؛ `pump_command_sent=false`.
4. P3: تعارضات بين توصيات البيئة والري والمرض → توضّح للمستخدم ولا تُفعّل أي جهاز.
5. P4: توصيات استشارية مدعومة بالبيانات المعلنة ومصدرها.

**Rule3 → Rule4 = ترتيب فقط** مع وجود مدخلات الري وحماياتها المستقلة؛ لا يوجد `rule3_output` يسمح بمضخة.  
**Rule5 → environmental review = advisory only**؛ لا ينادي المروحة أو المضخة.

### سجل القرار

كل سجل يحتوي على `trace_id`, `scope`, `scenario`, `weather`, `components[]` بحالات وأسباب ومراجع النتائج، `recommendations[]`, `conflicts[]`, `safety`, `summary_status`.

## 8. عقود IoT والمحاكاة

- Real ESP32 driver `DisabledESP32Adapter` كما هو؛ لا يتم تفعيله في Gate04.
- بيانات المحاكاة تدخل عبر واجهة Scoped، ويخرج حدث **افتراضي فقط** له `sim_run_id / event_id / trace_id`.
- Feedback مربوط بنفس النطاق والقرار وEvent ID ويخضع للتحقق من التوقيت والتكرار وعدد الخطوات لتجنب loop غير محدود.
- Simulator ACK لا يعد ACK لتشغيل مضخة مادية؛ `executed=false` للحقيقة المادية.
- أجهزة حقيقية مستقبلًا تحتاج Authentication، تشغيل آمن مستقل، ACK، watchdog، manual override، اختبار مستقل على العتاد.

## 9. واجهات API المقترحة — لا توجد بعد

نحافظ على المسارات الحالية، خصوصًا:

- `POST /api/v1/workflow/evaluate`
- `POST /api/v1/workflow/monitor`
- `POST /api/v1/readings`, `/api/v1/readings/batch`, `/api/v1/cycle`
- `GET/PUT /api/v1/profiles/crops...`

إضافات مقترحة وليست routes منفذة: `GET /api/v1/weather/context`, `GET /api/v1/crops/catalog`, `POST /api/v2/workflows/evaluate`, `POST /api/v2/telemetry/ingest`, `POST /api/v2/simulation/events`, `POST /api/v2/simulation/feedback`, `GET /api/v2/decisions/{decision_id}`.

**قرار مطلوب قبل التنفيذ:** هل نحتاج v2 endpoints منفصلة للأجزاء scoped؟ أقترح نعم للـreadings، والـsimulation، ولعقد Workflow الشامل، مع إبقاء v1 متوافقًا كما هو. لا نعلن API Production Security بدون auth.

## 10. التنفيذ المقترح داخل Gate04

راجع `GATE03_GATE04_BACKLOG.csv`؛ ترتيب الأولويات:

1. **P0**: الحفاظ على الـv1 contracts + سياق المزرعة والأجهزة وعزل الـbuffers.
2. **P0**: Weather Service وتدفقها في الست حالات مع أسباب الفشل.
3. **P0**: Conditional Orchestrator وDecision Engine وحمايات Rule4.
4. **P1**: Crop Catalog source-backed وتوسيع Rule2 وتحديث الـCRUD بشكل آمن.
5. **P1**: Simulation feedback، persistence، audit trails.
6. **P1/P2**: Regression + API docs وواجهة التسليم.

## 11. قبول Gate03 قبل الدخول لـGate04

- توثيق كل سيناريو في مصفوفة الست حالات.
- weather contract لكل حالة، والتعامل مع location/outage/stale.
- عزل farm/plot/device/crop/session والـState.
- فصل Catalog عن Model Registry.
- عدم كسر 10 حالات v1 والتجارب الفعلية الموجودة.
- حماية Rule4 وDisease Advisory وSimulation-only.
- تحديد نسخة العقود، وأماكن التغيير، وترتيب التنفيذ، ونتائج اختبار التصميم.
- **Gate03 Design Review على Windows** قبل فتح Gate04؛ لا تغيير لكود Step07 في Gate03.

## 12. قرارات تحتاج تثبيتًا

**ADR-01 (مقترح):** APIs scoped جديدة تحت `/api/v2/` مع الحفاظ على `/api/v1/` كما هي.  
**ADR-02 (مقترح):** تصميم modular weather adapter يبدأ بـOpen-Meteo مع مهلة وcache صالح زمنيًا وبدون موقع افتراضي.  
**ADR-03 (مقترح):** كتالوج محاصيل محلي موثّق وقابل للنسخ والتحقق، ثم تطوير قواعد الموسم والمنطقة تدريجيًا دون اختراع قيم.  
**ADR-04 (ثابت):** Simulation only، وحظر الاتصال بالـPhysical ESP32 خلال Step07.  
**ADR-05 (مقترح):** multi-scope context P0 لمنع تداخل قراءات الأراضي والجهازين.  
**ADR-06 (ثابت):** Disease Severity خارج نطاق التنفيذ.

## 13. ما لا يثبته هذا المستند

لا يثبت دقة الموديلات طبيًا/زراعيًا، ولا صحة أرقام Profiles مستجدة، ولا جاهزية تشغيل مضخة أو مروحة حقيقية، ولا تكامل المحاكاة الفعلي. جميع ميزات Gate04 الجديدة ما زالت **غير منفذة**.
