# نتائج الاختبارات — 2026-11-16

| التشغيل | النتيجة | التفسير |
|---|---|---|
| اختبارات فريق المناخ قبل الدمج | **191 passed** | baseline للفريق في بيئة التطوير |
| اختبارات الفريق + الأمراض قبل Graph/Guidance | **277 passed** | مكونات الموردين معًا |
| اختبارات تكامل الـWorkflow والـLifecycle | **305 passed** | يغطي السيناريوهات العشرة، Rule 5، نسخ قواعد الفريق |
| إضافة فحص الطقس الخارجي الأدبي | **313 passed** | 8 اختبارات إضافية |
| اختبار نموذج طماطم الأمراض | **technical_smoke_passed** | لا يعني دقة علمية |
| Rule 5 v1.6 Preflight | **technical_preflight_passed** | 16 فئة؛ لا اعتماد متخصص |
| قواعد الفريق 1–4 Preflight | **4 technical_preflight_passed** | عينات دخيلة ولا Actuator |
| مناخ طماطم وخيار، Backend بديل | **2 HTTP 200** | KERAS_BACKEND=torch؛ TensorFlow لم يُختبر هنا |
| Ultralytics cucumber real image | **غير متاح بهذه البيئة** | إعادة تشغيل على Windows CUDA بعد التسليم |
| Device actuation | **لم يُختبر** | عمدًا معطل؛ hardware غير متصل |

الأمر النهائي المعتمد للاختبارات البرمجية: `python -m pytest -q tests tests_disease`.
ملف `SHA256SUMS.txt` يخص ملفات الإصدار المدمج؛ `UPSTREAM_TEAM_SHA256SUMS_ORIGINAL.txt` يحتفظ ببصمات الفريق الأصلية، ولا يجوز الخلط بينهما.

| حراسة تعطيل/حذف موديل مناخ مرتبط بمحصول نشط | **317 passed (intermediate suite)** | 4 اختبارات إضافية؛ API يمنع كسر الـWorkflow |

| ترتيب مرشحي الأرض المفتوحة باستخدام تقييم التربة + التحذيرات الحرارية | **319 passed (total suite)** | فرز استشاري جزئي فقط؛ لا درجة طقس كاملة ولا تصريح زراعة |

| مرحلة الأمراض Step04 | **378 passed (total), 24 new tests** | رفع صورة/Route/Rule5/abstention وحفظ عقود API؛ خيارات المناخ المشتركة Stub داخل اختبار التجميع |
