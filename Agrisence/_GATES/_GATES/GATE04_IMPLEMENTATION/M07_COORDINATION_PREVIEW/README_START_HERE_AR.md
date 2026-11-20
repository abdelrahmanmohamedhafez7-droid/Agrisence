# AgriSense Gate04 — M07 Scoped Rule 3 + Rule 4 Coordination Preview

## الحالة

حزمة **تنفيذ جديد محدود Read-only** تُطبَّق فقط بعد ثبوت قبول M06 واختبار الموديلين الحقيقيين على Windows. جميع الملفات البرمجية الجديدة أو المعدلة داخل `STEP07_ACTIVE` فقط؛ حزمة Step06 المعتمدة لا تتغير.

## ما الجديد؟

- واجهة مستقلة `POST /api/v2/readings/scoped/coordination-preview`.
- تستخدم نفس الست قراءات المعزولة لتنبؤ المناخ ثم مراجعة Rule 3، من دون خلط الأراضي والصوب والجلسات.
- يمكن طلب **تقييم Rule 4 اختياري** ببيانات رطوبة وخزان *افتراضية مستقلة صراحةً* موسومة `source=simulation` وscope مطابق تمامًا لنفس الصوبة. لا يتم خلط قراءات المناخ بمستشعرات التربة أو اختلاق مستوى الخزان.
- عند عدم طلب الري، تظهر Rule 4 بحالة `not_requested`. وعند طلبها مع حدود الري الحالية غير الموثقة، تتوقف بحالة `blocked_unverified_threshold`، وتظل `pump_on=false` داخليًا ولا توجد أي أوامر تشغيل في الاستجابة.
- `decision_summary` توضح Rule 3 وRule 4 والبيانات الناقصة؛ **كشف التعارضات الزراعية الكامل غير مُنفذ**، والنتيجة لا تعطي تصريح تشغيل أجهزة.
- قواعد Rule 3 وRule 4 الحالية لا تتغير. الواجهة الجديدة مقفولة افتراضيًا ومتاحة لتجارب loopback المحلية فقط؛ لا يوجد Authentication، لذا لا يتم تعريضها للشبكة.
- لا تؤثر على `api/v1`, ولا تخزّن حالة الري، ولا ترسل طلبات للمحاكي أو ESP32.

## حدود هذه النسخة

- Rule 4 تتلقى بيانات محاكاة يُدخلها المستدعي، ولم تُربط بعد بـSensor Registry أو IoT Telemetry حقيقية.
- الملفات الزراعية الخاصة بالري ما زالت Provisional؛ لا يجوز اختلاق أو تغيير `verified=true` لتجاوزها.
- لا يوجد Crop Catalog جديد، ولا Weather Suitability Scoring، ولا دمج كامل مع Workflow v1.
- Disease Severity خارج النطاق.

## محتويات الحزمة

- `GATE04_M07_INSTALL.py`: Dry-run، فحص Evidence M06، مقارنة بصمات المصدر، Backup، Install ذري لكل ملف مع Rollback عند الخطأ.
- `GATE04_M07_VERIFY_WINDOWS.py`: فحص بصمات الملفات ثم Regression كاملة.
- `GATE04_M07_SMOKE_REAL_MODELS.py`: اختبار مسار جديد مع موديلات المناخ الحقيقية للطماطم والخيار، بقراءات افتراضية فقط.
- `payload/`: ملفان جديدان وملف واحد معدل، و`PREVIOUS_M06_SHA256.json` و`PAYLOAD_SHA256.json` لضمان تطابق الحالة.

## حفظ الحزمة وتشغيلها

1. احفظ `AgriSense_STEP07_GATE04_M07_COORDINATION_PATCH.zip` في `Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`.
2. افتح PowerShell **من فولدر `_GATES` نفسه** بكتابة `powershell` في شريط عنوان File Explorer.
3. فكها إلى `_GATES\GATE04_IMPLEMENTATION\M07_COORDINATION_PREVIEW` باستخدام أوامر الرسالة المصاحبة.
4. شغّل Dry-run ثم Installer، وبعد نجاح التثبيت شغّل Regression وReal Models Smoke.
5. ارفع ملفي Evidence الناتجين. عند أي خطأ، توقف ولا تعيد تشغيل Installer قبل مراجعة الحالة.
