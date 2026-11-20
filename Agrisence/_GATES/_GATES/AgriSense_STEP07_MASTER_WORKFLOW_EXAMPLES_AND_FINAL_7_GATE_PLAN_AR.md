# AgriSense AI — Master Workflow & Final Seven-Gate Execution Plan

**النسخة:** 1.0 — نطاق معتمد قبل بدء التنفيذ الجديد  
**التاريخ:** 18 نوفمبر 2026  
**الحالة:** `FINAL SCOPE / DESIGN BASELINE — GATE02 IMPLEMENTATION NOT STARTED`  
**اللغة:** العربية المصرية مع الحفاظ على المصطلحات الهندسية الإنجليزية  
**الاستخدام:** احفظ الملف بجوار مشروع Step07 داخل `STEP07_ACTIVE`، ولا تضفه إلى Step06 المحفوظ.

> **الهدف:** تحويل التكامل البرمجي الحالي إلى AI + Rules + Weather + Crop Recommendation + Unified Orchestration + Backend جاهز للربط مع Flutter، ومصادر Simulation، وESP32/IoT عبر واجهات ثابتة. **جاهزية واجهات التكامل** ليست ادعاء بتشغيل Hardware فعلي أو اعتماد زراعي ميداني.

---

## 0. ما هو الموجود الآن؟ وما لم يبدأ بعد؟

- **مرجع لا يُعدل:** `Desktop\system\6\FINAL_HANDOFF\AgriSense_Unified_Integration_V2_Step06_Windows_Accepted.zip`.
- **مكان التطوير:** `Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\AgriSense_Unified_Integration_V2`.
- **ملفات Gates والتوثيق:** مجلد `_GATES` بجوار المشروع داخل `STEP07_ACTIVE`.
- **اختبارات Windows السابقة:** `393 passed, 1 skipped` (الـSkip متعمد عند وجود Ultralytics)، وPreflight `failures=0` وتحذير عن Crop Profiles غير مكتملة التحقق؛ اختبارات الـ10 workflows عبر HTTP ناجحة، واختبارات المناخ والحالات الآمنة للأمراض والري ناجحة على بيئة Windows التطويرية.
- **Gate01:** مراجعة الـWorkflow ومطابقة `31/31` ملفًا أساسيًا مع Step06، مكتملة.
- **Gate02:** لم تُعتمد أو تُثبت حزمة تصميم نهائية على جهاز المستخدم بعد. الحزم السابقة مسودات استُبدلت بهذه الخطة.
- **مهم:** لا يوجد حاليًا كتالوج جاهز للمحاصيل الإضافية؛ سنبحث البيانات ونبني `Crop Catalog` خلال Step07. المحاصيل التي تملك Disease/Climate Models حاليًا: **الطماطم والخيار فقط**.
- **خارج النطاق تمامًا:** `Disease Severity`، وأي افتراض أنه كان مطلوبًا أو مخططًا له.

## 1. قاعدة التصميم: بيئتان × ثلاثة اختيارات

**بيئة 1:** `open_field` (أرض مفتوحة). **بيئة 2:** `greenhouse` (صوبة). في كل بيئة:

1. `plant_selected_crop`: المستخدم عارف المحصول وبيختاره من القائمة المدعومة.
2. `recommend_crop`: المستخدم لا يعرف المحصول، والسيستم يرتب **عدة محاصيل** حسب التربة والطقس والبيئة والموسم.
3. `monitor_existing_crop`: الأرض مزروعة بالفعل؛ متابعة الحالة حسب البيانات والموديلات المتاحة.

**عدد رحلات المستخدم = 6.** **اختبارات القبول القديمة = 10** لأن `plant_selected_crop` و`monitor_existing_crop` مُفصَّلتان إلى خيار وطماطم في كل بيئة؛ بينما `recommend_crop` مسار واحد في كل بيئة. ليس معنى ذلك أن واجهة Flutter تعرض 10 عمليات منفصلة.

