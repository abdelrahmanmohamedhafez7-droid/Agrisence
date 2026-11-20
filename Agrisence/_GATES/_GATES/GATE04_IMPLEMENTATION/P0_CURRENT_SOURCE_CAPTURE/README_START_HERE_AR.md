# AgriSense Gate04 — P0 CURRENT SOURCE SNAPSHOT

الحزمة دي **مش Patch** ومش بتعدل أي ملف جوه مشروع Step07. هي بتجمع نسخة مراجعة صغيرة للـ Source والـ Config والـ Tests الحالية بعد M11C، وتتحقق من ملفات M11C/M11D Evidence وبصمات 10 ملفات أساسية.

## قبل التشغيل
- اقفل الـ API Server لو شغال (مش إلزامي للقراءة، لكن لتفادي أي تغييرات جارية).
- حط `AgriSense_STEP07_GATE04_P0_CURRENT_SOURCE_CAPTURE.zip` في `STEP07_ACTIVE\_GATES`.
- افتح Windows PowerShell من نفس المجلد.

## أمر 1
```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_P0_CURRENT_SOURCE_CAPTURE.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\P0_CURRENT_SOURCE_CAPTURE' -ErrorAction Stop
```

## أمر 2
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\P0_CURRENT_SOURCE_CAPTURE\RUN_P0_CAPTURE_WINDOWS.ps1'
```

في النهاية هيظهر `OUTPUT_ZIP:` ومساره داخل `P0_CURRENT_SOURCE_CAPTURE\OUTPUT`. ارفع **الـ ZIP ده فقط** في المحادثة. هتلاقي داخله `P0_AUDIT_MANIFEST.json` مع بصمات كل ملف في النسخة.

## حدود الأمان
- مفيش تثبيت، مفيش Rollback، مفيش تشغيل موديلات أو هاردوير أو Weather Network.
- مفيش تعديل على `AgriSense_Unified_Integration_V2` أو Step06 أو قواعد البيانات.
- بيتجاهل عمدًا `artifacts/`, `data/`, `datasets/`, `weights/`, `.venv/`, `.git/`, وأي `.env` أو مفاتيح خاصة وملفات قواعد البيانات.
- بيختار امتدادات نصية معروفة فقط، وبيتجاهل الملفات الكبيرة جدًا.
- **راجع محتويات ZIP قبل رفعها**: الاستبعاد التلقائي للأسرار لا يضمن إن مفيش Secrets مكتوبة جوه Source files نفسها.
- لو ظهر `M11C_PINNED_SOURCE_SHA: MISMATCH`، ارفع الـ ZIP مع نص الكونسول، لكن متشغلش Patch جديدة قبل المراجعة.
- ده فحص ملفات فقط ومش بديل عن Gate05 End-to-End Acceptance.
