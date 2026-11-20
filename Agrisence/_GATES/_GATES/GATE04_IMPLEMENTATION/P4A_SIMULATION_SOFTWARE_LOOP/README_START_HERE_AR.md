# AgriSense — Gate04 P4A Software Loop Acceptance (Read-only)

دي أداة اختبار قبول للواجهات الموجودة بعد **P3 PASS**، مش Installer. مش هتغير المشروع أو تشغل ESP32.

## المطلوب على Windows

1. نزّل `AgriSense_STEP07_GATE04_P4A_SIMULATION_SOFTWARE_LOOP.zip` وحطه في:
   `C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`
2. افتح فولدر `_GATES`، واضغط في شريط عنوان File Explorer، واكتب `powershell` ثم Enter.
3. انسخ الأمر الأول (سطر واحد):

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_P4A_SIMULATION_SOFTWARE_LOOP.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\P4A_SIMULATION_SOFTWARE_LOOP' -ErrorAction Stop
```

4. لما يرجع PowerShell prompt، انسخ الأمر الثاني (سطر واحد):

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\P4A_SIMULATION_SOFTWARE_LOOP\RUN_P4A_WINDOWS.ps1'
```

5. بعد التنفيذ ابعت الناتج وملف:
   `GATE04_IMPLEMENTATION\P4A_SIMULATION_SOFTWARE_LOOP\GATE04_P4A_SIMULATION_SOFTWARE_LOOP_WINDOWS_EVIDENCE.json`

## التوقع

- Full Windows regression: **at least 897 passed** (same original 2 skips acceptable).
- P4A standalone matrix: **26 passed, 0 skipped**.
- Source and DB unchanged, physical hardware disabled.
- P4A uses only test-driver synthetic telemetry; external teammate simulator NOT connected; virtual ACK is always no-op.

لو ظهر FAIL ابعت كل الـ PowerShell output وEvidence، ومتكررّش التشغيل ولا تثبّت أي حاجة. تحذير StarletteDeprecationWarning الحالي لا يعتبر فشلًا للاختبارات.
