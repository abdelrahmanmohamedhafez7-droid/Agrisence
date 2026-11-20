# AgriSense — G5C HF01 Regression Scope Reconciliation

## ليه HF01؟

نتيجة G5C الأصلية: `17/17 PASS` لكن `NEEDS_REVIEW` لأن ملف `G5C_RUN_WINDOWS.py` استدعى `pytest tests` فقط، بينما P5 المرجعية شغّلت `pytest tests tests_disease`. الاختبارات الـ85 الناجحة والاختبار Skipped الإضافي من `tests_disease` لم يدخلوا في المجموع.

هذا تصحيح **أداة الفحص فقط**، وليس Patch للمشروع. لا تعدل G5C الأصلية ولا الـSource ولا الموديلات ولا قواعد البيانات.

## التشغيل على Windows PowerShell 5.1

1. ضع ملف `AgriSense_STEP07_GATE05_G5C_HF01_REGRESSION_RECONCILE.zip` داخل فولدر `_GATES` المعتاد.
2. افتح PowerShell داخل `_GATES` (وليس داخل مجلد ZIP).
3. نفّذ الأمرين بالتتابع:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE05_G5C_HF01_REGRESSION_RECONCILE.zip' -DestinationPath '.\GATE05_ACCEPTANCE\G5C_HF01_REGRESSION_RECONCILE' -ErrorAction Stop
```

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE05_ACCEPTANCE\G5C_HF01_REGRESSION_RECONCILE\RUN_G5C_HF01_WINDOWS.ps1'
```

## بعد التنفيذ

من فولدر `GATE05_ACCEPTANCE\G5C_HF01_REGRESSION_RECONCILE\OUTPUT` ارفع الملفات:

- `G5C_HF01_WINDOWS_EVIDENCE.json`
- `G5C_HF01_REPORT_AR.md`
- `G5C_HF01_MISSING_SUITE_LOG.txt`
- `G5C_HF01_FULL_REGRESSION_LOG.txt`

**لو ظهر NEEDS_REVIEW أو Error بعد تكوين OUTPUT: ممنوع إعادة التشغيل أو الفك في نفس المجلد.** ارفع النتائج كما هي.

## حدود القبول

متوقع `tests_disease: 85 passed, 1 skipped` والمجموع `897 passed, 2 skipped`. أي اختلاف هيظهر `NEEDS_REVIEW` بدل اعتماد كاذب. البرنامج لا يعيد G5C ولا موديلات الأمراض/المناخ ولا الطقس الحي، ولا يشغّل Hardware أو محاكي خارجي.

حتى مع PASS هنا: Gate05 لم تُغلق؛ G5D ومراجعة كل Inputs/Outputs وموافقة المستخدم لازمة قبل Gate06/07. اختلاف G5B Trace وTop-3 ما زال مفتوحًا.