**External Weather API:** يتم طلب الطقس الخارجي في **الحالات الست كلها** (Current + Forecast مع المطر والرياح والحرارة والرطوبة) باستخدام موقع الأرض وبيانات زمنية معروفة. إذا فشل الجلب أو غاب الموقع، تظهر `weather_unavailable` أو `location_required` أو `stale` ويُفصل ما يمكن تقييمه عن ما يحتاج بيانات إضافية. لا تُختلق قيمة أو ترتيب موثوق من طقس غائب، ولا تتوقف كل الخدمة بالضرورة إن أمكن استجابة جزئية صادقة.

## 2. مثال تطبيقي لكل حالة (التدفق المستهدف النهائي)

> **جميع الأمثلة والأرقام أدناه توضيحية لا تمثل نتائج تنفيذ حقيقية أو وصفات زراعية.** تتغير القيم والتوصيات بعد تجهيز مصادر المحاصيل والتحقق من وحداتها وطرق القياس.

### A1. Open Field — معروف المحصول `plant_selected_crop`

**مثال:** المزارع اختار **طماطم**، وعنده 7-in-1 Soil Sensor وموقع أرض.

1. Flutter/Client يرسل `environment=open_field`, `scenario=plant_selected_crop`, `crop=tomato`, و`farm_id`, `plot_id` وموقع الأرض وقراءات التربة.
2. **Weather Service** تجلب بيانات الطقس الخارجي والتوقعات؛ ترصد تأخر الخدمة أو نقص العناصر ولا تختلق بيانات.
3. **Rule 1** تتحقق من 7 قراءات التربة (moisture/temp/pH/EC/N/P/K)، وتنتج Soil Assessment بالوحدات والمصدر والوقت.
4. **Rule 2** تستقبل نتيجة Rule 1 مع WeatherContext وCrop Profile الخاصة بالطماطم وتقيم *الطماطم فقط*. الـOrchestrator يسجل أي بيانات/شروط ناقصة.
5. **Decision Engine** يعرض ملاءمة التربة والطقس والأسباب والتحسينات المطلوبة وحالة الثقة/التغطية، بدون زرع تلقائي.

**العلاقة:** `Rule1 + Weather + Tomato Profile → Rule2 → Decision Engine`.

**لا يعمل:** Disease Model أو Rule 5 أو Greenhouse Climate Model أو Rule 3/4 كدورة تحكم.

**الحالي مقابل المستهدف:** Rule1→Rule2 موجود؛ Weather auto-fetch وتقييمه المتسق والتقرير الموحد تحتاج استكمال.

### A2. Open Field — غير معروف المحصول `recommend_crop`

**مثال:** المزارع لا يعرف يزرع إيه، فيرسل نفس معلومات الأرض دون `selected_crop`.

1. Rule 1 تحلل التربة، وWeather Service تجيب التنبؤات لموقع الأرض.
2. الـCrop Catalog يحدد المحاصيل المدعومة في تلك المنطقة/الموسم/البيئة والصالحة للتقييم.
3. Rule 2 تقيّم **كل محصول مؤهل** بنفس منهج المقارنة الموثق، لا تقصر الترشيح على الخيار والطماطم.
4. Ranking Engine يرتب النتائج مع `reasons`, `coverage`, `missing`, `source references` وسبب استبعاد أي محصول.
5. التقرير يعرض مثالًا شكليًا مثل `بصل 88% / قمح 81% / بطاطس 73%` **لكن هذه نسب افتراضية لا تستخدم في التطبيق**؛ الدرجة النهائية تتطلب ملفات محاصيل صحيحة وسياسة معايرة واضحة.

**العلاقة:** `Rule1 + Weather + CropCatalog → Rule2(multi-crop) → Ranking → Decision Engine`.

**لا يشترط** وجود Disease Model أو Climate Model لكل محصول قابل للترشيح.

**الحالي مقابل المستهدف:** Rule2 تدعم Profiles بشكل ديناميكي لكن القائمة الحالية خيار/طماطم فقط؛ **الكتالوج الإضافي غير موجود ويُبنى من الصفر**.

### A3. Open Field — محصول مزروع بالفعل `monitor_existing_crop`

