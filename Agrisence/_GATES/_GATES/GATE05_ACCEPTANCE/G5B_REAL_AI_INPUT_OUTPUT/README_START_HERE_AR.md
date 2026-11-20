# G5B — تشغيل 4 صور حقيقية + مناخ الخيار والطماطم

هذه أداة اختبار فقط، ليست Installer. لا تتطلب Sensors حقيقية، ولا تغيّر كود المشروع أو ملف قاعدة بياناته. تم عزل SQLite المؤقتة خارج المشروع. لا تستخدم أي Mock Predictor، ولا تفتح مداخل Hardware أو Simulator.

- صور الطماطم: `early_blight_plantsx1200.jpg` و `early_blight_leafcux1200.jpg`
- صور الخيار: `p1.jpg` و `a1.jpg`
- تعرض Climate الحقيقي لكلا المحصولين باستخدام 6 عينات متتالية بفاصل 5 دقائق، كل واحدة فيها 10 Features، وRule3/Rule4 معاينة آمنة.
- اختبار الطقس هنا Synthetic، وليس Open-Meteo Live؛ P1B وثّق الاتصال الحقيقي سابقًا.
- لا نعتبر اسم المرض صحيحًا أو نسبة الثقة دليل دقة؛ المستخدم سيراجع النتائج.

ضع ZIP في `STEP07_ACTIVE\_GATES`، وافتح PowerShell في هذا المجلد، ثم:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE05_G5B_REAL_AI_IO_CAPTURE.zip' -DestinationPath '.\GATE05_ACCEPTANCE\G5B_REAL_AI_INPUT_OUTPUT' -ErrorAction Stop
```

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE05_ACCEPTANCE\G5B_REAL_AI_INPUT_OUTPUT\RUN_G5B_WINDOWS.ps1'
```

ارفع من `G5B_REAL_AI_INPUT_OUTPUT\OUTPUT`:

1. `GATE05_G5B_WINDOWS_EVIDENCE.json`
2. `AgriSense_Gate05_G5B_REAL_MODELS_INPUT_OUTPUT.zip`

إذا ظهر FAIL أو NEEDS_REVIEW، لا تُعد التشغيل، بل أرسل الملفين والمخرجات. داخل ZIP النتائج صفحة HTML لعرض كل Input/Output. لا انتقال إلى Gate06 من دون موافقتك.
