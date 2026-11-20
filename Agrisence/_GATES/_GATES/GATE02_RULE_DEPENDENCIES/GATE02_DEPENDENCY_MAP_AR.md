# Gate 02 — خريطة الاعتماديات النهائية وحالة التنفيذ

**الحالة:** DESIGN CANDIDATE، لم يُنفذ الكود الجديد بعد، وGate 02 لا تُغلق إلا بعد Evidence Windows ومراجعة المصفوفة. **مرجع المتطلبات الوحيد:** `AgriSense_STEP07_MASTER_WORKFLOW_EXAMPLES_AND_FINAL_7_GATE_PLAN_AR.md` (18 Nov 2026).

## 1) اللي ثبتناه من Step06 فعليًا

| الجزء | ما ظهر في الكود | دليل المصدر |
|---|---|---|
| 6 رحلات مستخدم (بيئتان × 3) | `WorkflowRequest` مع enums؛ 10 حالات طماطم/خيار للتجارب | `api/unified_workflow.py:25-63`; `config/workflow_graph.json`; `examples/unified_10_workflow_requests.json` |
| Preplant Rule1 → Rule2 | يستدعي `evaluate_preplanting` ويمرر Soil result إلى `evaluate_crops` | `api/unified_workflow.py:100-130`; `services/preplanting_service.py:51-123` |
| Greenhouse Climate → Rule3 | 6 قراءات وopt-in | `api/unified_workflow.py:152-178`; `rules/backend_adapter.py:435-455` |
| Rule3 → Rule4 | **ترتيب** في الجراف؛ Rule4 تستقبل `irrigation` وقراءات الري، لا نتيجة Rule3 نفسها | `config/workflow_graph.json`; `rules/backend_adapter.py:459-510` |
| Image → Disease Model → Rule5 | عند صورة مع `/workflow/monitor` | `api/unified_workflow.py:213+` |
| External Weather | `weather` optional input. عميل Open-Meteo حاليًا يطلب حرارة ورطوبة فقط، غير مربوط auto-fetch بالست حالات | `api/unified_workflow.py:25-42`; `vendor/rules/weather_openmeteo.py` |
| Crop Profiles | حالياً طماطم/خيار، وRule2 Profile-driven | `config/profiles_dynamic_draft.json`; `rules/rule2_crop_suitability.py:188+` |
| Simulation | Adapter مستقل، وليس جزءًا من `/cycle`، وممنوع `send_command` | `iot/adapters.py` |
| الـ6 readings | buffer عالمي بلا `farm/plot/device/session` scopes | `data_collection/data_buffer.py`, `api/app.py` |

## 2) مصفوفة التنفيذ الدقيقة (المطلوب في Gate04)

| الرحلة | Rule1 | Rule2 | Climate/Rule3 | Rule4 | Disease/Rule5 | الطقس الخارجي | النتيجة |
|---|---|---|---|---|---|---|---|
| Open Field — Known Crop | Required | Selected crop | ممنوع | ممنوع | ممنوع | Required | Soil + weather + crop assessment |
| Open Field — Recommend | Required | Multi-crop ranking | ممنوع | ممنوع | ممنوع | Required | مصر: ranked eligible sourced crops |
| Open Field — Monitor | If soil | لا | ممنوع | ممنوع | If image & model | Required | monitoring consolidated |
| Greenhouse — Known Crop | Required | Selected crop + GH context | لا دورة تحكم | ممنوع | ممنوع | Required | greenhouse preparation |
| Greenhouse — Recommend | Required | Multi-crop ranking + GH context | لا دورة تحكم | ممنوع | ممنوع | Required | eligible greenhouse crops |
| Greenhouse — Monitor | If soil | لا | If six readings and opted in | If irrigation request + valid context | If image & model | Required | unified decisions+conflicts |

- **المعروف حاليًا**: tomato/cucumber متاحان؛ Crop Catalog الأوسع غير موجود، فلا ننسب له نسب تقييم أو أدلة ليست في المشروع.
- **المحاصيل الجديدة**: تضاف للـRecommendation بعد Profile موثق ومحكوم بالمنطقة/الموسم/البيئة والقياس؛ لا يلزم Disease/Climate Model إلا عند طلب متابعة AI لذلك المحصول.
- **حالات الطقس**: لازم كل Route يرجّع WeatherContext سواء `available` أو `weather_unavailable` أو `location_required` أو `weather_stale`. مفيش أي موقع افتراضي أو درجات حرارة مختلقة.

## 3) روابط الـRules — DATA / ORDER / ADVISORY

