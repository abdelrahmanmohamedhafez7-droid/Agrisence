# تقرير الاختبارات — AgriSense AI V1.2.3 FINAL + Rule 1/2

## ملخص الاختبارات

- اختبارات ما قبل التعديل على النسخة الأصلية: **107 passed**.
- بعد إضافة Rule 1 وRule 2 ومسار Pre-planting والتوسعة الديناميكية: **120 passed** في التشغيل الأخير.
- `python -m compileall -q api rules services data_collection models`: نجح.
- `tools/smoke_test_api.py`: نجح مع `KERAS_BACKEND=torch` (Health، استقبال 6 قراءات، دورة التنبؤ، تشخيص المدخلات، وسلامة عدم تشغيل المشغلات).
- `tools/smoke_test_dual_crop.py`: نجح مع `KERAS_BACKEND=torch` للطماطم والخيار عبر FastAPI.
- تم اختبار FastAPI TestClient لمسار ما قبل الزراعة في `open_field` و`greenhouse`، والتأكد أنه لا يحتاج ML buffer ولا ينفذ أوامر تشغيل.
- تم اختبار تحويل سجلات ZTS-3002، signed temperature، النطاقات، الطابع الزمني، stale readings، والتحذير الخاص بقيم NPK المشتقة من EC.
- تم اختبار أن Rule 2 لا يخمن طريقة قياس pH/EC أو وسط الزراعة ولا يمنح نتيجة عند غياب القياسات/المراجع المنطبقة.
- تم اختبار إدخال قراءات الصوبة إلى Rule 2 عند توفير stage وperiod صريحين.
- تم اختبار تمرير نتيجة Rule 1 إلى Rule 3 في مسار مراقبة الصوبة القائم.
- تم اختبار الإضافة/التعديل/الحذف الآمن لمصادر الحساسات وربط موديلات المحاصيل في ملفات إعدادات مؤقتة، مع رفض الإعدادات غير الصحيحة وعدم إفساد الملف الأصلي.
- اختبارات API القديمة، ML contract، Rule 3/4، persistence، light conversion، وcrop routing ظلت ناجحة ضمن مجموعة الاختبارات الكاملة.

## فحص Preflight

تم تشغيل `python tools/preflight.py` بعد تحديث SHA256 manifest. فحوص عقد الموديل، Scalers، CatBoost، بنية GRU، استدلال GRU باستخدام Keras/Torch fallback، موديل الخيار، سجل المحاصيل، وSchema ملفات المحاصيل نجحت.

تحذيرات البيئة الحالية التي يجب عدم إخفائها:

1. NumPy المثبت في بيئة التحقق `2.3.5` بينما نسخة البناء المثبتة في `requirements.txt` هي `2.1.3`.
2. TensorFlow غير مثبت في بيئة التحقق؛ تم تشغيل GRU عبر Keras/Torch fallback، وهذا ليس إثبات تكافؤ Runtime مع TensorFlow. يجب تثبيت متطلبات المشروع ثم إعادة فحص TensorFlow في بيئة التشغيل النهائية.
3. ملفات المحاصيل الحالية ما زالت `provisional_unverified` / `legacy_migrated_unverified`؛ نجاح الاختبارات البرمجية لا يعني اعتماداً زراعياً.

## حدود لم يتم الادعاء بحلها

- ملفا المحاصيل الحاليان: الطماطم والخيار فقط. يلزم إدخال متطلبات موثقة لكل محصول وبيئة ووسط وطريقة قياس قبل قرارات زراعية أقوى.
- لا توجد معادلة NPK مصرية معايرة للحساس. سجلات NPK الافتراضية قد تكون مشتقة من EC؛ لذلك تظهر كقيم إرشادية منخفضة الثقة ولا تدخل في حساب جرعات سماد.
- EC المباشر من الحساس ليس تلقائياً ECe saturated paste؛ Rule 2 يرفض المقارنة عند عدم تطابق الطريقة.
- مزود الطقس الخارجي غير مسجل/مفعل افتراضياً. البيانات التي يرسلها المستخدم تظهر كسياق ولا يتم اختلاق توقعات.
- ESP32 والمضخات والنوافذ والحساسات الفعلية غير متصلة. كل المسارات تظل توصيات فقط و`actuation_enabled=false`.
- فحص preflight في بيئة Python 3.13.5 لا يغني عن فحص بيئة التسليم المستهدفة مع TensorFlow ونسخ الحزم المثبتة من requirements.txt.

## الملفات الجديدة

- `rules/rule1_soil_analysis.py`
- `rules/rule2_crop_suitability.py`
- `services/preplanting_service.py`
- `PREPLANTING_WORKFLOW_AR.md`
- `tests/test_rule1_rule2_preplanting.py`
- `tests/test_dynamic_registry_crud.py`

## ملفات تم تعديلها

- `api/app.py`
- `rules/backend_adapter.py`
- `data_collection/sensors_manager.py`
- `models/crop_model_router.py`
- `API_GUIDE_AR.md`
- `TEST_REPORT_AR.md`
- `SHA256SUMS.txt`