**مثال:** خيار مزروع، مع قراءة تربة وصورة ورقة بها أعراض.

1. Weather Service تجلب الطقس الحالي والتوقعات الخارجية، مع جودة/صلاحية الزمن.
2. Rule 1 تقيّم التربة **عند توافر قراءاتها**؛ غيابها لا يخلق قراءة وهمية.
3. عند رفع الصورة فقط: `Cucumber Disease Model → Rule 5`، مع التحقق من المحصول ودرجة الثقة.
4. Decision Engine يجمع تقييم التربة، الطقس، نتيجة مرض الورقة والإرشادات المشروطة وتاريخ القياس؛ يمكن أن يعرض `environmental_review_requested`، لكن لا يثبت أن الطقس سبب المرض.
5. عند غياب الصورة يظل Monitoring متاحًا في الفروع الأخرى، وفرع المرض `skipped: missing_image`.

**العلاقة:** `Weather + [Rule1 optional] + [Disease→Rule5 optional] → Decision Engine`.

**لا نعيد استخدام Rule 4 الخاصة بالصوبة لإرسال أمر ري للحقل دون تصميم مستقل موثق**، ولا نُشغّل أجهزة من تشخيص مرض.

**الحالي مقابل المستهدف:** Rule1/مرض→Rule5 موجودان؛ دمج الحالة وتاريخها وطقسها المستمر يحتاج استكمال.

### B1. Greenhouse — معروف المحصول `plant_selected_crop`

**مثال:** صوبة فاضية وصاحبها مختار **خيار**.

1. Weather Service تجلب **الطقس الخارجي** للموقع؛ ليس بديلًا عن قراءات الصوبة.
2. Rule 1 تقيم التربة/الوسط المزروع بطريقة القياس الصحيحة.
3. Greenhouse observations: T/RH/Light/CO₂ وغيرها تُستخدم عند توافرها.
4. Rule 2 تقيّم **الخيار المحدد** مع سياق الصوبة والطقس الخارجي وProfile الخيار.
5. يعرض التقرير تحضيرات الصوبة والمشكلات والقياسات الناقصة.

**العلاقة:** `Rule1 + Greenhouse Observations + Weather + Cucumber Profile → Rule2 → Decision Engine`.

**لا تعمل دورة Rule 4 لري نبات غير مزروع أو أي Actuator**. Rule3/4 كقواعد متابعة تشغيلية لا تُفرض في Pre-plant؛ أي فحص بيئي هنا استشاري، ويجب توثيق كيفية استخدام بيانات الصوبة في التقييم.

### B2. Greenhouse — غير معروف المحصول `recommend_crop`

**مثال:** صوبة فاضية والمستخدم محتاج ترشيح محصول.

1. Weather Service تجلب الطقس الخارجي، بجانب بيانات التربة والصوبة.
2. Rule 1 تقيّم التربة.
3. Crop Catalog يرجّع محاصيل تدعم `greenhouse` بحسب الموسم ومراجعها وحالة اكتمال الملفات.
4. Rule 2 ترتب المحاصيل المؤهلة حسب المتطلبات الموثقة.
5. النتيجة تعرض مثلًا خيار/طماطم/فلفل/خس **كمجرد مرشحين محتملين يتوقف توفرهم الفعلي على البيانات التي سنبحث عنها**، مع بيان أي Crop Profiles غير جاهزة.

**العلاقة:** `Rule1 + Weather + GH Observations + CropCatalog → Rule2(multi-crop) → Ranking → Decision Engine`.

**ممنوع** تشغيل موديل طماطم على فلفل، أو اشتراط Disease Model لترشيح محصول.

### B3. Greenhouse — محصول مزروع بالفعل `monitor_existing_crop`

**مثال:** خيار مزروع في صوبة؛ قراءات حساسات حديثة وصورة ورقة وطلب تقييم ري.

