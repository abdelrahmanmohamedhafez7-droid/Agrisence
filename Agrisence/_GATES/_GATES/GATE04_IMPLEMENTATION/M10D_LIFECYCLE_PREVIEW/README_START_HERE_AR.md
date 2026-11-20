# AgriSense Gate04 — M10D Scoped Lifecycle Projection Preview

## الهدف

M10D يضيف عرضًا **Read-only** لحالة الـ snapshot الحالية وحدث الـ M10B no-op ACK المرتبط بها. الحالات الممكنة:

- `no_event_or_expired`: لا يوجد حدث مرئي في الـ ACK Registry أو انتهت صلاحيته.
- `awaiting_noop_ack`: الحدث موجود لكن لم يُقر بنجاح أو رفض.
- `noop_observed`: تم تأكيد no-op فقط لنفس الـ snapshot.
- `noop_rejected`: تم رفض no-op.
- `snapshot_superseded`: ACK قديمة مرتبطة بقراءات سابقة، ولا تساوي موافقة على القراءات الجديدة.

**تنبيه:** هذا ليس محرك Lifecycle إنتاجيًا ولا Decision History دائمة. لا يقرأ سجل M10A ولا يخزن تغييرات أو يحسب قرارات زراعة، ولا يتصل بمكونات الري أو Simulator خارجية. ACK من M10C مجرد Fixture.

## أين تضع الحزمة؟

ضع `AgriSense_STEP07_GATE04_M10D_LIFECYCLE_PREVIEW_PATCH.zip` في:
`STEP07_ACTIVE\_GATES`

افتح PowerShell داخل `_GATES` بعد إغلاق أي API Server شغال، ثم نفذ كل **سطر منفصلًا**:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M10D_LIFECYCLE_PREVIEW_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M10D_LIFECYCLE_PREVIEW' -ErrorAction Stop
```

انتظر ظهور الـ prompt الجديد `PS ...\_GATES>`، ثم:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M10D_LIFECYCLE_PREVIEW\RUN_M10D_WINDOWS.ps1'
```

## ما الذي يحدث؟

1. فحص Read-only للـ SHA256 الخاص بـ M10C وملفي قبوله على Windows.
2. تثبيت مرة واحدة بعد Backup داخل الحزمة، مع تحديث `SHA256SUMS.txt`.
3. تشغيل `pytest -q -p no:cacheprovider tests tests_disease` على بيئة Python Step06.
4. إعادة تنفيذ سلسلة Smoke الحقيقية السابقة ثم فحص حالة no-op والـ stale snapshot.

**مهم:** لو ظهرت `INSTALLED` وبعدها فشل اختبار، ممنوع تكرار الـ Runner أو استعادة النسخة القديمة تلقائيًا. ابعت الخطأ لتحديد الإجراء الآمن.

## الملفات المطلوبة بعد الاختبار

من فولدر `GATE04_IMPLEMENTATION\M10D_LIFECYCLE_PREVIEW`:

- `GATE04_M10D_WINDOWS_EVIDENCE.json`
- `GATE04_M10D_REAL_MODELS_WINDOWS_EVIDENCE.json`

يمكن إرفاق سجل PowerShell أيضًا.

## الملفات المعدّلة في المشروع

- `api/app.py` — تسجيل Router جديدة فقط.
- `api/scoped_lifecycle_m10d.py` — جديدة، Opt-in + Loopback.
- `services/lifecycle_projection_m10d.py` — جديدة، Pure read-only.
- `tests/test_gate04_lifecycle_m10d.py` — جديدة.
- `SHA256SUMS.txt` — تحديث بصمات التغييرات.

**غير معدّل:** Rule1–Rule5 الأصلية، Profiles، Weather، Models، M10A DB، M10B/M10C ACK services، الـ Hardware Adapter.

## القيود الأمنية

الـ route: `POST /api/v2/lifecycle/scoped/preview` وبشكل افتراضي معطّلة. لا يمكن تفعيلها إلا محليًا بمتغيرات البيئة الأربع:
`AGRISENSE_ENABLE_DEV_SCOPED_V2=1`, `AGRISENSE_ENABLE_M10B_SIM_ACK=1`, `AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE=1`, `AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW=1`.

الحالة المعروضة مؤقتة، ولا تُعد إثباتًا لإنجاز Simulator حقيقي، ولا تضمن إجراء زراعي أو ري. لا تضع الـ API على شبكة عامة.

## التراجع

`GATE04_M10D_ROLLBACK.py` متاح للتراجع **الصريح فقط** بعد مراجعة حالة المشروع، وليس خطوة ضمن تنفيذ M10D الطبيعي.
