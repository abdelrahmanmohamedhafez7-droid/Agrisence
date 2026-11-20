# AgriSense Step07 — Gate04 M04: Read-only Decision Trace

## نطاق الحزمة

هذا **كود فعلي جديد** بعد Gate04/M03. يضيف `decision_summary` إلى استجابات:

- `POST /api/v1/workflow/evaluate`
- `POST /api/v1/workflow/monitor` (بصورة أو بدونها)

المخرجات الجديدة تحوي `component_trace` لحالة Weather وRules 1–5 والموديلات، بالإضافة إلى `issues` و`summary_status` وحالة الأمان. لا تُغيَّر الـRules أو ترتيبها أو درجات Rule2 أو منطق Rule4 أو مخرجات Disease Model.

**حدود صارمة:** لا يوجد كشف تعارضات زراعية متخصص بعد (`conflict_detection_status=not_implemented_in_m04`)، ولا استخدام للـScoped Buffer في استدلال المناخ بعد، ولا Crop Catalog إضافي، ولا Weather Suitability Score، ولا تشغيل للأجهزة، ولا Persistence للقرارات. `conflicts=[]` يعني أن الكشف لم يُنفَّذ، **وليس** إثبات عدم وجود تعارض.

## حالة الاختبارات

على نسخة اختبار مستقلة من Step07 تحتوي على M01/M02 وM03: **439 passed, 0 failed** بالاعتماد على بيئة اختبار Linux المحلية. نتيجة Windows على جهازك لم تُتحقق بعد.

## أين أحفظ ZIP؟

ضع `AgriSense_STEP07_GATE04_M04_DECISION_TRACE_PATCH.zip` داخل:

`Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`

لا تنسخ محتويات ZIP إلى جذر المشروع. لا تمس Step06.

## من أين أفتح PowerShell؟

افتح File Explorer داخل `STEP07_ACTIVE\_GATES`. اضغط على شريط العنوان واكتب `powershell` ثم Enter. يجب أن ينتهي السطر بـ `\STEP07_ACTIVE\_GATES>`.

## 1. فك الضغط مرة واحدة

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $Gates = (Get-Location).Path
    if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside _GATES' }
    $Zip = Join-Path $Gates 'AgriSense_STEP07_GATE04_M04_DECISION_TRACE_PATCH.zip'
    $Dest = Join-Path $Gates 'GATE04_IMPLEMENTATION\M04_DECISION_TRACE'
    if (-not (Test-Path -LiteralPath $Zip -PathType Leaf)) { throw 'M04 ZIP is missing in _GATES' }
    if (Test-Path -LiteralPath $Dest) { throw 'M04 folder already exists. Stop; do not overwrite.' }
    Expand-Archive -LiteralPath $Zip -DestinationPath $Dest -ErrorAction Stop
    if (-not (Test-Path -LiteralPath (Join-Path $Dest 'GATE04_M04_INSTALL.py'))) { throw 'M04 extraction incomplete' }
    Write-Host 'M04 EXTRACTED: PASS' -ForegroundColor Green
}
```

## 2. التثبيت والاختبارات (نفس PowerShell داخل `_GATES`)

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $Gates = (Get-Location).Path
    if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside _GATES' }
    $Active = Split-Path $Gates -Parent
    $Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
    $M04 = Join-Path $Gates 'GATE04_IMPLEMENTATION\M04_DECISION_TRACE'
    $Previous = Join-Path $Gates 'GATE04_IMPLEMENTATION\M03_WEATHER_INTEGRATION\GATE04_M03_WINDOWS_EVIDENCE.json'
    $Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
    $Evidence = Join-Path $M04 'GATE04_M04_WINDOWS_EVIDENCE.json'
    foreach ($Path in @($Python, $Previous, (Join-Path $M04 'GATE04_M04_INSTALL.py'))) {
        if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Missing: $Path" }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $Project 'api\app.py'))) { throw 'Step07 project is missing' }
    & $Python (Join-Path $M04 'GATE04_M04_INSTALL.py') --project $Project --prior-evidence $Previous
    if ($LASTEXITCODE -ne 0) { throw 'M04 installation failed. Do not run verifier.' }
    & $Python (Join-Path $M04 'GATE04_M04_VERIFY_WINDOWS.py') --project $Project --output $Evidence
    if ($LASTEXITCODE -ne 0) { throw 'M04 Windows verification failed; send the output and evidence.' }
    Write-Host 'M04 WINDOWS ACCEPTANCE: PASS' -ForegroundColor Green
    Write-Host "EVIDENCE: $Evidence"
}
```

## 3. ماذا أرفع إلى المحادثة؟

ارفع الملف الذي يتولد داخل:

`STEP07_ACTIVE\_GATES\GATE04_IMPLEMENTATION\M04_DECISION_TRACE\GATE04_M04_WINDOWS_EVIDENCE.json`

لو ظهر خطأ عند أي خطوة، توقف ولا تكرر التثبيت؛ أرسل رسالة الخطأ للتحقق أولًا.

## ملفات المشروع التي تتغير

- `api/unified_workflow.py`: إضافة `decision_summary` للإرجاع فقط.
- `services/decision_fusion.py`: خدمة تلخيص نتائج فعلية، بدون استدعاء أي مكونات تنفيذية.
- `tests/test_gate04_decision_m04.py`: اختبارات الست حالات والأمان ونقص الطقس وRule4 المرض.
- `SHA256SUMS.txt`: تحديث بصمات المسارات المعدلة فقط.

المثبّت يحفظ `BACKUP_BEFORE_M04_*` بداخله نسخة سابقة من `api/unified_workflow.py` و`SHA256SUMS.txt`، ويرفض التثبيت إن تغيّرت بصمات M01/M02 أو M03. لا يستهدف أي مسار غير `STEP07_ACTIVE`.

### ما يلي في Gate 04

استكمال Scoped inference وربط الـ6 قراءات المعزولة مع دورة الـClimate/Rule3/Rule4، ثم كشف التعارضات المبني على قواعد واضحة، وCrop Catalog المحاصيل المصرية من مصادر مع توثيقها، ثم تكامل الـSimulation.