1. Weather Service تجلب السياق الخارجي؛ Data Fusion يفصل القياسات الخارجية عن الداخلية ولا يخلط Forecast مع Observed.
2. Rule 1 تقيم بيانات التربة إذا وصلت.
3. عند طلب المناخ وتوفر **6 قراءات متتابعة صالحة**: `Cucumber Climate Model → Rule 3` لإخراج توقعات T/RH وتقييم الظروف.
4. عند وجود بيانات الري وطلب تقييمه: **Rule 4** تقيم الرطوبة/الماء/الجرعة وحالة الحدود والتحذيرات **وفق شروطها الخاصة**. لا تعتمد على Rule3 وحدها كتصريح ري.
5. عند وجود صورة: `Cucumber Disease Model → Rule 5`.
6. **Orchestrator/Decision Engine** يجمع نتائج Rules 1/3/4/5 والطقس، ويتحقق من توافق `farm_id/plot_id/crop/time`، ويرصد نقص البيانات والإنذارات والتعارضات؛ Rule5 تستطيع طلب مراجعة سياق Rule3 **استشاريًا**، وليس تشغيلها أو تشغيل Rule4 بالقوة.
7. **Simulation** (بعد ربطها) تستقبل `proposed/simulated events` فقط، ترجع ACK/feedback افتراضي، ويعاد تقييم حالة محدثة ضمن حدود واضحة لمنع التكرار اللانهائي.
8. **الأجهزة الحقيقية ليست مفعّلة:** تظل المضخات والمراوح والنوافذ خارج التنفيذ الميداني حتى توفر Firmware/Driver/Identity/Interlocks/Watchdog/Manual Override واختبارات جهاز مستقلة.

**العلاقة:** `Weather + Rule1? + (Climate→Rule3)? + Rule4? + (Disease→Rule5)? → DecisionBundle → [Simulation feedback]`.

**مثال نتيجة افتراضية:** حرارة مرتفعة وفق Rule3، صورة مرض وفق Rule5، بيانات ري غير كافية وفق Rule4. النتيجة **تحذيرين وقرار ري معلّق**، وليس `pump_on=true`.

**الحالي مقابل المستهدف:** لكل فرع مسار اختبار موجود؛ **قرار الدمج المشروط بين الفروع + history + simulation feedback + عزل القراءات** يحتاج تنفيذ.

---

## 3. Dependency Matrix: مين يتواصل مع مين؟

| From | To | نوع العلاقة | سياق التفعيل | البيانات المتبادلة | السياسة عند النقص/التعارض |
|---|---|---|---|---|---|
| Rule1 | Rule2 | Data dependency | Pre-plant في البيئتين | Soil normalized assessment + quality/time | Missing/invalid معلنة؛ لا تأليف Soil data |
| External Weather | Rule2 | Data + decision context | Pre-plant في البيئتين | Current/Forecast + source/freshness | Graceful partial/abstain؛ لا score وهمي |
| GH Sensors | Rule2 | Data context | Pre-plant Greenhouse | T/RH/Light/CO₂ observed | يوضح الغائب؛ لا Actuation |
| Climate Model | Rule3 | Data dependency | Monitoring Greenhouse عند الجاهزية | Predicted Tair/Rhair + window/model version | Missing/stale/unsupported يوقف هذا الفرع فقط |
| Rule3 | Rule4 | Execution-order + decision-context **وليس تصريح ري** | Monitoring GH عند وجود طلب ري | حالة المناخ لتجميع التقرير؛ Rule4 تأخذ بياناتها المستقلة | Hard irrigation guards تتقدم على أي advisory |
| Disease Model | Rule5 | Data dependency | Monitoring بدعم crop وصورة | label/confidence/model release status | low confidence/unsupported → abstain/insufficient |
| Rule5 | Environmental Review | Advisory request | حالة مرض مع سياق ملائم | recommendation/review flag | لا استدعاء قسري لقواعد التحكم؛ لا استنتاج سبب |
| Rule1/2/3/4/5/Weather | Decision Engine | Fusion | حسب المسار | findings, statuses, reasons, versions, provenance | hard block > advisory؛ conflict/missing منفصل |
| Decision Engine | Simulation | Virtual event only | اختبار المحاكاة | proposed_action/trace_id + feedback | bounded loop؛ لا physical commands |
| IoT Adapter | Ingestion | Telemetry | المستقبل: أجهزة حقيقية | device/plot/crop/time/unit/seq | authentication, replay/stale/unit guards |

