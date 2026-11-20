# AgriSense — Gate04 P1A Weather Graph & Contract Patch

## الهدف

الـ Source Capture P0 اكتشفت إن Weather Service بتشتغل في الحالات الستة بالفعل، لكن `config/workflow_graph.json` ما بتذكرش `weather_context` داخل **الثلاث Greenhouse plans**. الحزمة دي بتوحّد مخطط التنفيذ مع الـRuntime، وبتشدد إعلان حالة الطقس الجزئي بدون أي Scoring زراعي جديد.

## محتوى التعديل، بالضبط

- `config/workflow_graph.json`: إدخال Weather Node في Greenhouse Selected / Recommend / Monitor.
- `services/workflow_graph.py`: رفض أي Graph تحذف Weather Node من أي واحدة من الحالات الستة.
- `services/weather_context.py`: عدم إعلان Current Weather بأنها `completed` عندما Rain/Wind الحاليان ناقصان؛ إظهار `missing_current_fields` و`forecast_available`.
- `tests/test_gate04_weather_p1a_contract.py`: 22 اختبارًا جديدًا للـGraph والطقس الكامل/الجزئي والوحدات والخطأ الزمني والـCache.
- تحديث `SHA256SUMS.txt` تلقائيًا مع Backup قبل التعديل. لا تتغير Rule1–Rule5 أو API أو Crop Profiles أو Model Weights أو Hardware/DB.

## التشغيل — Windows PowerShell 5.1، أمرين فقط

1. اقفل أي API Server يعمل على المشروع الحالي.
2. ضع `AgriSense_STEP07_GATE04_P1A_WEATHER_CONTRACT_PATCH.zip` داخل `STEP07_ACTIVE\_GATES`.
3. افتح PowerShell من `_GATES` وشغّل الأمر الأول:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_P1A_WEATHER_CONTRACT_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\P1A_WEATHER_CONTRACT' -ErrorAction Stop
```

4. بعد رجوع PS شغّل الأمر الثاني:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\P1A_WEATHER_CONTRACT\RUN_GATE04_P1A_WINDOWS.ps1'
```

## النجاح المتوقع

- `GATE04 P1A PRE-INSTALL: PASS`
- `GATE04 P1A WINDOWS REGRESSION: PASS` — المتوقّع `877 passed, 2 skipped` على نفس الـBaseline، لكن التحقق النهائي على Windows فقط.
- `GATE04 P1A SIX-JOURNEY WEATHER CONTRACT SMOKE: PASS`
- `GATE04 P1A WEATHER GRAPH + CONTRACT + WINDOWS: PASS`

ارفع **الملفين** من `P1A_WEATHER_CONTRACT`:

- `GATE04_P1A_WINDOWS_EVIDENCE.json`
- `GATE04_P1A_WEATHER_SMOKE_WINDOWS_EVIDENCE.json`

لو `FAIL` بعد التثبيت، **لا تعد تشغيل الـRunner**. أرسل الـEvidence والـConsole، وسوف نجهز معالجة/اختبار منفصل. لا تكتب يدويًا في SHA256SUMS ولا تستخدم Rollback إلا بعد التشخيص.

## حدود صريحة

- الـWeather Smoke تستخدم Provider Payload تجريبية وHTTP Tests؛ **لا تختبر Open-Meteo المباشرة ولا الإنترنت**، وده هيكون P1B.
- نجاح الـWeather Service لا يثبت صحة Crop-specific Weather Score أو ملاءمة الزراعة في مصر.
- الـWeather المرسلة في الـRequest يمكن أن تتخطى الـFetch عمدًا وتظهر `provided_unverified`، وده ليس جلبًا خارجيًا موثقًا.
- الفروع المحلية الجديدة تظل مقفولة افتراضيًا، والـStep06 Baseline لا يُعدل.
