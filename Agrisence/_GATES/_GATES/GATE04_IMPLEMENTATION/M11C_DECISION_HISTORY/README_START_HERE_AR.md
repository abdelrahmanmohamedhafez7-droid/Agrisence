# AgriSense Gate04 — M11C Advisory Decision History

**مهم:** دا استمرار آمن بعد **M11B المقبولة**، مش إعادة تثبيت لأي مرحلة سابقة.

## إيه اللي اتضاف؟

- `POST /api/v2/history/scoped/decisions/record` ينفذ M11A على نفس الـ Scope **مرة واحدة** ثم يحفظ ملخص الحالة.
- `POST /api/v2/history/scoped/decisions/record-with-image` ينفذ M11B (الصورة وRule5) **مرة واحدة** ثم يحفظ ملخص الحالة، من غير حفظ الصورة أو تشخيصها التفصيلي.
- `POST /api/v2/history/scoped/decisions/query` يعرض ملخصات نفس الـ Scope فقط.
- التخزين SQLite منفصل في فولدر M11C، اختياري ومحلي، ومش بيتعمل تلقائيًا وقت التثبيت أو أثناء استخدام الـ APIs القديمة.
- يرفض تكرار `event_id` بنتيجة مختلفة. ما فيش حفظ لقيم التربة أو إحداثيات الطقس أو الصور أو أسماء الأمراض/العلاج أو الـ ACK token أو أوامر تشغيل أجهزة.

**حدود القبول:** دي Decision History لنتائج *Software Advisory* فقط، مش إثبات field-validated farming advice. M11C لا تفعّل المحاصيل الجديدة ولا الـ Simulator الفعلي. اختبار ربط الصورة يستعمل Mock Predictor؛ اختبار أوزان Disease الحقيقية يظل مطلوبًا بصورة فعلية.

## خطوات Windows (PowerShell 5.1)

1. اقفل أي API Server شغال على Step07.
2. حط `AgriSense_STEP07_GATE04_M11C_DECISION_HISTORY_PATCH.zip` في `STEP07_ACTIVE\_GATES`.
3. افتح PowerShell **جوا** `_GATES`.
4. نفّذ الأمر الأول لوحده، واستنى رجوع PS prompt:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M11C_DECISION_HISTORY_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M11C_DECISION_HISTORY' -ErrorAction Stop
```

5. نفّذ الأمر الثاني **مرة واحدة فقط**:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M11C_DECISION_HISTORY\RUN_M11C_WINDOWS.ps1'
```

اختبار Windows المتوقّع عند اكتمال بيئة الـ Models/Registry: **855 passed، 2 skipped**. القبول النهائي بعد رؤية Evidence الحقيقية.

## أدلة القبول

- `GATE04_M11C_WINDOWS_EVIDENCE.json`
- `GATE04_M11C_REAL_MODELS_WINDOWS_EVIDENCE.json`

لو بعد التثبيت ظهر `FAIL` **متعيدش الـ Runner**؛ ابعت الناتج والـ Evidence اللي اتولدت.

## تشغيل الـ API الجديد (مش مطلوب للقبول الآن)

الحفظ في M11C **مقفول افتراضيًا**. استخدامه في تطوير محلي فقط يتطلب تفعيل الـ feature flags: `AGRISENSE_ENABLE_DEV_SCOPED_V2=1`, `AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE=1`, `AGRISENSE_ENABLE_M11C_DECISION_HISTORY=1`, وللمسار بالصورة `AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE=1`، بالإضافة إلى `AGRISENSE_M11C_DB_PATH` يشير لمسار كامل إلى `decision_history_m11c.sqlite3` **داخل نفس فولدر M11C_DECISION_HISTORY**. لا تستخدمه على Server عام؛ مفيش Authentication إنتاجية للواجهة دي.

المشروع الأصلي وStep06 محفوظين؛ الحزمة تغير `api/app.py` وتضيف 3 ملفات جديدة فقط. لا تضيف DB أثناء التثبيت.
