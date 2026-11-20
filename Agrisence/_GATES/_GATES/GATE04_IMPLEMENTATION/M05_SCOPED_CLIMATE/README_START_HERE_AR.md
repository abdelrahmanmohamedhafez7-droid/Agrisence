# AgriSense — Gate04/M05 Scoped Climate Inference — تعليمات التطبيق

## الوضع
هذه الحزمة تُطبَّق **فقط بعد نجاح M04** داخل `STEP07_ACTIVE/AgriSense_Unified_Integration_V2`. لا تغيّر Step06 ولا تفعّل الأجهزة.

## الوظيفة المنفذة
- مسار تطوير محلي جديد: `POST /api/v2/readings/scoped/inference`.
- يقرأ 6 قراءات نموذجية من **نفس** `farm_id/plot_id/crop_id/device_id/session_id`.
- يرفض النقص والقدم والمحاصيل التي ليس لها Climate Model نشط.
- يحمي API القديمة `POST /api/v1/cycle` من أي تغيير.
- يستخدم موديل المناخ المسجل فقط، **ولا** يستدعي Rule 3 أو Rule 4 أو المحاكاة أو ESP32.
- مسار v2 مقفول افتراضيًا؛ للتجربة المحلية فقط فعّل `AGRISENSE_ENABLE_DEV_SCOPED_V2=1` وشغّل Uvicorn على `127.0.0.1`. **لا تنشره على إنترنت أو شبكة LAN دون Authentication/Authorization.**
- بيانات القراءة موجودة في الذاكرة وليست تخزينًا دائمًا.

## الحفظ
احفظ `AgriSense_STEP07_GATE04_M05_SCOPED_CLIMATE_PATCH.zip` في:
`Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`
ثم افتح PowerShell من **فولدر `_GATES`** (شريط العنوان في Explorer > اكتب `powershell` > Enter).

## استخراج وتثبيت
يُنصح باتباع أوامر PowerShell الواردة في رسالة ChatGPT المرافقة.
Destination: `_GATES\GATE04_IMPLEMENTATION\M05_SCOPED_CLIMATE`

## دليل نجاح Windows
`GATE04_M05_WINDOWS_EVIDENCE.json` محفوظ في فولدر M05. النجاح يعني سلامة patch والاختبارات الكاملة؛ التنبؤ بالملفات الحقيقية عبر الـv2 endpoint يحتاج اختبار Smoke إضافي قبل إعلان جاهزيته للربط الخارجي.

## Safety / Scope
- No disease severity.
- No crop catalog changes.
- No integration of scoped inference with Rule 3 / Rule 4 / decision engine yet.
- No hardware actuation, no feedback loop.

## اختبار استدلال حقيقي (مهم قبل اعتماد الربط)
بعد نجاح فحص الـRegression، شغّل `GATE04_M05_SMOKE_REAL_MODELS.py` على جهاز Windows لاختبار طريق v2 بكود موديلات الخيار والطماطم الحقيقي. يستخدم قراءات صناعية داخل الذاكرة، وبدون أجهزة أو شبكة. يخرج `GATE04_M05_REAL_MODELS_WINDOWS_EVIDENCE.json`.
الـRegression وحده لا يثبت عمل Route v2 بالموديلات الحقيقية؛ لا تعتبر الاستدلال مكتملًا إن فشل هذا الاختبار.
