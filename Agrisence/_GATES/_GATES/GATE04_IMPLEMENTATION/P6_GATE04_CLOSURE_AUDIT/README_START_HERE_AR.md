# P6 — Gate04 Formal Closure Audit (Read-only)

أداة مراجعة الإغلاق، **مش Installer** ومفيش أي Patch بتتثبت. بتراجع بصمات 292 ملفًا في مشروع Step07 الفعلي، وتقرأ Evidence الرسمية من مجلد `_GATES`, وتصدر تقريرًا دقيقًا؛ لا تعدّل مشروع Step07 أو بياناته أو أوزان الموديلات ولا تعيد الاتصال بالطقس.

## خطوات Windows PowerShell 5.1 — أمرين فقط

1) نزّل `AgriSense_STEP07_GATE04_P6_FORMAL_CLOSURE_AUDIT.zip` وحطه في `STEP07_ACTIVE\_GATES` وافتح PowerShell داخل `_GATES`.

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_P6_FORMAL_CLOSURE_AUDIT.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\P6_GATE04_CLOSURE_AUDIT' -ErrorAction Stop
```

2) بعد رجوع `PS ...\_GATES>` شغّل:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\P6_GATE04_CLOSURE_AUDIT\RUN_P6_WINDOWS.ps1'
```

## المخرجات

داخل فولدر `P6_GATE04_CLOSURE_AUDIT`:

- `GATE04_P6_CLOSURE_WINDOWS_EVIDENCE.json`
- `GATE04_P6_CLOSURE_REPORT_AR.md`

ارفع الملفين مع ناتج PowerShell. ما تعيدش التشغيل لو حصل Blocked؛ ابعت الخطأ.

## حدود قرار الإغلاق

النتيجة المتوقعة في الحالة الحالية هي `PASS_WITH_DECLARED_LIMITATIONS` وليست `FULL_GATE04_COMPLETE`. تكامل Weather/Decision/Component lifecycle مؤكد في النطاق المختبر، لكن المحاصيل الإضافية لا تزال Research Screening فقط، والـ Simulator الخارجي والـAgronomic Calibration غير معتمدين. تقدر تبدأ Gate05 **بحدود النطاق المُختبر** مع بقاء التبعيات معلنة، مش باعتبارها مكتملة.

ملاحظة: P6 لا تُعيد اختبارات الـ897 ولا الـProvider live؛ هي مراجعة أدلة قبولها السابقة مع إعادة SHA256 على الكود الحالي. لو عايزين Gate05 Full E2E بنعملها كتجربة منفصلة.
