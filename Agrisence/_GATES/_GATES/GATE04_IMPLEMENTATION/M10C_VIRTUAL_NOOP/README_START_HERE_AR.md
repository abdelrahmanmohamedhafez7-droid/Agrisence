# AgriSense — Gate04 M10C Local Virtual No-op Fixture

## ما الذي تُنفّذه المرحلة؟

- `POST /api/v2/simulation/scoped/virtual-fixture/execute-noop` — مسار تطوير محلي ومقفول افتراضيًا.
- يستعمل **نفس الست قراءات** للمزرعة/القطعة/المحصول/الجهاز/الجلسة، ثم يجهز M10B event وينفّذ Fixture افتراضية **بلا أي تغيير زراعي أو مائي**، ويسجل `noop_acknowledged` بعقد M10B نفسه.
- الواجهة ترجع ACK و`execution_trace_sha256` وأعلام الأمان، من غير قيم الحساسات الخام أو `receipt_token`.
- رفض الأحداث المتكررة المتضاربة، ورفض بيانات Snapshot التي تغيّرت قبل ACK، وعزل Scope.
- **المحاكاة هنا Fixture بروتوكول داخل الذاكرة فقط**: لا تقود معدات، لا تحسب تأثير الري ولا تتصل بمحاكي زملائك الخارجي. هذا ليس "Real Simulator Integration".
- الحفاظ على M10A history وM10B ACK وM09A–M09E والخيار والطماطم. لا تعديل على قواعد Rule1–Rule5 أو أوزان موديلات أو ملفات المحاصيل أو أي بيانات تاريخية.

## شروط القبول

- Windows Regression كاملة مع Pinning SHA-256؛ الرقم المتوقع عند مطابقة baseline تقريبًا **685 passed, 2 skipped** (لا نعتمد قبل التجربة الفعلية).
- Smoke يعيد سلسلة موديلات الخيار والطماطم الحقيقية، وM10A History، وM10B ACK، ثم يفحص Fixture M10C محليًا. الاختبار لا يستدعي محاكي زراعي خارجي.
- الأمر الثاني لا يُعاد بعد رسالة INSTALLED، حتى إذا فشل Smoke؛ ارفع نتيجة الخطأ.

## مكان التنزيل والتشغيل

احفظ ZIP باسم `AgriSense_STEP07_GATE04_M10C_VIRTUAL_NOOP_PATCH.zip` داخل:

`C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`

اقفل سيرفر API قبل البدء، وافتح PowerShell من داخل فولدر `_GATES`.

### الأمر الأول — فك الضغط (سطر واحد)

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M10C_VIRTUAL_NOOP_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M10C_VIRTUAL_NOOP' -ErrorAction Stop
```

بعد رجوع prompt العادي `PS ...\_GATES>` نفّذ الأمر الثاني وحده:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M10C_VIRTUAL_NOOP\RUN_M10C_WINDOWS.ps1'
```

لو ظهرت `>>` قبل أن يبدأ الأمر الصحيح، اضغط Ctrl+C؛ لا تلصق أمرًا جديدًا أثناء إدخال غير مكتمل.

## الملفات المطلوب إرسالها بعد التنفيذ

من داخل `GATE04_IMPLEMENTATION\M10C_VIRTUAL_NOOP`:

- `GATE04_M10C_WINDOWS_EVIDENCE.json`
- `GATE04_M10C_REAL_MODELS_WINDOWS_EVIDENCE.json`

مع ناتج PowerShell. لا تعيد RUN_M10B أو أي installer قديم ولا تحذف Backup.

## الاستخدام لاحقًا (تطوير فقط)

لتجربة endpoint بنفسك، يجب تفعيل **الثلاثة** متغيرات: `AGRISENSE_ENABLE_DEV_SCOPED_V2=1`, `AGRISENSE_ENABLE_M10B_SIM_ACK=1`, `AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE=1`، واستعمال خادم محلي على 127.0.0.1 مع ست قراءات scoped حديثة. لا تفتح السيرفر للعامة؛ المسارات دي بلا مصادقة. في الإنتاج تبقى الأعلام OFF.

## الخطوة التالية

ربط **محاكي الزملاء الفعلي** يستلزم الحصول على تنفيذهم وواجهة الأوامر/النتائج؛ هذه الحزمة تثبت بروتوكول التكامل ولا تدّعي حساب أي ديناميكا ري حقيقية. يمكن تنفيذ سجل دورة حياة أعلى عقد ACK لاحقًا مع ضمانات صلاحية ومصدر للحدث وعدم اختراع اعتماد زراعي.
