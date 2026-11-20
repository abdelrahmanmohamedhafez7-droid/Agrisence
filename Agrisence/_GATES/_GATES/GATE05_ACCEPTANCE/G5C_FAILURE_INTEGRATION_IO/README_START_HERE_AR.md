# AgriSense — G5C Failure, Integration & Safety I/O

دي **أداة فحص Read-only**، مش Installer. بتنفذ اختبارات API وتشوف Input/Output بالكامل، وما بتعدلش كود أو أوزان أو DB المشروع.

## التشغيل — Windows PowerShell 5.1

حط `AgriSense_STEP07_GATE05_G5C_FAILURE_INTEGRATION_IO.zip` داخل:

`C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`

افتح PowerShell من فولدر `_GATES` نفسه (Shift+Right click ثم Open PowerShell window here).

### الأمر الأول

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE05_G5C_FAILURE_INTEGRATION_IO.zip' -DestinationPath '.\GATE05_ACCEPTANCE\G5C_FAILURE_INTEGRATION_IO' -ErrorAction Stop
```

### الأمر الثاني

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE05_ACCEPTANCE\G5C_FAILURE_INTEGRATION_IO\RUN_G5C_WINDOWS.ps1'
```

ماتعيدش التشغيل أو فك الضغط لو حصلت نتيجة وفولدر `OUTPUT` اتكوّن؛ ابعته زي ما هو، حتى لو `NEEDS_REVIEW`.

## النتائج المطلوب رفعها

من:

`_GATES\GATE05_ACCEPTANCE\G5C_FAILURE_INTEGRATION_IO\OUTPUT`

- `GATE05_G5C_WINDOWS_EVIDENCE.json`
- `AgriSense_Gate05_G5C_FULL_INPUT_OUTPUT.zip`
- ناتج PowerShell إن أمكن.

الـ ZIP الناتج فيه صفحة `G5C_VIEW_CASES.html` وملف عربي `G5C_REPORT_AR.md` وكل ملف `CASES/*_INPUT.json`, `*_OUTPUT.json`, `*_REVIEW.json`.

## شروط وعلامات

- متوقع `17/17 PASS` لاختبارات G5C، بشرط توافر نفس إصدار المشروع المقبول. بعض HTTP 422 و409 طبيعية لأنها حالات رفض متوقعة.
- الاختبار الكامل السابق متوقع `897 passed, 2 skipped`. أسباب الـ Skips ما زالت محتاجة مراجعة في Gate05.
- Weather في اختبارات G5C يتم Inject بشكل محدد ومش Live. Live Weather اتأكد في P1B.
- مراجعة G5B في الحالة 17 بتوثّق اختلاف الـ Trace بين حالة Legacy وScoped؛ **مش معناها إن الاختلاف اتصلح**.
- لا تشغيل أجهزة فعلية، ولا اعتماد زراعي أو ترخيص ري، ولا موافقة للانتقال Gate06/07 بعد هذا الاختبار.
