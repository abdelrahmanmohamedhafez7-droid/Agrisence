# AgriSense Step07 — Gate04 M10A Scoped Snapshot History

## بعد قبول M09E: 598 passed, 1 skipped + cucumber/tomato real-model smoke PASS

### ما الذي تضيفه M10A؟

سجل SQLite **حقيقي لكنه مقيّد للاختبار المحلي** لحفظ Checkpoints لآخر ست قراءات تم قبولها ضمن `farm_id + plot_id + crop_id + device_id + session_id`. السجل يحفظ التوقيتات، رقم `sequence`، وبصمة SHA-256 للنافذة، وليس قيم الحساسات الخام، أو صور الأوراق، أو مخرجات AI، أو تفاصيل الري/أوامر تشغيل.

- `POST /api/v2/history/scoped/checkpoint`: يحفظ بصمة نافذة قراءات حالية اكتملت فعلًا في ScopedReadingStore، ويمنع التكرار أو تغيير نفس sequence.
- `POST /api/v2/history/scoped/query`: يسترجع Checkpoints لنفس الـScope بالضبط، الأحدث أولًا؛ الحد الأقصى 100 صف لكل استعلام.
- مفعل **فقط** عند وضع `AGRISENSE_ENABLE_DEV_SCOPED_V2=1` و`AGRISENSE_ENABLE_M10A_SCOPED_HISTORY=1`؛ ويُستخدم من `127.0.0.1` أو `::1`/TestClient فقط.
- يجب تحديد `AGRISENSE_M10A_HISTORY_DB` كمسار كامل للملف `scoped_history_m10a.sqlite3` داخل فولدر M10A المستخرج. لا تنشئ الحزمة قاعدة بيانات تلقائيًا؛ تُنشأ عند أول Checkpoint ناجح.
- أصل بيانات المستشعرات الحالي مؤقت in-memory، لكن Checkpoint metadata بعد حفظه يدوم في SQLite. لا توجد كتابة تلقائية من مسار ingest الحالي. حظر عدد الصفوف: 128 لكل scope و10000 إجماليًا.
- **هذا لا يحقق حتى الآن History/Lifecycle الإنتاجي ولا تفويض مستخدمين**. ولا يقوم بالتصنيف، ولا يُرسل أوامر Hardware أو Simulation. لا يمس قاعدة بيانات الري القديمة ولا Rule2 أو بيانات المحاصيل أو أوزان الموديلات.

## تعليمات بسيطة — PowerShell 5.1

1. اقفل أي API Server شغال على المشروع.
2. حمّل `AgriSense_STEP07_GATE04_M10A_SCOPED_HISTORY_PATCH.zip` وحطه في فولدر `STEP07_ACTIVE\_GATES` (جنب ZIPs القديمة). **لا تمسح الفولدرات القديمة**.
3. افتح PowerShell من داخل `_GATES`، وانسخ **السطر الواحد**:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M10A_SCOPED_HISTORY_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M10A_SCOPED_HISTORY' -ErrorAction Stop
```

4. بعد رجوع `PS ...\_GATES>`، انسخ **السطر الواحد الثاني**:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M10A_SCOPED_HISTORY\RUN_M10A_WINDOWS.ps1'
```

الأمر الثاني سيشغل Dry-run ثم Install مع Backup ثم Windows regression كاملة ثم smoke للموديلات الحقيقية من خلال سلسلة الاختبارات المقبولة، وأخيرًا smoke منفصل لتخزين الـHistory على مسار مؤقت خارج مشروعك. إذا ظهر FAIL **لا تشغّل نفس المثبت مرة ثانية**؛ احفظ ناتج PowerShell وابعت ملفات Evidence.

### ما هو المتوقع؟

إذا تطابقت نسخة Windows مع Baseline M09E المقبولة، المتوقع **622 passed, 1 skipped** تقريبًا؛ ولو Windows غير قادرة على إنشاء symlink للاختبار فممكن يزيد عدد skipped، بدون تغيير نجاح الميزات الأساسية. التحذير القديم Starlette/httpx ممكن يظهر. القبول النهائي فقط بملفات Windows.

ارفع من داخل `M10A_SCOPED_HISTORY`:
- `GATE04_M10A_WINDOWS_EVIDENCE.json`
- `GATE04_M10A_REAL_MODELS_WINDOWS_EVIDENCE.json`

## للمطور بعد القبول (ليس مطلوبًا الآن)

يجب تفعيل الميزتين على سيرفر تطوير محلي فقط، ثم تحديد مسار قاعدة البيانات داخل مجلد M10A، مثل:

```powershell
$env:AGRISENSE_ENABLE_DEV_SCOPED_V2='1'
$env:AGRISENSE_ENABLE_M10A_SCOPED_HISTORY='1'
$env:AGRISENSE_M10A_HISTORY_DB=Join-Path (Get-Location) 'GATE04_IMPLEMENTATION\M10A_SCOPED_HISTORY\scoped_history_m10a.sqlite3'
```

السطر الأخير يفترض أن PowerShell داخل `_GATES`. لا تضبط هذه الإعدادات على سيرفر عام؛ هذه الواجهات ليس لديها Auth حقيقي. يتم إعطاء الـScope كاملاً في JSON مثل `{"scope":{"farm_id":"farm1","plot_id":"plot1","crop_id":"cucumber","device_id":"dev1","session_id":"run1"}}`. قبل `checkpoint` لازم ترسل ست قراءات صحيحة لنفس الـScope من `/api/v2/readings/scoped`؛ وإلا ترجع 409 ولا تنشأ قاعدة بيانات.

## السلامة والاسترجاع

المثبت يتحقق من Evidence M09E والبصمات ويحمي ملفات Rule1/Rule2 والموديلات والـIoT. يعمل نسخة احتياطية مستقلة `BACKUP_BEFORE_M10A_..._UTC` داخل نفس فولدر M10A. سكريبت rollback منفصل **لا يتم تشغيله تلقائيًا**؛ بعد التثبيت، إذا فشل Windows Regression توقف وارسل الخطأ أولًا بدل إعادة التثبيت أو الاسترجاع بشكل عشوائي.
