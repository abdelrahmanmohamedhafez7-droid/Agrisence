# AgriSense Gate04 — M06 Scoped Rule 3 Read-Only Review

## الحالة
هذه حزمة **تنفيذ حقيقي محدود**، تُطبَّق فقط على مشروع `STEP07_ACTIVE/AgriSense_Unified_Integration_V2` بعد نجاح M05 الكامل واختبار موديلات الخيار والطماطم الحقيقيين على Windows. لا تغيّر ملف Step06 المرجعي.

## ما الذي تغير؟
- مسار تطوير جديد `POST /api/v2/readings/scoped/environment-review`.
- يشترط `scope` كامل (farm/plot/crop/device/session)، و`environment=greenhouse`، و`growth_stage`، و`local_datetime` يتضمن timezone.
- يستخدم **نفس Snapshot الست قراءات** لكل من Climate Model وRule 3، ويحافظ على كل حدود الفصل بين الصوب والمحاصيل.
- يستدعي `Rule 3` استشاريًا فقط. لا يستدعي `Rule 4` ولا أي Controller أو ESP32 أو Simulator.
- مخرجات Rule 3 تعرض أسباب النقص والتحذيرات، وتزيل أي محتوى أوامر. أي أمر قابل للتنفيذ يُرفض Fail-closed.
- لا يستنتج PPFD من `Iglob`، ولا ينسب قراءات `Tout/Rhout` إلى Open-Meteo؛ مصدرها مجرد بيانات النموذج في نفس Scope.
- إشارة التقرير الجزئي `decision_summary` ليست كشف تعارضات زراعية مكتملًا، ولا مكوّن Decision Engine النهائي.
- مسار v2 مقفول افتراضيًا ومحمي بحصر loopback **من دون مصادقة**؛ لا تفعّله على شبكة عامة. يستخدم ذاكرة مؤقتة فقط.

## الملفات
- `GATE04_M06_INSTALL.py` — يفحص Evidence وبصمات M05 قبل أي تعديل، ويحفظ Backup، ويرجع التغييرات لو التثبيت فشل.
- `GATE04_M06_VERIFY_WINDOWS.py` — فحص ملفات + Regression كاملة وإصدار Evidence.
- `GATE04_M06_SMOKE_REAL_MODELS.py` — مسار حقيقي مع الموديلين، بقراءات افتراضية، بدون أجهزة.
- `payload/` — ملفان جديدان وملفان مُحدَّثان فقط.

## الحفظ والفتح
1. احفظ `AgriSense_STEP07_GATE04_M06_RULE3_REVIEW_PATCH.zip` داخل `Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`.
2. افتح **نفس فولدر `_GATES`** في File Explorer ثم اكتب `powershell` في شريط العنوان واضغط Enter.
3. لا تفك ZIP يدويًا. استخدم خطوات رسالة ChatGPT المرافقة لاستخراج الحزمة إلى `_GATES\GATE04_IMPLEMENTATION\M06_SCOPED_RULE3`.
4. شغّل فحص `--dry-run` أولًا، ثم Installer، ثم اختبارات Windows، ثم Smoke.
5. ارفع `GATE04_M06_WINDOWS_EVIDENCE.json` و`GATE04_M06_REAL_MODELS_WINDOWS_EVIDENCE.json` بعد نجاح **الاختبارين**.

## القيود المقصودة
- لا تشغيل أجهزة حقيقية، ولا Pump، ولا Rule 4، ولا تحكم بالصوبة.
- لا دمج تلقائي مع `/api/v1/workflow/evaluate` أو `/api/v1/cycle`؛ كلاهما كما هو.
- لا Weather Suitability Scoring، ولا Crop Catalog للمحاصيل المصرية حتى هذه المرحلة.
- قواعد Rule 3 الزراعية تُرجع `insufficient_data` متى كانت الحدود غير مكتملة الاعتماد أو PPFD غير موجودة؛ هذا الوضع متوقع وصحيح.
- لا Disease Severity.