**التنفيذ ليس سلسلة واحدة إجبارية.** الـOrchestrator يقرر `executed/skipped/blocked/unavailable` لكل فرع بناء على السيناريو وCapability Registry والبيانات الفعلية.

## 4. Weather Service — شرط أساسي في الست رحلات

- **Inputs:** farm/plot identity؛ إحداثيات أو موقع مصرح به من المستخدم، timezone.
- **Outputs:** `WeatherContext` موحّد: provider, observed_at, fetched_at, temp, RH, rainfall, wind, forecast, units, source, quality, stale/status.
- **Source design:** نراجع عميل Open-Meteo الموجود، ونعيد استخدامه إذا طابق المطلوب؛ لا نقلّده من الصفر بلا داعٍ. إضافة cache/timeouts/retries bounded.
- **Weather vs Greenhouse:** الطقس **خارجي** في البيئتين؛ لا يحل محل Climate Model أو GH Sensors. استخدام Weather outputs كمدخل مباشر لموديل المناخ يتطلب تطابق Feature Mapping المدرب.
- **Failures:** missing location/timeout/5xx/stale/wrong units تتسجل بوضوح؛ لا إفشاء إحداثيات دقيقة في سجلات عامة أو تقارير غير لازمة.
- **Tests:** تغطية الست حالات + current/forecast/timezone/units/location failure/fallback/concurrency.

## 5. Crop Catalog — سيُبنى الآن، لا توجد نسخة جاهزة

### 5.1 منهج البناء

1. اختيار **قائمة أولية** لمحاصيل مناسبة للنظر فيها في مصر (أمثلة للبحث فقط، وليست Profiles متاحة): قمح، ذرة، بطاطس، بصل، فول بلدي، فلفل، باذنجان، خس، بجانب طماطم وخيار.
2. الرجوع إلى مراجع زراعية موثوقة **لكل محصول ولكل خاصية**، وخاصة المراجع المصرية عند اختلاف المواسم والأقاليم (وزارة الزراعة/مركز البحوث الزراعية والمراجع الجامعية)، ويمكن الاستعانة بـFAO وغيرها حسب نوع الخاصية. **لا نعتمد أي رقم من القائمة دي بلا مصدر وطريقة قياس**.
3. تسجيل crop_id/الأسماء/البيئة/المنطقة والموسم/الاحتياجات (soil/EC/pH/NPK/weather/temp/RH/light/CO₂ إن لزم)، مع الوحدات، القيود، `references`, `review_status`, completeness.
4. فصل `can_recommend` و`can_select` و`can_monitor_soil` و`has_disease_model` و`has_climate_model` و`has_irrigation_profile`.
5. تحسين Rule2 لاستخدام كتالوج مرن؛ ترتيب المحاصيل بناء على عوامل قابلة للمقارنة مع إظهار coverage/uncertainty، وليس حساب نسبة مزيفة عند وجود حقول ناقصة.
6. إجراء تجارب Add/Update/Disable/Remove وDependency/rollback من غير كسر الخيار والطماطم.

### 5.2 حدود الدعم

- المحاصيل الجديدة تدخل **Recommendation** بعد اكتمال Profile المطلوبة وتفعيلها.
- دخولها في `plant_selected_crop` ممكن وفق `can_select` والمعايير، وليس بشرط وجود Disease Model.
- دخولها في **Intelligent Disease Monitoring** يتطلب موديل خاص أو نتيجة `not_available` صريحة؛ لا تعيد استخدام موديل الطماطم لمحصول آخر.
- أي حدود ري غير معتمدة أو غير قابلة للمقارنة بوحداتها تظل غير مفعلة للتحكم.

## 6. AI, Rules & Component Management

