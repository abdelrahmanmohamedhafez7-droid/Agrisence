# AgriSense Gate04 M09C — Rule2 Readiness Contract (Preview)

**حالة الحزمة:** Candidate patch for Windows acceptance; previous M09B evidence prerequisite.

## حدود التنفيذ

- ملفات جديدة: `services/crop_rule2_readiness_m09c.py` و`tests/test_gate04_rule2_readiness_m09c.py`.
- ملف معدّل: `api/catalog_v2.py` **فقط**، إضافة GET `/api/v2/catalog/research/rule2-readiness`.
- لا تعديل على `rules/rule2_crop_suitability.py` ولا `profiles_dynamic_draft.json` ولا الأوزان ولا الـIoT ولا إعدادات الطقس.
- المحاصيل الثمانية تظل `blocked_pending_egypt_and_measurement_review`، وليس لها Scores أو Recommendation أو Selection.
- Test fixture فقط يثبت أن Rule2 تقبل مجموعة من ثلاثة Crops عند توفر Profiles، لكنه **ليس** اعتمادًا لمحصول ثالث.
- Endpoint مقفولة افتراضيًا وتتطلب متغير M09A الحالي `AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW=1` ومن عميل محلي فقط.
- الـWindows Full Regression & Real Model Smoke مطلوبة قبل اعتبار M09C مقبولة.

## التشغيل المبسط (PowerShell 5.1)

1. اقفل سيرفر API لو شغال.
2. حط `AgriSense_STEP07_GATE04_M09C_RULE2_READINESS_PATCH.zip` في `_GATES`.
3. افتح PowerShell من فولدر `_GATES`، وانسخ **الأمر الأول وحده** (سطر واحد):

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M09C_RULE2_READINESS_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M09C_RULE2_READINESS' -ErrorAction Stop
```

4. بعد ظهور `PS ...\_GATES>` من جديد، انسخ **الأمر الثاني وحده** (سطر واحد):

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M09C_RULE2_READINESS\RUN_M09C_WINDOWS.ps1'
```

الـRunner يعمل: Evidence + Hash preflight، ثم Backup/Install، ثم Windows regression، ثم M09B/M09A/M08 preserved real-model smoke. يتوقف عند أول فشل. **لا تعيد الأمر الثاني بعد رسالة INSTALLATION: PASS**؛ لو فشلت الاختبارات ارفع الناتج بدل محاولة إعادة التثبيت.

## المطلوب بعد التشغيل

- ناتج PowerShell
- `GATE04_IMPLEMENTATION\M09C_RULE2_READINESS\GATE04_M09C_WINDOWS_EVIDENCE.json`
- `GATE04_IMPLEMENTATION\M09C_RULE2_READINESS\GATE04_M09C_REAL_MODELS_WINDOWS_EVIDENCE.json`

## Important

If you see a `>>` prompt, PowerShell is waiting for more syntax. Press `Ctrl+C` rather than pasting another command into the same unfinished line. Make sure each one-line command completes and the ordinary `PS ...>` prompt returns. Do not run rollback unless explicitly investigating a failure; it requires the exact backup directory and a second dry-run check.
