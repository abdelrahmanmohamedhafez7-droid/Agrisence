# AgriSense Gate04 — P4A HF01: filename-only read-only repair

الحزمة دي **مش Installer**. الحزمة الأصلية P4A حصل فيها typo في سطر واحد من أداة التحقق: اسم ملف الاختبارات داخل الحزمة هو `P4A_SOFTWARE_LOOP_TESTS.py`، لكن أداة التحقق بتبحث عن `P4A_SIMULATION_SOFTWARE_LOOP_TESTS.py`.

- HF01 لا تعدل أي ملف من P4A أو AgriSense؛ التصحيح **في الذاكرة فقط** وقت الاختبار.
- تتحقق من SHA-256 الأصلية للـ Verifier والاختبارات، ومن Evidence الأصلية اللي لازم تثبت أن الفشل بسبب الاسم فقط.
- ترفض تشغيل تاني لو HF01 Evidence موجودة، ولا تمسح Evidence الفشل الأصلية.
- تعيد نفس 897+ Regression و26 اختبار P4A مع عزل SQLite في TEMP، ونفس شروط رفض تشغيل الأجهزة.
- النجاح هو دليل على Software Test Driver + Virtual No-op ACK، **ليس** Simulator زملائك ولا محاكاة فعلية لنتائج الري.

## التشغيل على Windows PowerShell 5.1

نزّل `AgriSense_STEP07_GATE04_P4A_HF01_TEST_FILENAME_FIX.zip` إلى فولدر `_GATES` نفسه، وافتح PowerShell من هذا الفولدر.

الأمر الأول (سطر واحد):

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_P4A_HF01_TEST_FILENAME_FIX.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\P4A_HF01_TEST_FILENAME_FIX' -ErrorAction Stop
```

الأمر الثاني (سطر واحد):

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\P4A_HF01_TEST_FILENAME_FIX\RUN_P4A_HF01_WINDOWS.ps1'
```

بعد التشغيل ارفع:

`GATE04_IMPLEMENTATION\P4A_HF01_TEST_FILENAME_FIX\GATE04_P4A_HF01_SIMULATION_SOFTWARE_LOOP_WINDOWS_EVIDENCE.json`

مع PowerShell output. لو حصل FAIL، لا تعيد تشغيل القديم ولا HF01. ارفع الـ Evidence والناتج فقط. لا تحتاج لإعادة رفع الموديلات أو المشروع.