- الحفاظ على 4 موديلات الـAI الحالية وأوزانها وعقودها، ما لم تظهر ضرورة موثقة لتغيير متعمد في مراحل لاحقة.
- الاستفادة من `Crop Profiles` و`Model Registry` و`Component Lifecycle` الموجودة، دون مضاعفة المنطق.
- إضافة/تعديل/تعطيل/إزالة المحاصيل والمكونات تتطلب: dependency preflight, affected scenarios, versioning, rollback, tests, no broken routing.
- تعريف سلوك واضح عندما يُعطل Rule أو Model إلزامي في مسار ما: يعلن `blocked` أو `unavailable` ولا ينتقل بصمت إلى موديل غير صحيح.
- منع `if crop_id ==` المتناثرة في Rule2 عند إضافة Crop Profile جديدة.
- التعديل والحذف عند النشر يحتاجان صلاحيات مناسبة؛ لا تُترك Endpoints الإدارية عامة بلا حماية.

## 7. IoT/Embedded/Simulation — المعنى الدقيق لـ «جاهز للربط»

**الموجود:** `iot/contracts.py`, `iot/adapters.py`, Sensor Registry/Mapping, recommendation-only controllers, DisabledESP32Adapter, partial simulator. تم اختبار أن أوامر المضخات لا تُرسل في حالات التطوير الحالية.

**الذي سنكمله برمجيًا:**

- Ingestion Contract مشترك بين `source=simulation|esp32` مع `farm_id/plot_id/crop_id/device_id/sensor_id/sequence/timestamp/units/quality` وعزل القراءات وعدم تداخل الأجهزة.
- Simulation: replay → ingestion → model/rule workflow → decision report/virtual proposed action → virtual ACK/feedback → bounded re-evaluation.
- Physical path معطل افتراضيًا. واجهات Transport/ACK/Interlock/Watchdog/Manual Override موثقة وقابلة للاختبار بمعزل عن الهاردوير.

**ليس جزءًا من هذا التسليم:** Firmware ESP32 الفعلي، وصل الأسلاك وتوصيل حساسات حقيقية، تشغيل مضخات/مراوح/نوافذ فعليًا، إثبات السلامة الميدانية. هذه أعمال لاحقة مع فريق الـEmbedded وتتطلب اختبارات على الأجهزة، ولا يمكن ضمان Plug-and-Play بدونها.

## 8. خطة المراحل السبع النهائية (Gate Plan)

### Gate 01 — Audit & Baseline Verification ✅ مكتملة

**مدخلات:** Step06 ZIP + Workflow figures/text + Windows evidence.  
**نتيجة:** 31/31 critical files matched؛ 6 journey groups؛ 10 current test scenarios؛ خريطة مكونات وفجوات.  
**حالة:** `GATE01_AUDIT_COMPLETE` — لم يتم تعديل كود المشروع.

### Gate 02 — Final Requirements & Rule Dependency Policy ⏳ التالية

**نعمل:** اعتماد هذا المستند كمرجع؛ بناء Matrix مفصلة لكل حالة، Trigger/Required data/Upstream/Status/Error/Safety، ترجيح التعارض، Weather-in-six وCrop Catalog scope وSimulation boundary، وتحديد نقاط الخلاف بين النص القديم والتصميم الآمن الحالي.  
**التسليم:** `FINAL_RULE_DEPENDENCY_MATRIX.md`, `GATE02_POLICY.md`, `GATE02_ACCEPTANCE_CASES.csv`, `GATE02_REVIEW_EVIDENCE.json`.  
**الإغلاق:** Traceability تغطي 6 user journeys + تفريعات crop، 100% من العلاقات المطلوبة، دون افتراض `Weather auto-fetch` أو Crop Catalog implemented.

### Gate 03 — Architecture & Versioned Contracts

**نعمل:** ADRs وعقود `WeatherContext`, `CropProfile/Capabilities`, `DataEnvelope`, `DecisionBundle`, `SimulationEvent/Feedback`, `IoTTelemetry`, Error/Status، Migration/Compatibility وسياسة تحديث أو إزالة المكونات.  
**التسليم:** `ORCHESTRATION_DESIGN.md`, `API_CONTRACT_DESIGN.md`, architecture/sequence diagrams, implementation checklist.  
**الإغلاق:** وضع mock/contract tests والتأكد من عدم كسر endpoints الحالية؛ لا تعديل AI weights أو hard safety guards.

