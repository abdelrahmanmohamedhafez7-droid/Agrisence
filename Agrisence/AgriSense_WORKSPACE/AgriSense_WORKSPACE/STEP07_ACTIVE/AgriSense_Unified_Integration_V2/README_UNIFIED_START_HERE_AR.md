# AgriSense — Unified Integration V2 (Technical Baseline)

**ابدأ من هنا**: `docs_unified/03_HANDOFF_WINDOWS_AR.md` للتثبيت؛ `docs_unified/01_INTEGRATION_REPORT_AR.md` للربط؛ `docs_unified/02_WORKFLOW_10_SCENARIOS_AR.md` للـWorkflow؛ `docs_unified/04_KNOWN_LIMITATIONS_AND_GATES_AR.md` للقيود.

- المرجع الأساسي Rules 1–4/Climate: Team V1.2.4 Patch01.
- أمراض الخيار والطماطم وRule5: Disease V1.5 + Draft v1.6 Management، مع Rollback.
- API واحدة: `python -m uvicorn api.app:app --host 127.0.0.1 --port 8000`.
- API workflow: `POST /api/v1/workflow/evaluate` (JSON) و`POST /api/v1/workflow/monitor` (multipart مع `request_json` و`file`).
- **درجة ملاءمة Open Field الأصلية غير جامعة للطقس**. فحص حراري نوعي جديد منفصل، وليس موافقة زراعة؛ راجع القيود.
- لا يوجد ESP32 حقيقي متصل، ولا علاج تلقائي، ولا اعتماد متخصص محلي، ولا إثبات تشغيل كل Backends على جهازك إلا بعد اختباره.
- تنبيه: **لا تفك ZIP فوق المشروع الحالي؛ اختبر على مجلد جديد أولًا**.

## المرحلة الثانية — API Consolidation (Verified)
- نقطة دخول واحدة `api.app:app`، وممر `main:app` لنفس التطبيق.
- تم الحفاظ على `/health` القديم وإضافة CORS اختياري محدود بـ`AGRISENSE_CORS_ORIGINS` لـFlutter Web.
- **324 passed** بعد إضافة 5 اختبارات API؛ راجع `docs_unified/09_STEP02_API_CHECKPOINT_AR.md`.
- API الإدارة لا تحتوي مصادقة؛ للتطوير استخدم `127.0.0.1` فقط.

## المرحلة الثالثة — Workflow Integration (Verified)
- توسيع اختبارات السيناريوهات العشرة والتحقق من انتقال البيانات وفصل المكونات؛ **354 passed**.
- أمثلة التشغيل موجودة في `examples/unified_10_workflow_requests.json` ونتائج كل سيناريو في `reports/STEP03_TEN_SCENARIO_RESULTS.json`.
- تشغيل مناخ الخيار والطماطم على 6 قراءات فعلية لبيئة المحاكاة نجح عبر Keras/Torch؛ TensorFlow/Windows لم يُختبرا بعد.
- راجع `docs_unified/10_STEP03_WORKFLOW_CHECKPOINT_AR.md` وقيود الاعتماد.

## المرحلة الرابعة — Disease Models & Rule 5 (Verified)
- **378 passed** بعد 24 اختبارًا جديدًا، مع اختبار طماطم Smoke حقيقي ورفض آمن للخيار عند نقص Ultralytics هنا.
- اختيار `disease_model_version` اختياري في `request_json` لمسار `/api/v1/workflow/monitor`؛ تبقى النسخة النشطة الافتراضية.
- الربط البيئي الناتج عن Rule 5 استشاري فقط ولا يشغّل Rule3/Rule4 أو أجهزة.
- أداة الاختبار المحلي: `python tools/smoke_test_unified_disease.py --crop tomato --environment greenhouse --image path/to/leaf.jpg`.
- راجع `docs_unified/11_STEP04_DISEASE_CHECKPOINT_AR.md` للتحقق والقيود.

## المرحلة الخامسة — Enhancements & Lifecycle (Technical Checkpoint)
- فحص وتخطيط تفعيل متزامن لنسخ قواعد الفريق 1–4 وRule5/Guidance وموديلات الأمراض؛ يمنع عدم تغطية فئات الموديل الجديدة، ويحتفظ بنسخ سجلات يمكن استعادتها.
- أوامر آمنة: `python -m services.unified_release status` و`python -m services.unified_release preflight --plan examples/unified_release_noop_plan.json`، و`python -m services.guidance_audit`.
- تفعيل مكونات متعددة يحتاج إيقاف API، موافقة صريحة، وRestart؛ **لا يشمل التبديل الذري لموديلات المناخ**.
- حماية حذف/تعطيل Crop Profiles النشطة، ومراجعة هيكل Guidance v1.6 لكل فئة مع إبقاء الاعتماد الزراعي والتسجيل المحلي معلقين.
- تقرير: `docs_unified/12_STEP05_LIFECYCLE_CHECKPOINT_AR.md`؛ دليل التشغيل: `docs_unified/13_UNIFIED_RELEASE_OPERATIONS_AR.md`.

## المرحلة السادسة — Windows Acceptance (Technical Only)
- نتيجة Windows الفعلية: **393 passed, 1 skipped, 1 warning, 0 failed** بعد FastAPI compatibility patch.
- نفذت Smoke حقيقية لخيار/طماطم، و2/2 دورة مناخ Live API، و10/10 سيناريوهات، وRule4 blocked threshold بلا تشغيل أجهزة.
- ابدأ بـ `docs_unified/14_STEP06_WINDOWS_ACCEPTANCE_AR.md` و`docs_unified/15_STEP06_REMAINING_QUALIFICATION_AR.md`.
- لا تزال هذه **Technical Integration Acceptance**، وليست اعتمادًا زراعيًا/نشرًا عامًا؛ راجع قائمة البوابات المفتوحة.
