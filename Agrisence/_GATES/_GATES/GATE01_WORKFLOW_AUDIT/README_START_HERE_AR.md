# Gate01 — تعليمات التشغيل على Windows

## أين نحفظ هذا المجلد؟

بجوار المشروع مباشرة (وليس بداخله):

`C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES\GATE01_WORKFLOW_AUDIT`

المشروع الحقيقي يظل بدون تعديل داخل: `STEP07_ACTIVE\AgriSense_Unified_Integration_V2`.

## الاستخدام

1. استخرج ملفات الحزمة داخل `GATE01_WORKFLOW_AUDIT`.
2. افتح PowerShell عادي وانسخ:

```powershell
$ErrorActionPreference = 'Stop'
$Desktop = [Environment]::GetFolderPath('Desktop')
$Active = Join-Path $Desktop 'system\AgriSense_WORKSPACE\STEP07_ACTIVE'
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Audit = Join-Path $Active '_GATES\GATE01_WORKFLOW_AUDIT'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath (Join-Path $Project 'api\app.py'))) { throw 'Active project not found' }
if (-not (Test-Path -LiteralPath (Join-Path $Audit 'GATE01_COLLECT_EVIDENCE.py'))) { throw 'Gate01 files not extracted' }
& $Python (Join-Path $Audit 'GATE01_COLLECT_EVIDENCE.py') --project $Project --output (Join-Path $Audit 'GATE01_WINDOWS_EVIDENCE.json')
if ($LASTEXITCODE -ne 0) { throw 'Gate01 evidence collection needs review; share the JSON output' }
```

3. ارفع `GATE01_WINDOWS_EVIDENCE.json` فقط للمراجعة (عادة ملف صغير جدًا).

**أمان:** الأداة لا تستورد كود مشروعك ولا تشغّل موديلات أو APIs ولا تحذف/تعدل ملفات المشروع. تقرأ ملفات كود/إعدادات محددة، وتكتب JSON واحد في مجلد Gate01 فقط. لا تُضمّن DB أو بيانات حساسات أو أسرار.
