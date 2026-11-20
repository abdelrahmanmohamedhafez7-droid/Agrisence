# AgriSense — Gate05 G5A: العشر حالات Input/Output

دي حزمة **Read-only**، مش Installer. مش محتاجة أي صور أو موديلات إضافية لأن الاختبارات بتشتغل على ملفات Windows المثبتة عندك بالفعل.

## خطوات التنفيذ — من فولدر `_GATES` المعتاد

1. انسخ `AgriSense_STEP07_GATE05_G5A_10_CASE_IO_CAPTURE.zip` إلى:
   `C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`
2. افتح PowerShell من داخل `_GATES` (اضغط في شريط المسار، واكتب `powershell` ثم Enter).
3. نفّذ الأمر الأول فقط، وبعد عودة `PS ...\_GATES>` نفّذ الثاني:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE05_G5A_10_CASE_IO_CAPTURE.zip' -DestinationPath '.\GATE05_ACCEPTANCE\G5A_10_CASE_INPUT_OUTPUT' -ErrorAction Stop
```

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE05_ACCEPTANCE\G5A_10_CASE_INPUT_OUTPUT\RUN_G5A_WINDOWS.ps1'
```

## النواتج المطلوب رفعها

المجلد:
`_GATES\GATE05_ACCEPTANCE\G5A_10_CASE_INPUT_OUTPUT\OUTPUT`

- **ارفع:** `AgriSense_Gate05_G5A_TEN_CASES_INPUT_OUTPUT.zip` — فيه Input وOutput كاملين لكل حالة وتقرير عربي وصفحة HTML لعرض النتائج.
- `GATE05_G5A_WINDOWS_EVIDENCE.json` — ملف قبول/فشل الفحص، ارفعه أيضًا.
- ابعت ناتج PowerShell.

افتح `G5A_VIEW_CASES.html` الموجود *داخل ZIP الناتجة* بعد فكها في أي مكان خارج المشروع علشان تشوف الحالات بالتفصيل، وتفتح كل Input وOutput كاملين.

**لو ظهر Fail:** متعيدش تشغيل الـRunner ومتستخدمش `-Force`، وابعت الـEvidence والـLog.

## تنبيه عن حدود الاختبار

- الطقس في G5A عبارة عن Fixture ثابتة لا تتصل بـOpen-Meteo. الاتصال الحي مثبت سابقًا في P1B.
- الصور الحقيقية وClimate Models وRule3/Rule4 ستظهر في نتائج G5B، وليس في G5A.
- بيانات الحساسات من أمثلة محاكاة، ولا توجد أي توصية زراعية ميدانية معتمدة أو أجهزة فعلية.
- نجاح G5A لا يعني إغلاق Gate05، ولا يسمح بالدخول إلى Gate06 أو Gate07 حتى نستعرض النتائج كلها وتوافق عليها.
