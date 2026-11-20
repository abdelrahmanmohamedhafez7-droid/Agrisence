# AgriSense — Gate 04 / M03: Weather Context Integration

## الحالة

هذه **حزمة تنفيذ فعلية** تُطبق فقط على مشروع Step07 بعد نجاح M01/M02. لا تغيّر Step06 أو كود المحاكاة/الأجهزة. على نسخة مراجعة منفصلة احتفظنا بنسخة M01/M02 وأضفنا M03؛ نجح كامل Regression محليًا: **424 passed** (قد تختلف حالة skip على Windows). **لا يعني ذلك اختبار خدمة Open-Meteo الحية على Windows؛ اختبارات M03 تستخدم Fake Provider بالكامل ولا تتطلب إنترنت.**

## قبل التشغيل — مكان الملفات

احفظ `AgriSense_STEP07_GATE04_M03_WEATHER_PATCH.zip` **داخل فولدر**:

`C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`

افتح PowerShell 5.1 **من نفس فولدر `_GATES`** (من File Explorer اضغط شريط عنوان الفولدر واكتب `powershell` ثم Enter).

أنشئ مجلدًا *داخل* `GATE04_IMPLEMENTATION` باسم `M03_WEATHER_INTEGRATION`، وفك الحزمة إليه فقط. إذا كان هذا المجلد موجودًا غير فارغ، **توقّف** ولا تستبدله تلقائيًا.

## ملفات الحزمة

- `payload/api/unified_workflow.py` — يستقبل إحداثيات اختيارية ويمرر نتيجة الطقس الخارجية إلى الست رحلات دون إفساد العقود القديمة.
- `payload/services/weather_context.py` — Weather adapter معياري (timeouts, UTC, current + hourly, expiry, errors, cache, units).
- `payload/tests/test_gate04_weather_m03.py` — اختبارات بدون شبكة فعلية لحالات الطقس والست رحلات.
- `GATE04_M03_INSTALL.py` — تثبيت يتحقق من SHA-256 لكود M01/M02 ويحتفظ بنسخة احتياطية ويلغي التغييرات عند فشل النسخ.
- `GATE04_M03_VERIFY_WINDOWS.py` — فحص hash + full pytest وملف Evidence.
- `PAYLOAD_SHA256.json` — SHA-256 للملفات الجديدة.

## عقد API المحدث

المسارات الموجودة `POST /api/v1/workflow/evaluate` و`POST /api/v1/workflow/monitor` بقيت كما هي، مع **حقول اختيارية** جديدة في الطلب:

```json
{
  "environment": "open_field",
  "scenario": "monitor_existing_crop",
  "crop": "cucumber",
  "latitude": 30.25,
  "longitude": 31.1
}
```

- عند إرسال `latitude` و`longitude` معًا **وبدون `weather` يدوي**: تجلب الخدمة الطقس الخارجي الحالي وتوقعات الساعات القادمة من Open-Meteo، وتُرجعه في `weather_context` في جميع الحالات الست.
- عند غياب الموقع وعدم توفير `weather`: `weather_context.status = location_required`، بدون إحداثيات افتراضية، وبدون تخمين أرقام.
- عند تقديم Weather Payload يدويًا: `weather_context.status = provided_unverified`، بدون إعادة جلب خارجي وبدون ادعاء مصدر موثوق.
- عند انقطاع الخدمة: `provider_unavailable`؛ وعند تاريخ قديم: `stale`؛ وعند غياب التوقعات: `partial`.
- عند إرسال إحداثية واحدة فقط أو إحداثيات خارج النطاق: HTTP 422.
- Weather لا تمنح **crop-specific suitability score** جديدًا، ولا تتحكم في Pump/Fan/ESP32. التحليل الحالي للتربة والطقس في Open Field يظل استشاريًا؛ لا نختلق مصدرًا أو thresholds.
- ربط ناتج خدمة Weather بمدخلات موديل المناخ الداخلية (الست قراءات) **غير مُنفّذ** في M03 عمدًا: لن نحقن درجة حرارة خارجية في بيانات متسلسلة دون التحقق من التوقيت والـscope.

## طريقة التشغيل

**الخطوة الأولى — فك الحزمة داخل Gate04:**

```powershell
& {
  $ErrorActionPreference = 'Stop'
  $Gates = (Get-Location).Path
  if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell in _GATES' }
  $Zip = Join-Path $Gates 'AgriSense_STEP07_GATE04_M03_WEATHER_PATCH.zip'
  $Dest = Join-Path $Gates 'GATE04_IMPLEMENTATION\M03_WEATHER_INTEGRATION'
  if (-not (Test-Path -LiteralPath $Zip -PathType Leaf)) { throw 'ZIP not found' }
  if (Test-Path -LiteralPath $Dest) { throw 'M03 folder exists; do not overwrite' }
  Expand-Archive -LiteralPath $Zip -DestinationPath $Dest -ErrorAction Stop
  if (-not (Test-Path -LiteralPath (Join-Path $Dest 'GATE04_M03_INSTALL.py'))) { throw 'Incomplete extraction' }
  Write-Host 'M03 FILES EXTRACTED: PASS' -ForegroundColor Green
}
```

**الخطوة الثانية — تطبيقه واختبار Windows الكامل:**

```powershell
& {
  $ErrorActionPreference = 'Stop'
  $Gates = (Get-Location).Path
  if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell in _GATES' }
  $Active = Split-Path $Gates -Parent
  $Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
  $Gate04 = Join-Path $Gates 'GATE04_IMPLEMENTATION'
  $M03 = Join-Path $Gate04 'M03_WEATHER_INTEGRATION'
  $PriorEvidence = Join-Path $Gate04 'GATE04_M01_M02_WINDOWS_EVIDENCE.json'
  $Evidence = Join-Path $M03 'GATE04_M03_WINDOWS_EVIDENCE.json'
  $Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
  foreach ($p in @($Project,$PriorEvidence,$Python,(Join-Path $M03 'GATE04_M03_INSTALL.py'))) {
    if (-not (Test-Path -LiteralPath $p)) { throw "Missing path: $p" }
  }
  & $Python (Join-Path $M03 'GATE04_M03_INSTALL.py') --project $Project --prior-evidence $PriorEvidence
  if ($LASTEXITCODE -ne 0) { throw 'M03 INSTALL FAILED; do not continue' }
  & $Python (Join-Path $M03 'GATE04_M03_VERIFY_WINDOWS.py') --project $Project --output $Evidence
  if ($LASTEXITCODE -ne 0) { throw 'M03 VERIFICATION FAILED' }
  Write-Host 'M03 WEATHER WINDOWS: PASS' -ForegroundColor Green
  Write-Host "EVIDENCE: $Evidence"
}
```

بعد النجاح ارفع ملف `GATE04_M03_WINDOWS_EVIDENCE.json` من `GATE04_IMPLEMENTATION\M03_WEATHER_INTEGRATION`.

## حدود القبول

`PASS` يثبت تطابق الملفات واختبارات الـAPI المحلية، **ولا** يثبت أن الاتصال المباشر بالـWeather Provider عندك يعمل من دون تجربة Live API، أو أن Crop Catalog أو Decision Engine أو Simulator Bridge أو Real ESP32 قد أصبح جاهزًا. Gate04 ككل لم يُغلق.
