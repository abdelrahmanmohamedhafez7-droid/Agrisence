# AgriSense — المرحلة الثانية: Unified Architecture & API

**التاريخ:** 2026-11-16  
**الحالة:** مكتملة تقنيًا في نسخة التطوير المعزولة، وتحتاج اختبار Windows المحلي قبل اعتماد تسليم الأجهزة.

## المرجعية
- المرجع Rules 1–4 وموديلات المناخ: **حزمة الفريق V1.2.4 Patch01**، بدون إعادة كتابة منطقها.
- المرجع أمراض الخيار والطماطم وRule 5: **AgriSense Disease V1.5**، وإرشادات v1.6 Draft القابلة للـRollback.
- نقطة الدخول الموحّدة: `python -m uvicorn api.app:app --host 127.0.0.1 --port 8000`، و`main:app` يعيد نفس كائن FastAPI.
- شغل المستخدم الأصلي على Windows لم يتغير أثناء إعداد هذه الحزمة.

## فحص المسارات
- **41** زوجًا فريدًا من HTTP Method + Route، بلا أي تكرار.
- **16** اختبار HTTP GET للروابط الأساسية رجّعوا جميعًا `200` باستخدام FastAPI TestClient.
- واجهات الفريق موجودة: `/api/v1/pre-planting/evaluate`, `/api/v1/readings`, `/api/v1/cycle`, `/api/v1/models/crops`, `/api/v1/iot/status`.
- واجهات الأمراض موجودة: `/api/v1/disease/predict`, `/api/v1/guidance/coverage`, `/api/v1/models`, `/api/v1/rules/5/evaluate`.
- واجهات الدمج: `/api/v1/workflow/evaluate`, `/api/v1/workflow/monitor`, `/api/v1/components`, `/api/v1/workflow/plan`, `/api/v1/workflow/dependencies`.

## تحسينات المرحلة الثانية (في نسخة معزولة فقط)
1. في `api/app.py` استعدنا مسار `/health` القديم، مع بيان أن نجاحه لا يعني جاهزية الموديلات أو الاعتماد العلمي. لا نعيد تركيب App قديم ثانٍ.
2. استعدنا خيار CORS الخاص بـFlutter Web على App الموحد عبر متغير `AGRISENSE_CORS_ORIGINS` بقائمة Origins صريحة. لا يوجد wildcard ولا `allow_credentials=True`.
3. أضفنا `tests/test_unified_api_phase2.py` بخمسة اختبارات: وحدة App، تميّز المسارات، رابط الصحة القديم، OpenAPI، واختبار CORS والرفض للأصل غير المسموح.

## الاختبارات
- الاختبارات المخصصة لمرحلة API + Workflow بعد التعديل: **25 passed**.
- الاختبارات الشاملة `python -m pytest -q tests tests_disease` من نسخة التطوير المعدلة: **324 passed, 0 failed** (319 القديمة + 5 جديدة).
- اختبارات فحص المسارات: **41 route/method unique pairs، 0 duplicates**.
- ستة عشر GET smoke في الواجهة: **16/16 HTTP 200**.
- تتضمن المجموعة اختبارات السيناريوهات العشرة والـIntegration والـRules وRule 5، لكن اختبار الـML الحقيقي على الجهاز النهائي له Gate منفصلة.

## قيود وحدود مهمة
- الـAPI حاليًا تعرض واجهات إدارة PUT/DELETE، **من دون نظام Authentication/Authorization مثبت**. شغّلها محليًا على `127.0.0.1` فقط، ولا تنشرها على LAN/Internet قبل إضافة تحكم في الوصول. تقييد CORS وحده ليس أمانًا أو مصادقة.
- التوافق السابق لـ`/api/v1/rules/{rule_number}/evaluate` **غير محفوظ لـRules 1–4** لأن الفريق غيّر معناها/مدخلاتها؛ الـRule 5 متاحة صراحة عبر `/api/v1/rules/5/evaluate`. يجب على Flutter تبنّي واجهات الفريق والـWorkflow الجديدة.
- ليس كل Model Backend موجودًا في بيئة الفحص الحالية (`tensorflow` و`ultralytics` غير مثبّتين)؛ نتائج 324 لا تمثل اختبار كل أوزان/Backends على جهاز Windows.
- CORS تُفعّل فقط إذا ضُبط متغير البيئة `AGRISENSE_CORS_ORIGINS` على عناوين Flutter Web الموثوقة؛ لا تفتح للكل.
- Hardware actuation ما زال مغلقًا، والإرشادات الزراعية غير معتمدة محليًا.
- الخطوة القادمة **المرحلة الثالثة: Workflow Integration**، لا نعتبر البيئة جاهزة للحقل في هذه المرحلة.

## المخرجات
- الحزمة الموحدة المحدثة: `AgriSense_Unified_Integration_V2_Step02_Verified.zip`.
- هذا التقرير: `AgriSense_Step02_Unified_Architecture_API_Checkpoint_AR.md`، ونسخته داخل `docs_unified/09_STEP02_API_CHECKPOINT_AR.md`.
- نقطة الانطلاق الأصلية للمرحلة الأولى تظل `AgriSense_Unified_Integration_V2_Verified.zip` بدون تعديل.