### Gate 04 — Implementation in STEP07_ACTIVE

**ترتيب التنفيذ الفرعي:**

- **04A** Weather Service موحدة وجلب الطقس تلقائيًا في كل حالة، مع failure handling وlocation scope.
- **04B** بحث وتوثيق وتهيئة Crop Catalog لمجموعة مدروسة من محاصيل مصر، وتطوير scoring/coverage والتوسعة في Rule2.
- **04C** Context isolation وData Fusion وDecision Engine + Conditional Orchestrator وRule-to-Rule advisory/conflict policies.
- **04D** Component lifecycle، إضافة/تعديل/تعطيل/إزالة آمنة، نسخة rollback وDependency checks.
- **04E** Simulation adapters/events/feedback محدودة، plus IoT ingest boundary، ودعم history/trace IDs وتقارير.

**الإغلاق:** كل ميزة معها اختبارات وحدة وتكامل واضحة؛ عدم تغيير أو تعطيل أي Safety Guard؛ الحفاظ على المزايا الحالية؛ الاعتماد على نسخة Step07 فقط.

### Gate 05 — Full Regression + Cross-Rule Acceptance

**اختبارات إلزامية:**

1. الست رحلات الرئيسية والـ10 سيناريوهات القديمة؛ ما زالت صالحة.
2. Weather API called in **all six**؛ rain/wind/temp/RH/forecast، location missing، timeout، stale، offline/cache، تغير وحدة القياس.
3. Rule1→Rule2 مع تربة invalid أو missing؛ crop-specific اختيار؛ multi-crop ranking وتفسيره.
4. إضافة محاصيل بملفات موثقة؛ إضافة/تعطيل/حذف محاصيل؛ عدم كسر الطماطم والخيار.
5. Crop recommendation للمنطقة/الموسم المناسبين؛ crop unsupported monitoring returns truthful status.
6. Climate→Rule3 وRule4 independent guards وDisease→Rule5 وRule5→environment advisory؛ حالات تعارض وحجب وقراءات قديمة وlow confidence.
7. `farm_id/plot_id/device_id/crop_id` isolation؛ منع اختلاط readings من موقعين أو جهازين.
8. Replay/virtual ACK/feedback loop bounded؛ ممنوع hardware actuators.
9. Existing tests and new tests 0 failures؛ Windows preflight 0 failures؛ manifest hashes.
10. اختبارات تغير الـModel/Rule Registry وإلغاء التسجيل/التحديث مع Dependency/rollback، وتأمين الإدارة.

**التسليم:** `TEST_REPORT.md`, reproducible evidence, changed-files list, unresolved external risks.  
**الإغلاق:** كل critical acceptance tests مكتملة؛ لا تختصر نجاح 10 smoke scenarios إلى إثبات كل شروط التفاعل.

### Gate 06 — API Contract Freeze & Team Handoff

**نعمل:** أمثلة Requests/Responses، OpenAPI/Schema، error codes، status enums، crop capability discovery، API versioning، إعدادات الطقس والمواقع، دليل إرسال telemetry، وربط simulation وFlutter وESP32، وsecurity/admin notes.  
**التسليم:** `API_INTEGRATION_CONTRACTS.md`, `FLUTTER_GUIDE.md`, `SIMULATION_GUIDE.md`, `EMBEDDED_GUIDE.md`, fixtures, sample clients/collections.  
**الإغلاق:** Mock clients للثلاث فرق تنجح على عقود بيانات ثابتة، من غير هاردوير حقيقي.

### Gate 07 — Final Windows Acceptance & Step08 Handoff

