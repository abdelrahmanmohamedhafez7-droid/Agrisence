# AgriSense STEP07 — Gate04 M11A (Scoped Six-Journey Decision Bundle)

**Status:** READY FOR WINDOWS ACCEPTANCE, **NOT** gate closure by itself.

## السبب والهدف

بعد M10E الناجحة (755 passed, 2 skipped)، أصبح عندنا V1 workflow للست رحلات، وطقس خارجي، وRule1/Rule2، ومسار Scoped فعلي للمناخ/Rule3/Rule4، لكن مخرجاتهم لم تُجمع في عقد حديث واحد مربوط بنفس المزرعة/الجهاز/الجلسة.

**M11A تضيف مسار API واحد حقيقي في بيئة التطوير** يعيد استخدام V1 للتحليل والطقس، ويضم — باختيار صريح فقط — نتيجة M07 scoped المناخ الحقيقية من نفس الـScope. تستخدم M04/M08 لتفسير النتائج مع إبراز النقص، من غير ادعاء مصادقة زراعية أو تحكم.

- `POST /api/v2/workflow/scoped/decision-bundle`
- `scope`: farm_id, plot_id, crop_id, device_id, session_id.
- `workflow`: نفس عقد `WorkflowRequest` القديم (environment/scenario/crop/soil/weather/coordinates...).
- للـ `recommend_crop` يجب `scope.crop_id=discovery` و`workflow.crop=null`.
- للـ `plant_selected_crop/monitor_existing_crop` يساوي `scope.crop_id` اسم المحصول المختار.
- `include_scoped_climate=true` مسموح فقط في greenhouse + monitor_existing_crop ومع `local_datetime` واعٍ بالمنطقة الزمنية. يتطلب 6 قراءات صالحة لنفس الـScope. لو النافذة ناقصة، النتيجة `insufficient_data` وليس تشغيل موديل على بيانات وهمية.
- الـWeather service يُستدعى بواسطة V1 في كل رحلة؛ غياب الموقع يُصرّح به وليس فشلًا مخفيًا. اختبار HTTP يستخدم Weather mock ثابت ولا يثبت تشغيل الإنترنت الحي.
- JSON endpoint لا تشغّل Disease Model من دون صورة؛ استخدم `/api/v1/workflow/monitor` مؤقتًا.
- `run_climate_cycle=true` (V1 global buffer) مرفوض داخل المسار الجديد.
- Rule4 لا تُشغّل إلا بطلب صريح مع Observations من مصدر simulation وفحص Guards مستقل.

## حدود مهمة

- **لا توجد موافقة زراعة أو ري.** نتيجة القرار `completed_with_limits` أو `blocked` وليست Field Approved.
- **لم تُفعّل المحاصيل الثمانية البحثية**؛ Rule2 تظل بالـProfiles الحالية حتى تتوفر بيانات مصرية قابلة للمقارنة.
- لا يرسل أوامر Hardware/Simulator، ولا يكتب History/DB، ولا يعيد حساب أوزان AI.
- مرجعية `scope` هنا مربوطة بالطلب، ولا تحول Soil المرسلة من المستخدم إلى إثبات Telemetry لجهاز حقيقي.
- M11A خطوة إغلاق جزئي لـGate04 04C وWeather integration. الاختبار E2E الحقيقي للـDisease (صورة) وCrop Ranking لأكثر من محصولين والـSimulator الحقيقي والـDecision History الفعلية لا تزال متبقية.

## التشغيل — Windows PowerShell 5.1

1. اقفل API Server الحالي إن وجد.
2. حمّل `AgriSense_STEP07_GATE04_M11A_SCOPED_JOURNEY_PATCH.zip` واحفظه **كما هو** في مجلد:
   `...\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`.
3. افتح المجلد `_GATES` في File Explorer، واضغط في شريط العنوان واكتب `powershell` ثم Enter.
4. شغّل الأمر الأول **في سطر واحد**:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_M11A_SCOPED_JOURNEY_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\M11A_SCOPED_JOURNEY' -ErrorAction Stop
```

5. بعد رجوع سطر `PS ...\_GATES>` شغّل الأمر الثاني:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\M11A_SCOPED_JOURNEY\RUN_M11A_WINDOWS.ps1'
```

هذه الأوامر تقوم تلقائيًا بـ:
- read-only SHA + M10E evidence acceptance preflight
- protected install مع Backup منع التثبيت المكرر
- full tests + tests_disease (المتوقع **790 passed, 2 skipped** إذا لم يتغير الـBaseline)
- preserved cucumber/tomato climate real-model smoke + six-journey HTTP integration (مع Weather mock).

**لو FAIL أو exception بعد INSTALLED: STOP؛ لا تعيد Installer**. احتفظ بـBackup والـEvidence وأرسل رسالة الخطأ. لا تشغّل Rollback إلا لو طلبناه بعد تشخيص الكود.

## المطلوب بعد التنفيذ

ارفع من داخل `GATE04_IMPLEMENTATION\M11A_SCOPED_JOURNEY`:
- `GATE04_M11A_WINDOWS_EVIDENCE.json`
- `GATE04_M11A_REAL_MODELS_WINDOWS_EVIDENCE.json`

وارسل PowerShell output.

## Gate04 closure after M11A

1. M11B: Same-scope optional disease image -> Rule5 -> bundle (لا تزوير صور أو fallback لموديل crop آخر).
2. 04B: مصر Crop Profiles مع units/season/measurement methods، ثم Multi-Crop scoring حقيقي قبل التفعيل؛ لا تعميم FAO Ecocrop.
3. 04C/04D: تمييز conflicts الزراعية المعتمدة وDependency/Migration وDecision History المنفصلة (لا خلطة مع No-op Audit).
4. 04E: Simulator adapter الحقيقي من كود الزملاء أو contract verified mock بديل مسموح للتسليم البرمجي، مع bounded replay/ACK. لا claims Hardware.
5. Gate04 closure matrix تتأكد من الـ6 workflows قبل Gates05–07.
