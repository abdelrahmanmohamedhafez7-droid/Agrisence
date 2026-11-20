# P5 — Component Lifecycle Acceptance (Read-only)

الحزمة دي مش Installer. ما تعملش إعادة تثبيت لأي باتش قديم.

## المتطلبات

- P2B وP3 وP4A HF01 مقبولين على نفس مشروع Step07.
- افتح PowerShell في `_GATES`.
- اقفل أي API Server شغّال أثناء الاختبار.
- كل الاختبارات بقاعدة بيانات مؤقتة داخل Windows Temp، وأي CRUD جوه الاختبارات بيستخدم Registry أو Profile مؤقتة.

## الخطوتان

الأمر الأول:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_P5_COMPONENT_LIFECYCLE_ACCEPTANCE.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\P5_COMPONENT_LIFECYCLE' -ErrorAction Stop
```

الأمر الثاني:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\P5_COMPONENT_LIFECYCLE\RUN_P5_WINDOWS.ps1'
```

## اللي تبعته بعد التنفيذ

1. ناتج PowerShell.
2. `GATE04_P5_COMPONENT_LIFECYCLE_WINDOWS_EVIDENCE.json` داخل فولدر `P5_COMPONENT_LIFECYCLE`.

لو ظهر FAIL، متكررّش الـ Runner، وماتلمسش الـ Registries. ابعت النتيجة والـ Evidence.
