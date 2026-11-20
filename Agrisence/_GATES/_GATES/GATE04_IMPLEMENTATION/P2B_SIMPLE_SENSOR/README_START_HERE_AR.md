# AgriSense Gate04 — P2B Simple Sensor-Based Crop Screening

## ليه الحزمة دي؟

حسب الـWorkflow والموافقة الأخيرة: بدون سنسورات إضافية أو طبقات Score معقدة.

- **Open Field:** بيانات Rule1 / pH التربة + حرارة Weather API الخارجية.
- **Greenhouse:** Rule1 / pH التربة + درجة حرارة حساس الصوبة، مع اشتراط وصول Weather API الخارجية كسياق منفصل.
- الخيار والطماطم ما زالوا على Rule2 الموجودة بالفعل (pH, EC، وGH targets حسب الـProfile)، **بدون تغيير حدودهم أو إعادة تشغيل Rule1**.
- المرشحون البحثيون الـ8 من FAO EcoCrop: نعرض **مجرد ترتيب مطابقة مبدئي للنطاقات العامة للـpH والحرارة**، وليس توصية بزراعة المحصول.
- فقط **3 محاصيل** من الثمانية تدخل عرض الصوبة البحثي (pepper, eggplant, lettuce)، طبقا للكتالوج القديم، وليس لأننا اعتمدنا ملاءمتها للصوبة.
- بدون Decision Score موحد بين محاصيل Rule2 الحالية والمحاصيل البحثية؛ المجموعتان لا تملكان معايير قياس متكافئة.

## التعديل المحدود

- `services/scoped_journey_bundle_m11a.py`: إضافة اختيارية في نتيجة `recommend_crop` باسم `sensor_research_screening`.
- `services/crop_sensor_screen_p2b.py`: منطق فحص نطاقات pH/Temp البحثية؛ يعيد استخدام `pre_planting.results.rule1` والطقس الموجودين بالفعل.
- `tests/test_gate04_p2b_simple_sensor_screen.py`: 18 اختبارًا محليًا + اختبارَي API حقيقيين على Windows.

**OFF افتراضيًا:** إضافة الشاشة التجريبية تظهر في مسار M11A المحلي فقط إذا كان `AGRISENSE_ENABLE_P2B_SENSOR_SCREEN=1` مع تفعيل M11A الحالي. لا تؤثر على API القديم ولا قواعد التحكم.

## خطوات Windows PowerShell 5.1 — أمران فقط

1. اقفل أي API Server يعمل من نفس فولدر المشروع.
2. ضع `AgriSense_STEP07_GATE04_P2B_SIMPLE_SENSOR_PATCH.zip` داخل:

   `C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`

3. افتح PowerShell من فولدر `_GATES` نفسه.
4. الأمر الأول:

```powershell
Expand-Archive -LiteralPath '.\AgriSense_STEP07_GATE04_P2B_SIMPLE_SENSOR_PATCH.zip' -DestinationPath '.\GATE04_IMPLEMENTATION\P2B_SIMPLE_SENSOR' -ErrorAction Stop
```

5. الأمر الثاني **بعد رجوع PS prompt**:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File '.\GATE04_IMPLEMENTATION\P2B_SIMPLE_SENSOR\RUN_P2B_WINDOWS.ps1'
```

## عند النجاح

- `P2B PRE-INSTALL: PASS` يراجع P1A وP1B والبصمات الـ290 الحالية.
- التثبيت له Backup منفصل ويمنع التكرار.
- Expected full regression: `897 passed, 2 skipped` على بيئة Windows السابقة (العدد متوقع وليس ضمانًا).
- `P2B SENSOR SCREEN + LOCAL HTTP: PASS` = 20 passed على Windows.

ارفع **ملفين** من فولدر `P2B_SIMPLE_SENSOR`:

- `GATE04_P2B_WINDOWS_EVIDENCE.json`
- `GATE04_P2B_SENSOR_SMOKE_WINDOWS_EVIDENCE.json`

وارفع نتيجة PowerShell كاملة. **لو فشل Regression بعد تثبيت الكود، لا تعيد تشغيل RUN؛ يتم تحليل الفشل وتقديم Hotfix منفصلة.**

## حدود النتائج

مطابقة pH ودرجة الحرارة مع قيم FAO العامة لا تثبت ملاءمة محصول في قطعة أرض مصرية. طريقة قياس pH غير محددة في بيانات FAO ونافذة درجة الحرارة العامة غير مرتبطة بالساعة/المرحلة، ولذلك العنوان `research_screening` وليس `production_crop_ranking`. عدم وجود EC/رطوبة/CO₂/DLI خاصة بالمحاصيل البحثية يعني أنها **غير محسوبة**، مش متساوية افتراضيًا.

الطقس المستخدم في اختبارات HTTP داخل الحزمة Mock؛ إثبات Open-Meteo الحقيقي هو P1B المقبولة بالفعل. لا يوجد تفعيل محصول جديد أو موديلات له، ولا تخزين جديد، ولا تشغيل أجهزة أو Simulator حقيقي، ولا ترخيص ري أو زراعة.