**نعمل:** fresh extraction/checks، regression، preflight، smoke على الصور، تدفقات المناخ، مسارات الطقس والمحاصيل والـcross-rule، مراجعة manifest/reproducibility، تجميع ZIP نهائية وتقارير.  
**التسليم:** `STEP08_FINAL_SOFTWARE_HANDOFF.zip` + `FINAL_HANDOFF_REPORT.md` + evidence.  
**الإغلاق:** يمكن لفريق Flutter والمحاكاة والـEmbedded بدء التكامل البرمجي حسب الـContracts؛ الإعلان عن حدود field/hardware validation بوضوح.

## 9. Definition of Done — متى نقول خلصنا الجزء الخاص بك؟

لا نستخدم تعبير «AI/Rules/Backend جاهز للتسليم» إلا إذا:

- كل رحلة من الست لها End-to-End software path واضح، وكل مسار يعلن ما اشتغل وما تخطّى وأسبابه.
- Weather auto-fetch موجود ومختبر في البيئتين والثلاث سيناريوهات، مع fallback صريح.
- Rule2 يمكنها ترشيح **أكثر من محصولين** من Crop Catalog جديدة بحثنا مصادرها وسجلنا متطلباتها؛ مع طريقة ranking مفسَّرة.
- Selected Crop يدعم قائمة قابلة للتوسيع مع قيود Capability/Env؛ monitoring لا يعيد استخدام موديل غير مطابق.
- Rule-to-Rule وDecision Engine تنسقان بيانات/قرارات قواعد Rules 1–5 وتكشفان النقص والتعارض؛ لا actuation غير مصرح.
- Data Scope/Provenance/Freshness/Versions سليمة.
- تعديل/إضافة/حذف/تعطيل المكونات محميان باعتماديات واختبارات وRollback.
- Simulation events and virtual feedback تعمل عبر نفس عقود Data Ingestion مع عدم إرسال أوامر Physical.
- API Contracts والمستندات قابلة للاستخدام بواسطة Flutter/Simulation/Embedded teams؛ الاختبارات النهائية على Windows ناجحة.
- Step06 archive immutable؛ Step07 changes موثقة مع تقرير وبصمات ZIP النسخة الجديدة.

**لا يدخل في Definition of Done:** اعتماد ميداني لمعادلات وThresholds غير متحقق منها، نشر عام دون Auth، تشغيل فعلي لمضخات أو مراوح أو توصيل ESP32، أو Disease Severity.

## 10. الخطوة العملية التالية فور اعتماد الملف

1. **لا تحمّل حزم Gate02 القديمة**؛ اعتبارها drafts غير معتمدة.
2. احفظ هذا الملف بجوار المشروع، مثلًا:
   `Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\AgriSense_STEP07_MASTER_WORKFLOW_EXAMPLES_AND_FINAL_7_GATE_PLAN_AR.md`.
3. نبدأ Gate02 مباشرة بـ`RULE_DEPENDENCY_MATRIX` مفصلة لكل Scenario ومراجعة تضارب المتطلبات الأصلية مع حدود النسخة الحالية.
4. Gate03 تصمم الـContracts؛ Gate04 تنفذها؛ Gate05–07 تختبر وتوثّق وتسلم.
5. **لا تحتاج ملف Crop Catalog منك**؛ لأنه غير موجود. سنبحث ونجمع المصادر الزراعية ونوثقها في Gate04B، ونحسم قائمة المحاصيل المؤهلة خلال Gate02/03.

---

### القرار المختصر

**قاعدة المشروع:** بيئتان × 3 اختيارات، Weather API في الكل، `Rule1→Rule2` قبل الزراعة، `Climate→Rule3 / Rule4 conditional / Disease→Rule5` في الصوبة المزروعة، وDisease→Rule5 في متابعة الأرض المفتوحة، وDecision Engine يوحّد النتائج. Crop Catalog المصرية متعددة المحاصيل **سيتم إنشاؤها**، وموديلات المتابعة الفعلية حاليًا للطماطم والخيار فقط. الـSimulation وIoT/Flutter يندمجون عبر عقود جاهزة تُبنى وتختبر ضمن الخطة، من دون الادعاء أن الـHardware شغال مسبقًا.