| من → إلى | النوع | متى؟ | ماذا تنتقل؟ | في حالة النقص |
|---|---|---|---|---|
| Rule1 → Rule2 | DATA | جميع حالات ما قبل الزراعة | soil quality, normalized readings, methods, times | `insufficient_data` مع الأسباب |
| Weather → Rule2 | DATA_CONTEXT | قبل الزراعة في البيئتين | current/forecast خارج الصوبة + زمان/مكان/مصدر | جزئي أو امتناع؛ لا درجة نهائية مزيفة |
| GH observed → Rule2 | DATA_CONTEXT | GH preplant | حرارة/رطوبة/إضاءة/CO₂ حقيقية أو محاكاة | `not_assessed` للعامل المفقود |
| Climate Model → Rule3 | DATA | GH monitor opt-in | predicted Tair/Rhair + model metadata | skip branch إذا 6 readings غير صالحة |
| Rule3 → Rule4 | **ORDER only** | GH monitor + irrigation config | ترتيب، وليس قرار تشغيل | Rule4 حواجز منفصلة، لا pump |
| Irrigation inputs → Rule4 | DATA | GH monitor irrigation | moisture/level/method/dose/profile | `blocked_unverified_threshold` عند الحدود غير المعتمدة |
| Disease Model → Rule5 | DATA | monitor عند صورة لموديل مدعوم | class/confidence/model status | skip أو abstain حسب الحالة |
| Rule5 → Environment Review | ADVISORY | عند ملاحظة تستدعي مراجعة | context request فقط | `review_unavailable` بدون تشغيل أجهزة |
| Rule results → Decision Engine | EVIDENCE | حسب السيناريو | statuses, missing, warning, confidence, provenance | تقرير صادق مش `pump_on` |
| Decision → Simulation | SIM_ONLY | Opt-in بالتجربة | virtual proposed action + trace | virtual ACK/idempotency، ممنوع actual actuation |

**قصدنا بـRule-to-Rule integration:** لا تعمل قواعد على بعضها مباشرة إذا كانت dependencies خارجية؛ الـOrchestrator ينسّق، يقرأ نتائج الـRules الصحيحة لنفس `farm_id/plot_id/crop_id/time` ثم يخرج `DecisionBundle`؛ لا ينشئ causal chain غير متفق عليها.

## 4) سياسة التعارض والأمان

1. **Hard safety first**: لا أوامر ESP32/مضخات/مراوح/شبابيك حقيقية في Gate02 أو Gate04 simulation-only. مجرد وجود Driver contract مش ترخيص تشغيل.
2. حالات نقص/قدم/خلط timestamps/units/plots لا تتحول لقيم صفر افتراضية، ولا تستعمل نتيجة محصول آخر.
3. Rule4 تستبقي moisture threshold/medium/method/interlocks و`blocked_unverified_threshold`، ولا تتلقى أمر ري من Rule5 أو Rule3.
4. Rule5 low confidence: يعرض uncertainty/insufficient_data، من غير علاج حاسم أو auto intervention.
5. قاعدتان متعارضتان: decision engine يحافظ على أسباب القرارين ويضيف `conflict` و`manual_review_required` مع تمنّع عن أي Action غير مضمون.
6. نتائج `greenhouse_observations` في preplant ليست بديلًا تلقائيًا عن 6 قراءات المناخ المتتابعة في monitoring.
7. طلب المستخدم "فكك من تصريح زراعة" يعني **لا رخصة حكومية**؛ وهنعبر عن اختيار المحصول كتوصية واضحة. ده لا يبرر تعطيل Domain Safety Gates أو تزييف درجة الملاءمة.
8. واجهات إضافة/تعديل/حذف النماذج والقواعد ليست واجهات Public مفتوحة عند النشر: AuthN/AuthZ+audit+rollback requirement قبل Network exposure.

## 5) ما هو مطلوب في Gate03 و04 و05

- **Gate03 — التصميم التنفيذي:** Weather DTO/Provider; CropCatalog schema/eligibility & provenance; `DecisionBundle`; Resolver; scoped time-series store; simulation protocol; CRUD migration/rollback; API compatibility/error contract.
- **Gate04 — التنفيذ الحقيقي:** new code في نسخة Step07 فقط، بدون تغيير Model Weights ولا إزالة الحماية السابقة.
- **Gate05 — الاختبارات:** 52 اختبار قبول مخطط (10 legacy scenario +6 weather +6 failure +8 cross-rule +8 crop +5 data integrity +5 IoT simulation +4 API/security)، بجانب full regression وpreflight؛ الاختبارات الـ52 **ليست ناجحة بعد، بل مستهدف تنفيذها**.
- **Gate06/07:** Freeze APIs للـFlutter والـSimulator والـESP32 وتجميع release zip مع evidence Windows.

## 6) تحذير هندسي مفيد قبل التنفيذ

الـWorkflow Graph الحالي يحتوي على `weather_context` في **Open Field** فقط؛ مشروع Weather Service في الصوبة لازم يضاف في config مع migration/version checks وليس بإضافة node غير معروف إلى `config/workflow_graph.json` مباشرة (الـValidator يرفض unknown graph nodes). دورنا في Gate03 وضع Migration آمنة.

## 7) مصادر بدء البحث (لم تُستخرج Crop Profiles بعد)

- Open-Meteo API Docs: https://open-meteo.com/en/docs — current/hourly/daily variables، timezone، وحدات وسياق الموقع.
- FAO ECOCROP: https://www.fao.org/land-water/resources/tools/databases/ecocrop/en — مرجع مبدئي للمتطلبات البيئية، لا يكفي وحده لإصدار توصية محلية لمصر.
- مصر: ستُراجع مصادر الإرشاد الزراعي الرسمية المحلية والصنف/الموسم/المنطقة/نوع التربة لكل محصول قبل تمكينه في ترتيب مرجعي.

**حالة البوابة بعد تجهيز الحزمة:** `READY_FOR_LOCAL_DESIGN_CHECK`؛ ليست `IMPLEMENTED` ولا `ACCEPTED` حتى يرسل المستخدم Evidence Windows وتراجع الملاحظات.
