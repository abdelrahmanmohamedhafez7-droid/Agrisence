# AgriSense Gate02 — الحزمة الوحيدة المعتمدة للتصميم بعد اتفاق 18 نوفمبر 2026

**أهم توضيح:** الحزمة **مراجعة وتصميم فقط**، وليس Patch ولا Migration ولا إضافة Weather/CropCatalog فعلية. النسخ القديمة من Gate02 لم تُستخدم ويجب تجاهلها.

## المحتويات

- `GATE02_DEPENDENCY_MAP_AR.md` — شرح العلاقات، الحالات الست، الفرق بين الموجود والمطلوب، الأمان والمصادر.
- `GATE02_RULE_DEPENDENCIES.json` — مواصفة آلية القراءة للست رحلات و10 حالات، 17 Edge و52 اختبار قبول مخطط.
- `GATE02_SIX_JOURNEYS.csv` — جدول قابل للفتح في Excel/Sheets من غير تغيير محتوى المشروع.
- `GATE02_ACCEPTANCE_TESTS.csv` — حالات اختبارات Gate04/05 المستقبلية (كلها PLANNED).
- `GATE02_VERIFY_DESIGN.py` — فحص **read-only** على نسخة Step07 ومقارنة Evidence Gate01.
- `GATE02_FILES_SHA256.txt` — بصمات ملفات الحزمة.

## مكان الفولدر الصحيح

بجوار مشروع Step07: `Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES\GATE02_RULE_DEPENDENCIES`.

**لا تفك داخل** `AgriSense_Unified_Integration_V2` **ولا تنقل Project Baseline**.

## التشغيل بعد الفك في PowerShell 5.1

```powershell
$Desktop = [Environment]::GetFolderPath('Desktop')
$Active = Join-Path $Desktop 'system\AgriSense_WORKSPACE\STEP07_ACTIVE'
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Gate01 = Join-Path $Active '_GATES\GATE01_WORKFLOW_AUDIT\GATE01_WINDOWS_EVIDENCE.json'
$Gate02 = Join-Path $Active '_GATES\GATE02_RULE_DEPENDENCIES'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
& $Python (Join-Path $Gate02 'GATE02_VERIFY_DESIGN.py') --project $Project --gate01 $Gate01 --design (Join-Path $Gate02 'GATE02_RULE_DEPENDENCIES.json') --output (Join-Path $Gate02 'GATE02_WINDOWS_EVIDENCE.json')
if ($LASTEXITCODE -ne 0) { throw 'Gate02 design verification failed' }
```

**ارفع فقط:** `GATE02_WINDOWS_EVIDENCE.json` بعد نجاح الفحص، ونراجعها معًا قبل بوابة Gate03.

**ماذا يعني PASS؟** الملفات الأساسية مطابقة لـStep06، وGraph/cases والقواعد في مواصفة Gate02 متسقة. **لا يعني** أن Weather Service أو CropCatalog أو DecisionEngine اتنفذوا؛ دول Gates 03–05.
