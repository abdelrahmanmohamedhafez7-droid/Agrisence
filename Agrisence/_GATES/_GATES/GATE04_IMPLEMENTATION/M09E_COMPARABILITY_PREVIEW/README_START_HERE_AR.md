# AgriSense Step07 — Gate04 M09E: Multi-Crop Comparability & Safe Ranking Gate (Preview)

**الحالة:** ملف تثبيت واختبارات — ليس قبول Windows قبل تشغيل المستخدم.

## ما الجديد؟

- إنشاء خدمة `services/crop_comparison_m09e.py` وواجهة تطوير محلية مغلقة افتراضيًا:
  `POST /api/v2/catalog/research/preplant-comparison-preview`.
- تستدعي M09D الموجودة لفحص التربة وRule2 للملفات النشطة فقط، ثم تبني **مصفوفة مقارنة مبدئية غير مرتبة** مع أسباب عدم إصدار ترتيب زراعي معتمد.
- يوجد Pure Function لترتيب عدد >= 2 محاصيل **فقط داخل Fixtures تجريبية معزولة** عندما تكون ملفات الاعتماد/طرق القياس والـ coverage متوافقة. **ليس** اعتمادًا لمحاصيل فعلية أو سببًا لتفعيل ranking في API.
- المحاصيل الثمانية البحثية ممنوعة من الترقية تلقائيًا. أي قيمة `planting_rank` أو `scientifically_validated_score` في المسار الحقيقي تظل `null`، والقائمة المعتمدة تظل فارغة.
- لا تعديل في `Rule1`, `Rule2`, `config/profiles_dynamic_draft.json` أو الموديلات أو الـ IoT أو الـ Weather Service أو الـ Simulation.

## خطوات PowerShell 5.1 — سطرين منفصلين

1. ضع ملف `AgriSense_STEP07_GATE04_M09E_COMPARABILITY_PATCH.zip` في فولدر `_GATES`، واقفل API Server قبل التثبيت.
2. افتح PowerShell **داخل** `STEP07_ACTIVE\_GATES`.
3. الصق الأمر الأول وحده واضغط Enter:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M09E_COMPARABILITY_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M09E_COMPARABILITY_PREVIEW' -ErrorAction Stop
```

4. بعد ظهور prompt جديد `PS ...\_GATES>` الصق الأمر الثاني وحده:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M09E_COMPARABILITY_PREVIEW\RUN_M09E_WINDOWS.ps1'
```

**لا تعِد تنفيذ الأمر الثاني إذا ظهر INSTALLED ثم فشلت الاختبارات**؛ أرسل الخطأ أولًا.

## Expected Windows acceptance (not yet verified)

- Dry-run, controlled installation with immutable preflight hashes, backup, full Windows regression, 2 preserved real climate-model smokes.
- المتوقع إذا استمر عدد الاختبارات السابق كما هو: `598 passed, 1 skipped`؛ الرقم ليس دليلًا مسبقًا على النجاح.
- Generated outputs:
  - `GATE04_M09E_WINDOWS_EVIDENCE.json`
  - `GATE04_M09E_REAL_MODELS_WINDOWS_EVIDENCE.json`
- ارفع الملفين ونتيجة PowerShell، ولا تشغّل rollback من نفسك.

## Engineering limitations

This is an **unranked preview**, not production crop recommendation. Independent agronomic review, regional/seasonal cultivar data, soil measurement methods, and a protected approved-profile lifecycle are required before activating >2 crops. FAO EcoCrop global ranges are research only; annual rainfall is not the same as a forecast. Physical actuation remains disabled.
