# AgriSense Gate04 — M10D HF01 Cadence Test Repair

## سبب الفشل

بعد تثبيت M10D بنجاح، سجل Windows النتيجة `717 passed, 1 failed, 2 skipped`. الاختبار القديم `test_local_ack_cannot_authorize_new_snapshot` أضاف قراءة سابعة **بعد ثانية واحدة** من القراءة السادسة، وليس بعد خمس دقائق. الـ `ScopedReadingStore` يعيد تجميع نافذة القراءات ويصبح عدد القراءات الحالية 1، ولذلك رد Lifecycle API بـ `409 m10d_six_readings_required` كان صحيحًا وآمنًا؛ **الاختبار هو الذي افترض خطأً أنه سيظل لديه ست قراءات مكتملة**.

## HF01 يصلح إيه؟

- يعدل **اختبارًا واحدًا فقط**: `tests/test_gate04_lifecycle_m10d.py`.
- يقسم السيناريو إلى حالتين: (1) `buffer_restarted` ومعه `409` عند فقدان الست قراءات؛ (2) Snapshot بديلة مكتملة ومصطنعة داخل الاختبار، تؤدي إلى `snapshot_superseded` ولا تمنح تصريح ري.
- يحدّث `SHA256SUMS.txt`، ويأخذ Backup منفصلًا، ويتحقق من بصمات 34 ملفًا من Baseline M10D.
- **لا يغير**: ملفات الإنتاج، API، Rule1–Rule5، Models، Weather، Profile data، الـ History DB، محاكاة M10B/M10C، أو Hardware.
- لا يشغّل M10D Installer الأصلي مرة تانية ولا يمسح Evidence الفاشلة السابقة.

## تشغيل Windows — من نفس فولدر `_GATES`

أغلق أي API Server شغال. نزّل `AgriSense_STEP07_GATE04_M10D_HF01_TEST_CADENCE_PATCH.zip` وحطه داخل `STEP07_ACTIVE\_GATES`. افتح PowerShell داخل `_GATES`.

**سطر 1 — فك الحزمة، مرة واحدة فقط:**

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M10D_HF01_TEST_CADENCE_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M10D_HF01_TEST_CADENCE' -ErrorAction Stop
```

بعد رجوع `PS ...\_GATES>`:

**سطر 2 — إصلاح الاختبار والـ Regression والـ Smoke:**

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M10D_HF01_TEST_CADENCE\RUN_M10D_HF01_WINDOWS.ps1'
```

متوقع قرابة **719 passed, 2 skipped** (توقع فقط؛ القبول بعد نتيجة Windows الحقيقية). آخر خطوة بتعيد Smoke M10D الأصلي بالموديلات الحقيقية للخيار والطماطم، مع فحص حالة Lifecycle.

## ترفع إيه؟

من `GATE04_IMPLEMENTATION\M10D_HF01_TEST_CADENCE`:

- `GATE04_M10D_HF01_WINDOWS_EVIDENCE.json`
- `GATE04_M10D_HF01_REAL_MODELS_WINDOWS_EVIDENCE.json`

وارفع ناتج PowerShell إذا ظهر أي اختلاف. **إذا ظهر FAIL بعد `INSTALLED` توقف فورًا، لا تعيد تشغيل نفس الـ Runner.**

## اختبار الأمان والحدود

`M10D HF01` إصلاح الاختبار فقط. لا يستخدم أجهزة أو يرسل أوامر، ولا ينفذ Simulator حقيقيًا أو يخزن Lifecycle/Decision History. لا تشغّل `RUN_M10D_WINDOWS.ps1` القديم، ولا تعيد استخراج حزمة M10D الأساسية، ولا تشغّل التراجع دون مراجعة.
