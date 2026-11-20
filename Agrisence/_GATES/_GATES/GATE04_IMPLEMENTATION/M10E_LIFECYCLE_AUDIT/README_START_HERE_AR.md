# AgriSense STEP07 Gate04 — M10E (No-op Lifecycle Audit)

## النتيجة المطلوبة

تسجيل اختياري **لأثر دورة No-op فقط** في SQLite منفصلة، بشرط مطابقة Snapshot (ست قراءات، نفس نطاق الخمسة معرفات) مع checkpoint محفوظة سابقاً من M10A ومع projection حية آمنة من M10D.

**ليس Decision History زراعية نهائية، ولا تنفيذ ري أو Simulator حقيقي.** لا يتم حفظ حساس خام أو صورة أو receipt_token، ولا يصدر موافقة ري. M10A DB الأصلية لا يجري تعديلها أثناء التثبيت. وكل endpoints الجديدة default OFF وloopback فقط.

## 1. قبل البدء

- احتفظ بجميع مجلدات GATE04 القديمة والـ Backups، ولا تعِد تشغيل أي Installer سابق.
- اقفل API server إن وجد.
- ضع `AgriSense_STEP07_GATE04_M10E_LIFECYCLE_AUDIT_PATCH.zip` داخل `STEP07_ACTIVE\_GATES`.
- افتح File Explorer في `_GATES`، ثم اكتب `powershell` في شريط العنوان واضغط Enter.

## 2. شغل سطرين فقط، كل سطر لوحده

أمر فك الضغط:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M10E_LIFECYCLE_AUDIT_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M10E_LIFECYCLE_AUDIT' -ErrorAction Stop
```

بعد رجوع `PS ...\_GATES>`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M10E_LIFECYCLE_AUDIT\RUN_M10E_WINDOWS.ps1'
```

الفحص الأول Dry-run ثم Installer مع Backup ثم Full Windows pytest ثم Smoke تستعمل SQLite **مؤقتة خارج المشروع**. لو ظهر FAIL بعد INSTALLED **لا تعيد Installer**. 

## 3. ارفع هذين الملفين

`GATE04_M10E_WINDOWS_EVIDENCE.json`

`GATE04_M10E_REAL_MODELS_WINDOWS_EVIDENCE.json`

من فولدر `GATE04_IMPLEMENTATION\M10E_LIFECYCLE_AUDIT`، وأرفق stdout من PowerShell.

## 4. حدود واجهة التطوير (للمطور فقط، لا تشغّلها الآن)

- Route 1: `POST /api/v2/history/scoped/lifecycle/checkpoint` مع body `{ "scope": {farm_id, plot_id, crop_id, device_id, session_id}, "event_id": "..." }`.
- Route 2: `POST /api/v2/history/scoped/lifecycle/query` مع نفس scope و`limit` (1–100).
- تتطلب `AGRISENSE_ENABLE_DEV_SCOPED_V2=1` و `AGRISENSE_ENABLE_M10A_SCOPED_HISTORY=1` و `AGRISENSE_ENABLE_M10B_SIM_ACK=1` و `AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE=1` و `AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW=1` و `AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT=1`.
- تتطلب مسار M10A السابق `AGRISENSE_M10A_HISTORY_DB` ومسار M10E الجديد `AGRISENSE_M10E_AUDIT_DB` داخل كيت M10E بالاسم `lifecycle_audit_m10e.sqlite3` بالضبط.
- يتم تسجيل `awaiting_noop_ack` أو `noop_observed` أو `noop_rejected` أو `snapshot_superseded` **بعد** مطابقة M10A checkpoint. لا يتم تسجيل `no_event_or_expired` كدليل تنفيذ.
- ليست مجهزة بعد لتخزين نتائج المحرك الزراعي أو اعتماد تفعيل أي من المحاصيل الثمانية.

## 5. أمان والتراجع

Installer يفحص 34 SHA256 من M10D HF01، وعرض اختبارات Windows والـ Smoke المقبولة، قبل تغيير `api/app.py` وإنشاء 3 ملفات. يحفظ نسخة من `api/app.py` و`SHA256SUMS.txt`. يوجد `GATE04_M10E_ROLLBACK.py` للتراجع اليدوي بعد مراجعة الفشل فقط؛ **لا تشغّله تلقائيًا**. قاعدة M10E الجديدة لا تُنشأ وقت التثبيت ولا يتم حذفها أثناء التراجع.
