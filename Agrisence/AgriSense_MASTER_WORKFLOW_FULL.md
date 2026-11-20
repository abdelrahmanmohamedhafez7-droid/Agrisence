<div dir="rtl" lang="ar">

# AgriSense AI — المرجع الرئيسي الكامل للـ Workflow المعتمد

**اسم المستند:** AgriSense Master Workflow — Functional, Data, AI, Rules, API & Simulation Specification  
**الإصدار:** `1.0 — Step07 / Gate05 Review Baseline`  
**تاريخ إعداد هذه النسخة:** 20 نوفمبر 2026  
**اللغة:** العربية، مع الإبقاء على أسماء المتغيرات والمسارات البرمجية كما هي.  
**الحالة:** **مرجع تصميم معتمد للعمل + جرد لحالة التنفيذ والاختبارات؛ ليس إعلانًا بإغلاق Gate05.**

> **هدف المستند:** توحيد فهم فريق AgriSense لما يجب أن يفعله المشروع، وما يستقبله كل مكوّن، وما يُرجعه، وعلاقة المكونات ببعضها، وأي أجزاء موجودة أو تحتاج استكمالًا. هذا المستند يستند إلى الـ Workflows الستة المتفق عليها، ومراجعات الكود، وأدلة Gate04 وGate05 المتوفرة. ويُفرّق بين **التصميم المستهدف** و**السلوك المثبت باختبارات Windows**.
>
> **قواعد لا نغيّرها:** بيئتان وثلاث رحلات لكل بيئة؛ صورة المرض اختيارية في المتابعة؛ Rule3 وRule4 فرعان مشروطان مستقلان في قرار كل منهما؛ Rule5 لا تطلب تشغيل الري مباشرة؛ الطقس الخارجي ليس بديلًا عن حساس الصوبة؛ لا Disease Severity؛ لا تنفيذ مادي على ESP32 أو مضخة ضمن المرحلة الحالية.

---

## الفهرس

1. [نطاق المشروع وحدود النسخة](#1-نطاق-المشروع-وحدود-النسخة)
2. [الرحلات الستة ومصفوفة التنفيذ](#2-الرحلات-الستة-ومصفوفة-التنفيذ)
3. [معمارية النظام وتدفق البيانات](#3-معمارية-النظام-وتدفق-البيانات)
4. [هوية البيانات والـ Scope](#4-هوية-البيانات-والـ-scope)
5. [قراءات التربة وحساس ZTS-3002](#5-قراءات-التربة-وحساس-zts-3002)
6. [حساسات الصوبة وخصائص موديلات المناخ](#6-حساسات-الصوبة-وخصائص-موديلات-المناخ)
7. [الطقس الخارجي وOpen-Meteo](#7-الطقس-الخارجي-وopen-meteo)
8. [الضوء وPPFD وDLI وIglob](#8-الضوء-وppfd-وdli-وiglob)
9. [مدخلات الري والحالة والجرعة](#9-مدخلات-الري-والحالة-والجرعة)
10. [الصور الزراعية ومدخلات المرض](#10-الصور-الزراعية-ومدخلات-المرض)
11. [موديلات الذكاء الاصطناعي الأربعة](#11-موديلات-الذكاء-الاصطناعي-الأربعة)
12. [القواعد Rule1–Rule5](#12-القواعد-rule1rule5)
13. [الاعتماديات والـ Decision Engine](#13-الاعتماديات-والـ-decision-engine)
14. [الرحلة ١: أرض مفتوحة واختيار محصول](#14-الرحلة-١-أرض-مفتوحة-واختيار-محصول)
15. [الرحلة ٢: أرض مفتوحة وترشيح محصول](#15-الرحلة-٢-أرض-مفتوحة-وترشيح-محصول)
16. [الرحلة ٣: أرض مفتوحة ومتابعة محصول](#16-الرحلة-٣-أرض-مفتوحة-ومتابعة-محصول)
17. [الرحلة ٤: صوبة واختيار محصول](#17-الرحلة-٤-صوبة-واختيار-محصول)
18. [الرحلة ٥: صوبة وترشيح محصول](#18-الرحلة-٥-صوبة-وترشيح-محصول)
19. [الرحلة ٦: صوبة ومتابعة محصول](#19-الرحلة-٦-صوبة-ومتابعة-محصول)
20. [المحاصيل والـ Crop Profiles والترشيح](#20-المحاصيل-والـ-crop-profiles-والترشيح)
21. [المحاكاة والـ ESP32 وسجل القرارات](#21-المحاكاة-والـ-esp32-وسجل-القرارات)
22. [الـ Backend والـ API وFlutter](#22-الـ-backend-والـ-api-وflutter)
23. [الحالات غير الطبيعية والأمان](#23-الحالات-غير-الطبيعية-والأمان)
24. [نتائج Gate04 وGate05 المثبتة](#24-نتائج-gate04-وgate05-المثبتة)
25. [جرد النواقص حسب سببها](#25-جرد-النواقص-حسب-سببها)
26. [خطة الإكمال والاختبارات وقاعدة Done](#26-خطة-الإكمال-والاختبارات-وقاعدة-done)
27. [ملاحق: أمثلة الطلبات والمخرجات والمصادر](#27-ملاحق-أمثلة-الطلبات-والمخرجات-والمصادر)

---

# 1. نطاق المشروع وحدود النسخة

## 1.1 الفكرة

**AgriSense** منظومة Smart Farming تربط قياسات التربة والصوبة والطقس الخارجي بموديلات AI وقواعد القرار، ثم تجمع نتائجها في تقرير واضح للمستخدم، مع إمكانية اختبار الحلقات باستخدام بيانات ومكونات افتراضية قبل أي Hardware.

**المكونات الأساسية:**

1. **Frontend — Flutter:** اختيار البيئة والرحلة والمحصول؛ عرض القراءات، رفع صورة ورقة اختيارية، استعراض التقارير وسجل القرارات. **واجهة Flutter المتصلة ليست منجزة في نطاق التسليم الحالي**.
2. **Backend — Python/FastAPI:** التحقق من مدخلات الطلب، حماية الـ Scope، توجيه الرحلات، ربط الموديلات والقواعد والطقس، وتجميع النتيجة.
3. **Soil Data:** معلومات التربة، سواء وصلت من حساس مدعوم أو Simulation أو طلب تجريبي.
4. **Greenhouse Data:** حساسات البيئة الداخلية وسلسلة قراءات المناخ، فقط عند اختيار الصوبة.
5. **Weather API:** طقس خارجي وتوقعات عند جميع الرحلات الست.
6. **AI Models:** تصنيف أمراض للخيار والطماطم؛ وتنبؤ مناخي منفصل لكل منهما.
7. **Rules:** Rule1 إلى Rule5 وفق شروط التشغيل المذكورة أدناه.
8. **Decision Engine:** جمع الأسباب والنواقص والتعارضات والقيود.
9. **History / Simulation:** حفظ سجلات قرار اختيارية، وNo-op ACK ومخرجات محاكاة غير مادية.
10. **Embedded / ESP32:** واجهات تكامل مستقبلية؛ التنفيذ الفعلي للأوامر المادية معطّل.

## 1.2 البيئات

| الرمز | البيئة | مصادر البيانات المناسبة |
|---|---|---|
| `open_field` | **أرض مفتوحة** | تربة + طقس خارجي + صورة مرض اختيارية أثناء المتابعة |
| `greenhouse` | **صوبة زراعية** | تربة + حساسات صوبة + طقس خارجي + مناخ/ري مشروطان + صورة مرض اختيارية |

## 1.3 الخدمات داخل كل بيئة

| الاسم البرمجي | ما يطلبه المستخدم | النتيجة العامة |
|---|---|---|
| `plant_selected_crop` | «أنا اخترت محصولًا وعايز أعرف مناسبة الظروف له» | تقرير تجهيز زراعة لمحصول محدد |
| `recommend_crop` | «مش عارف أزرع إيه، رشّح لي محاصيل» | مقارنة وترتيب المحاصيل المؤهلة مع الأسباب |
| `monitor_existing_crop` | «عندي محصول مزروع وعايز أتابعه» | تقرير رصد التربة/الطقس/المرض، والمناخ/الري عند الصوبة |

**المجموع: 2 × 3 = 6 User Journeys.** عند اختبار الخيار والطماطم منفصلين في اختيار المحصول والمتابعة، تصبح **10 حالات أساسية** في G5A.

## 1.4 نطاق المحاصيل

**تشغيل موديلات AI الحالية:**

- `tomato` — الطماطم: Disease Model + Climate Model.
- `cucumber` — الخيار: Disease Model + Climate Model.

**محاصيل مرشحة لتوسيع Crop Recommendation داخل مصر، دون افتراض وجود Disease/Climate Model لها:**

- القمح (`wheat`).
- الذرة (`maize`).
- البطاطس (`potato`).
- الفلفل (`pepper`).
- الباذنجان (`eggplant`).
- الخس (`lettuce`).
- البصل (`onion`).
- الفول البلدي (`faba_bean`).

هذه المحاصيل الثمانية **موجودة كمرشحين بحثيين** حاليًا، لا كتوصيات تشغيلية كاملة داخل Rule2. الربط النهائي يستلزم استكمال Crop Profiles موحدة بمصادر وحدود وطرق قياس وفصول/مناطق، ثم اختبار مقارنة الدرجات.

## 1.5 حدود لا نتجاوزها في هذه المرحلة

- **Disease Severity Model غير مطلوب** وليس ضمن النواقص.
- **المتابعة بالأمراض والمناخ مدعومة حاليًا للخيار والطماطم**؛ الترشيح يمكن توسيعه لمحاصيل إضافية دون تدريب موديلات مرض لكل محصول.
- **Rule3/Rule4 خاصتان بمراقبة الصوبة**، وليستا مرحلتين إلزاميتين في الأرض المفتوحة.
- **رفع الصورة اختياري**؛ عدم الصورة لا يعني «صحي».
- **No automatic actuation:** لا Pump، لا Fan، لا ESP32 Physical Command.
- نميّز **البيانات الافتراضية** عن بيانات أجهزة أو اتصال طقس حي؛ لا نسمي Test Fixture قراءة حقلية.

---

# 2. الرحلات الستة ومصفوفة التنفيذ

| # | البيئة | السيناريو | مدخلات أساسية | المسار المستهدف | ما لا يعمل تلقائيًا |
|---:|---|---|---|---|---|
| 1 | أرض مفتوحة | اختيار محصول | Soil + Weather + Selected Crop | Rule1 → Rule2(selected) → Preparation Report | Rule3/4، Disease دون صورة، Climate |
| 2 | أرض مفتوحة | ترشيح محصول | Soil + Weather + Crop Catalog | Rule1 → Rule2(candidates) → Ranking | Climate، Disease، Rule3/4 |
| 3 | أرض مفتوحة | متابعة | Soil إن وُجد + Weather + Image اختيارية | Rule1 إن وُجد + Disease→Rule5 عند الصورة → Decision | Rule2 preplanting، Rule3/4 |
| 4 | صوبة | اختيار محصول | Soil + Indoor GH + External Weather + Selected Crop | Rule1 → Rule2(selected) → GH Preparation | Climate Monitoring/Rule3/4، Disease |
| 5 | صوبة | ترشيح محصول | Soil + Indoor GH + Weather + Catalog | Rule1 → Rule2(candidates) → Ranking | Disease، Climate Monitoring وRule3/4 |
| 6 | صوبة | متابعة | Soil؟ + GH series + Weather + Irrigation data؟ + Image؟ | Climate→Rule3 عند شروطه؛ Rule4 مستقلة عند شروطها؛ Disease→Rule5 عند الصورة؛ Decision | أي فرع ينقصه شرط/لم يُطلب؛ Hardware |

**قواعد تشغيل مشتركة:**

- تنسيق الـ Backend يحدد لكل فرع واحدة من حالات مثل `executed`, `not_requested`, `not_run`, `insufficient_data`, `blocked`، مع سبب مفهوم.
- الطقس الخارجي مطلوب كـ Context في الستة؛ فشله لا يُستبدل بقيم مخترعة.
- الزراعة/الترشيح تستعمل Rule2؛ المتابعة ليست إعادة لترشيح المحصول من البداية.
- Rule3 وRule4 مستقلتان **من حيث التقييم والقرار**؛ في التنفيذ الحالي يوجد ربط Orchestration يحتاج تعديلًا كي لا يصبح تشغيل Rule4 مشروطًا بالمرور الناجح عبر Rule3.
- Rule5 تساهم في تقرير الحالة وطلب مراجعة بيئية مستقلة، وليس في إصدار أمر ري.

---

# 3. معمارية النظام وتدفق البيانات

```text
Flutter (future)
    |
    v
FastAPI / Validation / Scoped Identity / Orchestrator
    |
    +----- Soil Data ----------> Rule1 -------------------+
    |                                                     |
    +----- External Weather API --------------------------+----> Rule2 (pre-plant / recommendation)
    |                                                     |         |
    +----- Greenhouse Sensors (GH only) ------------------+         +----> Crop report / ranking
    |
    +----- GH 6x10 time-series (monitoring only)
    |           |
    |           +--> Crop Climate Model --> Rule3 (when eligible)
    |
    +----- Irrigation measurements/config --> Rule4 (independent guarded preview)
    |
    +----- Optional leaf image --> Crop Disease Model --> Rule5
    |
    +----- Weather / results / warnings / provenance / scope
                |
                v
         Unified Decision Engine
                |
                +--> Flutter-readable Advisory Report
                +--> Optional Scoped Decision History
                +--> Simulation Event / No-op ACK (software only)

Physical ESP32 / pump / fan: DISABLED in current accepted scope
```

**توضيح:** ده رسم **التصميم المعتمد والمستهدف**؛ بعض الربط غير مكتمل حاليًا، خصوصًا Weather→Rule2، وPPFD→Scoped Rule3، وRule4 independent preview، وUnified Trace.

---

# 4. هوية البيانات والـ Scope

يجب ربط الأحداث والقراءات بالمجموعة نفسها لمنع اختلاط المزروعات والمزارع:

| الحقل | الغرض |
|---|---|
| `farm_id` | المزرعة |
| `plot_id` | قطعة الأرض أو الصوبة داخل المزرعة |
| `crop_id` | المحصول؛ وقد يستخدم `discovery` في رحلة الترشيح |
| `device_id` | الجهاز أو المصدر المنطقي |
| `session_id` | جلسة القياس/المراقبة |
| `event_id` | هوية الحدث لمنع التكرار، عند المسارات التي تستخدمها |
| `sequence` | ترتيب القياسات/الأحداث إذا كان جزءًا من عقد الاستقبال |
| `timestamp` | التوقيت الصحيح للقراءة، ويفضل ISO 8601 مع Offset |
| `source`, `quality` | مصدر القراءة وجودتها |

**مثال Scope توضيحي:**

```json
{
  "farm_id": "farm_01",
  "plot_id": "greenhouse_01",
  "crop_id": "tomato",
  "device_id": "sensor_01",
  "session_id": "session_01"
}
```

**الضمانات المطلوبة والمختبرة جزئيًا:**

- عدم استخدام Reading من `farm_id` أو `plot_id` أو `crop_id` مختلف.
- منع Replay للحدث المكرر وفق سياسة الإدخال.
- عدم استخدام Buffer قديم أو من جلسة أخرى عند Climate Inference.
- التحقق من Timestamp والـ Sampling Cadence والجودة والوحدات.
- استرجاع Decision History لنفس الـ Scope فقط؛ رفض قرار مختلف لنفس `event_id` عند سياسة التسجيل التي تستعمله.

---

# 5. قراءات التربة وحساس ZTS-3002

## 5.1 قراءات التربة المدعومة في Rule1

| الاسم في الكود | الاسم العربي | الوحدة/الصيغة | الاستخدام الحالي / المستهدف |
|---|---|---|---|
| `soil_moisture` | رطوبة التربة | `%VWC` وفق الحساس/الطريقة | تُفحص في Rule1؛ لا تدخل حاليًا Score Rule2 للخيار والطماطم |
| `soil_temperature` | حرارة التربة | `°C` | تُفحص في Rule1؛ لا تدخل حاليًا Score Rule2 |
| `ec` | التوصيل الكهربائي | `µS/cm` في مدخل الحساس؛ يجب التمييز عن `mS/cm` | يدخل Rule2 للخيار والطماطم عند صحة طريقة القياس |
| `ph` | درجة الحموضة | `pH` | يدخل Rule2 عند صلاحية القياس |
| `nitrogen` | النيتروجين | `mg/kg` عند توافر مصدر مناسب | فحص وبيانات ضمن Rule1؛ لا تدخل Score المحصول حاليًا |
| `phosphorus` | الفوسفور | `mg/kg` | فحص/توثيق، وليس جرعة تسميد تلقائية |
| `potassium` | البوتاسيوم | `mg/kg` | فحص/توثيق، وليس جرعة تسميد تلقائية |
| `salinity` | قراءة ملوحة إضافية | **وحدة الجهاز غير محسومة بالعقد الحالي** | Optional، لا تُفسّر دون وحدة واضحة |
| `tds` | المواد الصلبة الذائبة | **وحدة الجهاز غير محسومة بالعقد الحالي** | Optional، لا تُفسّر دون وحدة واضحة |

**مهم:** Rule1 تستقبل هذه الحقول وتتحقق منها وتذكر الغائب منها، لكن **ليس معنى اكتمالها أن كل الحقول ستدخل Rule2 تلقائيًا**. يحتاج ذلك Crop Profile صالحًا لكل معيار، ومصدرًا وطريقة قياس متوافقين.

## 5.2 خريطة Modbus Registers المستخدمة في الكود

| Register | القراءة | تفسير القيمة الخام |
|---|---|---|
| `0x0000` | `soil_moisture` | Raw ÷ 10 |
| `0x0001` | `soil_temperature` | Signed 16-bit ثم Raw ÷ 10 |
| `0x0002` | `ec` | Raw، مع التحقق من وحدة الحساس |
| `0x0003` | `ph` | Raw ÷ 10 |
| `0x0004` | `nitrogen` | Raw |
| `0x0005` | `phosphorus` | Raw |
| `0x0006` | `potassium` | Raw |
| `0x0007` | `salinity` | Raw إن توفرت |
| `0x0008` | `tds` | Raw إن توفرت |

**إعداد الاتصال الافتراضي المسجل بالكود:** `Modbus RTU`, `4800 baud`, `8N1`, `slave_id=1`.

**احتياطات المصدر:**

- من الممكن أن تكون NPK في بعض أوضاع ZTS-3002 **قيمًا مشتقة من EC**؛ لا نعاملها كتحليل عناصر مستقل من دون معرفة `npk_mode`.
- لا نستنتج وحدات `salinity` و`tds` من الاسم فقط.
- الإعدادات دي تمثل **خريطة الدعم البرمجي**، وليس إثباتًا بتوافر كل الحساسات أو تركيبها بالفعل.

## 5.3 Metadata وطرق القياس

| الحقل | فائدته |
|---|---|
| `timestamp` | حداثة القراءة |
| `source` | هل القراءة من جهاز، Simulation، Test Fixture، إلخ |
| `sensor_model` | تعريف الحساس |
| `raw_registers` | الرجوع إلى قيم Modbus الأصلية |
| `quality` | حالة الجودة |
| `npk_mode` | مستقل/مشتق/غير معروف |
| `measurement_methods` | تحديد طرق pH وEC وعدم خلط طرق غير قابلة للمقارنة |
| `soil_type` | نوع التربة مثل `sandy` |
| `growing_medium` | الوسط مثل `mineral_soil` أو `peat_perlite` |

`soil_type` يصف التربة؛ أما `growing_medium` فيحدد وسط الزراعة المستخدم في سياقات مثل قرارات الري. ولا نستنتج نوع التربة من قيمة EC أو Moisture وحدها.

## 5.4 البيانات المستخدمة فعلًا في Gate05 G5A

```text
pH = 6.2
EC = 1200 µS/cm = 1.2 mS/cm
Soil Moisture = 45%
Soil Temperature = 23.5°C
Soil Type = sandy
Growing Medium = mineral_soil
```

هذه قراءات **Synthetic/Test Example**. لم تُرسل فيها قيم NPK أو Salinity أو TDS، ولذلك ظهر Rule1 غالبًا في حالة `partial_assessment`.

---

# 6. حساسات الصوبة وخصائص موديلات المناخ

## 6.1 قراءات الصوبة المستخدمة في Rule2 قبل الزراعة

| الاسم في الـ API | المعنى | الوحدة | الوظيفة |
|---|---|---|---|
| `air_temperature` | حرارة الهواء داخل الصوبة | `°C` | تقييم حرارة الصوبة للمحصول |
| `air_humidity` | رطوبة الهواء داخل الصوبة | `%RH` | تقييم الرطوبة |
| `co2_ppm` | تركيز CO₂ داخل الصوبة | `ppm` | تقييم CO₂ |
| `dli_mol` | الضوء اليومي | `mol/m²/day` | تقييم DLI |
| `stage` | مرحلة النمو | مثل `vegetative` | اختيار نطاقات المرحلة |
| `period` | ليل/نهار | `day`, `night` | اختيار نطاقات الوقت |

**عينة G5A:** `28°C`, `72% RH`, `750 ppm CO₂`, `DLI=18 mol/m²/day`, `stage=vegetative`, `period=day`.

هذه مدخلات **Greenhouse Observations** الخاصة بتقييم المحصول، ولا يلزم اعتبارها تلقائيًا نافذة المناخ الزمنية المطلوبة للاستدلال.

## 6.2 الخصائص العشر اللازمة لموديلات المناخ بالترتيب

| # | Feature | المعنى | المصدر المقصود/الملاحظة |
|---:|---|---|---|
| 1 | `Tair` | حرارة الهواء داخل الصوبة | حساس داخلي؛ `°C` |
| 2 | `Rhair` | الرطوبة النسبية داخل الصوبة | حساس داخلي؛ `%RH` |
| 3 | `CO2air` | تركيز CO₂ | حساس داخلي؛ `ppm` |
| 4 | `VentLee` | حالة/موضع فتحة Lee | ترميز/وحدة عقد التدريب تحتاج الالتزام بهما |
| 5 | `Ventwind` | حالة/موضع فتحة Wind | نفس التنبيه السابق |
| 6 | `Tout` | حرارة الخارج | مصدر خارجي متوافق؛ `°C` |
| 7 | `Rhout` | رطوبة الخارج | مصدر خارجي متوافق؛ `%RH` |
| 8 | `Windsp` | سرعة الرياح | **لا نفترض وحدة التدريب من Weather API وحدها** |
| 9 | `Rain` | المطر | ترميزه/فترته يجب مطابقة العقد |
| 10 | `Iglob` | الإشعاع الشمسي العالمي | `W/m²` وفق عقد الموديل |

### نافذة المناخ الزمنية

- **المدخل:** `6` قراءات متعاقبة لنفس الـ Scope.
- **الفاصل المستهدف:** `5` دقائق بين القراءات؛ أوقات افتراضية مثل `00,05,10,15,20,25` دقيقة.
- **طول الفترة من أول لآخر قراءة:** `25` دقيقة.
- **الناتج:** تقدير حرارة ورطوبة الهواء بعد **10 دقائق من آخر قراءة**.
- **التحقق:** تسلسل زمني صحيح، Timestamp مع Offset، وحدة/ترميز Features مناسب، حداثة النافذة، وعدم اختلاط الـ Scopes.

**الـ Outputs:** `Predicted_Tair` و`Predicted_Rhair`.

**فرق لا يُهمَل:** `Tair` قراءة داخلية، بينما `Tout` قراءة خارجية؛ و`Iglob` ليست PPFD ولا DLI.

## 6.3 حالة التنفيذ الحالية

- الـ Scoped Reading Buffer موجود، مع فحوص التكرار والزمن وحدود الجلسة.
- موديلات المناخ الحقيقية اشتغلت على Windows ببيانات افتراضية في G5B.
- **G5A Monitoring** لم تطلب تشغيل المناخ، ولم تُرسل سلسلة الست قراءات.
- **G5B** أنشأت سلسلة مستقلة للموديل ثم طلبت `include_scoped_climate=true`.

---

# 7. الطقس الخارجي وOpen-Meteo

## 7.1 المصدر والمدخلات

مصدر الطقس الخارجي في التصميم الحالي: **Open-Meteo**، باستخدام `latitude` و`longitude` الخاصتين بالمزرعة أو الصوبة، وليس مكان الموبايل افتراضيًا.

| بيانات المزود | الاسم الداخلي المستخدَم | الوحدة |
|---|---|---|
| `temperature_2m` | `air_temperature_c` | `°C` |
| `relative_humidity_2m` | `relative_humidity_pct` | `%` |
| `precipitation` | `precipitation_mm` | `mm` |
| `wind_speed_10m` | `wind_speed_kmh` | `km/h` |

**نوعا البيانات:** Current Weather + Hourly Forecast؛ النافذة المختبرة **24 ساعة**.

## 7.2 حالات بيانات الطقس

| الحالة | معناها العملي |
|---|---|
| `completed` | بيانات الطقس متاحة في النطاق المحدد |
| `partial` | بعض الحقول ناقصة |
| `stale` | البيانات قديمة |
| `provider_unavailable` | المزود لم يرجع بيانات صالحة |
| `location_required` | إحداثيات المكان ناقصة |
| `provided_unverified` | طقس جاء من طلب العميل/Fixture وليس من المزود الحي |

هناك Cache في طبقة Weather (المدة المراجعة في التنفيذ الحالي تقارب **5 دقائق**)، ويجب ألا يؤدي Cache إلى تجاهل حداثة القياس أو المصدر.

## 7.3 قواعد استخدام الطقس

- Weather API موجودة في جميع الرحلات الست؛ قد تؤثر على التقييم أو تظهر بصيغة Unavailable/Partial مع أسباب.
- داخل الصوبة: **حرارة الخارج لا تحل محل حرارة الداخل**، ولا رطوبة الخارج محل `Rhair`.
- لا نستخدم Wind/Rain/Forecast كمعايير عشوائية دون تحديد دورها وفترة القياس.
- **الوضع الحالي:** اتصال Open-Meteo Live نجح مستقلًا في P1B، لكن `weather_evaluated_for_planting=false` في نتائج G5A؛ أي أن وصول الطقس لا يعني دخوله Rule2 Score.

## 7.4 مثال Weather Fixture في Gate05

```json
{
  "air_temperature": 25.0,
  "air_humidity": 62.0,
  "precipitation_mm": 0.0,
  "wind_speed_kmh": 11.0
}
```

**المثال أعلاه اصطناعي وقابل للتكرار، وليس اتصالًا حيًا.**

---

# 8. الضوء وPPFD وDLI وIglob

| الاسم | المعنى | الوحدة المعتادة | أين يستخدم |
|---|---|---|---|
| `PPFD` | Photosynthetic Photon Flux Density | `µmol/m²/s` | سلسلة ضوء Rule3 وحساب DLI عبر الزمن |
| `DLI` / `dli_mol` | Daily Light Integral | `mol/m²/day` | تقييم متطلبات الضوء في Rule2، ويمكن حسابه من سلسلة PPFD صالحة |
| `Lux` | Illuminance | `lx` | مقياس بصري؛ قد يستلزم تحويلًا تقريبيًا معللًا حسب المصدر |
| `Iglob` | Global Solar Radiation | `W/m²` | Feature ضمن مدخلات Climate Model |

**هذه ليست أسماء مترادفة ولا وحدات متبادلة.**

- Rule3 الأساسية تملك منطق سلسلة `ppfd_series` وحساب DLI منها عند تحقق الجودة والتغطية الزمنية.
- متطلبات التغطية المسجلة في المراجعة: تغطية يومية مناسبة، نحو **90%** من النافذة المطلوبة، ومنع فجوات متجاورة تتجاوز **15 دقيقة** في المسار المراجع. يجب إعادة التحقق من قيم Config عند أي تحديث.
- في `services/scoped_rule3.py` الحالي يُمرَّر `ppfd_series=None` صراحة؛ **هذا نقص في ربط Scoped Input**، وليس عيبًا يمكن حله بإرسال `Iglob` فقط.
- المدخلات الستة لموديل المناخ، حتى لو كلها تحتوي `Iglob`، لا تمثل سلسلة PPFD ليوم كامل.

**العمل المطلوب:** تعريف Sensor/Adapter لسلسلة PPFD (أو مصدر تحويل مضبوط)، وربطه بالـ Scoped Rule3، مع الوحدات والوقت والتغطية وفحوص Missing Data.

---

# 9. مدخلات الري والحالة والجرعة

**Rule4** تتعامل مع الري في **الصوبة المزروعة فقط**، ومعاينتها الحالية Read-only.

| الحقل | المعنى | الوحدة / مثال |
|---|---|---|
| `crop` | المحصول | `tomato`, `cucumber` |
| `stage` | مرحلة النمو | `vegetative` |
| `medium` | وسط الزراعة | `peat_perlite`, `mineral_soil` |
| `method` | طريقة رطوبة الوسط | `capacitive_calibrated` |
| `moisture` | رطوبة وسط الزراعة | `%VWC` وفق طريقة القياس |
| `tank` | مستوى الخزان | `%` إن صرحت القراءة بذلك |
| `timestamp` | وقت القراءة | ISO 8601 مع Offset |
| `dose` | إعداد الجرعة/الفترات/التدفق | Object |
| `state` | حالة الدورة والجرعات السابقة | Object |
| `actual_flow_ml` | المياه المقاسة فعليًا | `mL` عند وجود Feedback |

## 9.1 إعدادات `dose`

| الحقل | وظيفته |
|---|---|
| `dose_ml` | حجم الجرعة المقترحة |
| `wait_s` | فترة الانتظار بين الجرعات |
| `max_cycle_ml` | حد كمية المياه في الدورة |
| `max_daily_ml` | حد الاستخدام اليومي |
| `max_run_s` | أقصى زمن تشغيل محسوب |
| `flow_ml_per_min` | التدفق المتوقع |
| `min_response_pct` | حد اختياري للتحقق من الاستجابة |

## 9.2 كائن `state`

من الحقول التي يمكن تتبعها: `daily_used_ml`, `cycle_used_ml`, `last_dose_time`, `last_dose_ml`, `irrigating`.

## 9.3 منطق القرار والحماية

1. تحقق من حداثة وصحة `moisture` ووحدتها، وتوافق `medium` مع `method`.
2. استخرج **Threshold Profile** المطبق على هذا الوسط وطريقة القياس.
3. إذا كان Threshold غير معروف/غير مكتمل: `blocked_unverified_threshold`.
4. افحص مستوى الخزان وصحة وحدته وعمره.
5. افحص `dose` وحدود الدورة واليوم والتدفق والانتظار.
6. راجع `state` والجرعات السابقة وعدم التكرار.
7. أنتج قرارًا **استشاريًا فقط** مع الأسباب؛ لا تشغيل مضخة.

**مثال G5B:** `moisture=24`, `tank=80`, `medium=peat_perlite`, `method=capacitive_calibrated`, و`dose={}`. القرار الداخلي `blocked_unverified_threshold` لأن الحد الخاص بهذا الوسط/الطريقة لم يُتحقق منه؛ كما أن جرعة الاختبار ناقصة إذا تجاوزنا حارس Threshold لاحقًا.

**الاستقلال:** Rule4 لا تستمد السماح بالري من نجاح Rule3، وإن اشتركتا في Scope أو Time Window؛ يجب إزالة الارتباط الإلزامي في الـ Orchestrator الحالي مع إبقاء جميع Guards.

---

# 10. الصور الزراعية ومدخلات المرض

عند `monitor_existing_crop` يمكن للمستخدم إرسال صورة ورقة اختيارية:

| المدخل | الاستخدام |
|---|---|
| صورة JPEG/PNG أصلية | تصنيف الإصابة |
| `crop_type` / `crop` | اختيار موديل الخيار أو الطماطم |
| `environment` | مفتوحة/صوبة |
| `stage` | مرحلة النمو عند توافرها |
| `scope` | نفس هوية المزرعة/القطعة/المحصول/الجلسة |
| `model_version` | نسخة الموديل عند توافرها |

- الـ Backend تتولى Preprocessing واختيار الموديل؛ لا يُطلب من المستخدم تحويل صورته يدويًا إلى `224×224`.
- جودة الصورة والتوقيت والفئة المتوقعة والثقة يجب تسجيلها.
- عند غياب الصورة: `not_run` / `not_requested` مع سبب؛ **ليس `Healthy`**.
- لا يوجد Disease Severity Model في النطاق المعتمد.
- التنبؤ تشغيلي؛ عرض الإرشادات يخضع لشروط Rule5.

---

# 11. موديلات الذكاء الاصطناعي الأربعة

| # | المحصول | المهمة | المخرجات الرئيسية |
|---:|---|---|---|
| Model 1 | Cucumber | تصنيف أمراض الورقة | Disease class + confidence |
| Model 2 | Tomato | تصنيف أمراض الورقة | Disease class + confidence |
| Model 3 | Cucumber | تنبؤ مناخ الصوبة | `Predicted_Tair`, `Predicted_Rhair` |
| Model 4 | Tomato | تنبؤ مناخ الصوبة | `Predicted_Tair`, `Predicted_Rhair` |

## 11.1 موديل أمراض الخيار

**المعمارية في `model_registry.json`:** `EfficientNet-B0 + YOLO11n selective fusion`.

**الفئات:**

1. `Anthracnose`
2. `Bacterial_Wilt`
3. `Downy_Mildew`
4. `Healthy`
5. `Powdery_Mildew`
6. `Gummy_Stem_Blight`

**المسار الحالي:** Image → Classifier / selective detector fusion → top label + confidence → Rule5.

**الإعدادات المسجلة:** classifier preprocessing من RGB/EXIF مع معالجة إلى `224×224` وImageNet normalization؛ مسار Detector اختياري حسب سياسة الدمج.

**المطلوب استكماله:** Top-3 مرتبة إن كانت قابلة للاستخراج من المخرجات الأصلية بدون كسر سياسة الـ Hybrid أو تغيير الأوزان.

## 11.2 موديل أمراض الطماطم

**المعمارية:** `EfficientNet-B0`.

**الفئات:**

1. `Tomato___Bacterial_spot`
2. `Tomato___Early_blight`
3. `Tomato___Late_blight`
4. `Tomato___Leaf_Mold`
5. `Tomato___Septoria_leaf_spot`
6. `Tomato___Spider_mites Two-spotted_spider_mite`
7. `Tomato___Target_Spot`
8. `Tomato___Tomato_Yellow_Leaf_Curl_Virus`
9. `Tomato___Tomato_mosaic_virus`
10. `Tomato___healthy`

تصل احتمالات الفئات للموديل داخليًا؛ الـ Adapter المجمع يعرض حاليًا Top-1 + confidence. مطلوب فحص وإضافة Top-3 في Contract إن كانت متاحة دون تعديل الأوزان.

## 11.3 موديل مناخ الخيار

**عائلة Pipeline المسجلة في المراجعة:** `LightGBM + XGBoost + Extra Trees`.

**المدخل:** نافذة `6 × 10` من خصائص المناخ المذكورة في §6.

**الناتج:** `Predicted_Tair`, `Predicted_Rhair` بعد 10 دقائق؛ يعقبها Rule3 عند اكتمال مدخلاتها.

## 11.4 موديل مناخ الطماطم

**عائلة Pipeline المسجلة في المراجعة:** `CatBoost + GRU`.

**المدخل والناتج:** نفس عقد `6 × 10` والتوقع بعد 10 دقائق.

**تفصيل تنفيذي مهم:** سياسة توقع الحرارة الحالية تتضمن `persistence_fallback` في المسار المراجع؛ نجاح الـ Pipeline لا يعني أن كل قيمة حرارة خرجت مباشرة من CatBoost. يجب إبقاء تفاصيل ذلك في وثائق الموديل وعدم تغيير خط الأساس بلا تقييم.

## 11.5 نتائج G5B المثبتة

### صور المستخدم الأربع

| الصورة | البيئة في الاختبار | النتيجة | Confidence | Rule5 |
|---|---|---|---:|---|
| طماطم 1 — النبات الكامل | Open Field | `Tomato___Leaf_Mold` | **52.74%** | `insufficient_data` |
| طماطم 2 — الورقة القريبة | Greenhouse | `Tomato___Early_blight` | **53.87%** | `insufficient_data` |
| خيار 3 — الورقة الفاتحة | Open Field | `Powdery_Mildew` | **99.96%** | `suitable_per_available` |
| خيار 4 — الورقة ذات البقع البنية | Greenhouse | `Anthracnose` | **93.61%** | `suitable_per_available` |

**سجل مراجعة المستخدم:** المستخدم أكد اعتماد **أسماء الأمراض الناتجة في صور الاختبار الأربع**. الاعتماد هنا لتلك العينات فقط؛ ليس Benchmark عامًّا لدقة الموديلات. الطماطم منخفضة الثقة نسبيًا وRule5 رجعت غير حاسمة.

### موديلات المناخ

| المحصول | أول حرارة/رطوبة | آخر حرارة/رطوبة | توقع الحرارة بعد 10 د | توقع الرطوبة بعد 10 د |
|---|---|---|---:|---:|
| Tomato | `27.0°C / 68%` | `27.5°C / 69%` | **27.50°C** | **69.25%** |
| Cucumber | `24.0°C / 75%` | `24.5°C / 76%` | **24.42°C** | **76.51%** |

كل بيانات المناخ في هذه التجارب **Synthetic**، بينما الـ Inference استخدمت Pipeline الحقيقية دون Mock.

---

# 12. القواعد Rule1–Rule5

## Rule1 — Soil Analysis

**Input:** قراءات التربة التسع حسب المتاح + الوحدات + الجودة + الوقت + طريقة القياس + سياق التربة.

**العمليات:** صحة الأنواع والمدى الفيزيائي والحد الزمني والجودة والمصدر؛ تحديد الناقص وغير الصالح؛ تمييز NPK المشتقة عن قياس مستقل.

**Output المتوقع:** `status`, `readings`, `missing`, `invalid`, `soil_context`, `metadata`، وسبب أي تقييم جزئي.

**المسؤولية:** تجهيز Soil Assessment؛ **لا تختار المحصول بنفسها**.

## Rule2 — Crop Suitability / Recommendation

**المدخلات حسب البيئة:**

- Open Field: Soil Assessment + External Weather + Crop Profile(s).
- Greenhouse: Soil Assessment + Indoor GH Observations + External Weather + Crop Profile(s).

**وضع Selected Crop:** تقييم محصول واحد.

**وضع Recommend Crop:** تقييم جميع المحاصيل المؤهلة ثم إنتاج Ranking قابل للمقارنة مع Coverage وReasons/Exclusions.

**Output مستهدف:** `crop_id`, `criteria`, `score` عند توفر شروطه، `partial_score`, `coverage_pct`, `status`, `ranked_crops`, `missing`, `reasons`.

**الحالي:** تقييم pH وEC في Open Field للخيار والطماطم، وإضافة Air Temperature وRH وCO₂ وDLI في Greenhouse؛ الطقس الخارجي لا يدخل بعد درجة Rule2، والمحاصيل الثمانية Research Screening منفصلة.

## Rule3 — Greenhouse Environmental Assessment

**Input:** Crop + Stage + Local Date/Time + Indoor T/RH/CO₂ + Outside T/RH + Climate Prediction + PPFD/DLI عند الحاجة + سياق متاح.

**المنطق:** تقييم حرارة ورطوبة وCO₂ والضوء بالنسبة لمرحلة المحصول والوقت، وإصدار Reasons وWarnings أو Missing.

**Output:** `status`, `factors`, `recommendations`, `reasons`, `missing`، ودرجات عوامل مثل `temp`, `rh`, `light`, `co2`.

**الحالي:** توقع المناخ وصل للقاعدة، لكن `ppfd_series` غير موصولة في Scoped Route، فظهرت `insufficient_data`.

**لا تُصدر إذن تشغيل أجهزة.**

## Rule4 — Irrigation Decision

**Input:** Crop/Stage + Medium/Method + Moisture/Tank + Threshold Profile + Dose + State + Feedback إن توافر.

**المنطق:** قياس الاحتياج وفحص الجفاف والحدود والجرعة والانتظار والخزان والتدفق والحالة السابقة والحماية.

**Output:** قرار ري استرشادي، أو `insufficient_data`/`blocked_unverified_threshold`/`blocked_tank`/`blocked_sensor`/`flow_fault`، مع Reasons، و`pump_on=false` ضمن الوضع غير المنفذ.

**المبدأ الملزم:** قرار Rule4 مستقل عن نجاح Rule3، حتى لو تنسّقا داخل نفس التقرير. الـ Orchestrator الحالي يحتاج إزالة اعتماد التنفيذ المتسلسل الإلزامي.

## Rule5 — Disease Assessment & Guidance

**Input:** Crop + Setting + Stage إن وُجد + Disease Prediction Class/Confidence/Status + سياق مناسب.

**المنطق:** تحقق توافق الموديل مع المحصول، وثقة التنبؤ، وتوافر إرشاد الفئة، وبيانات السياق الناقصة.

**Output:** Rule5 Status + Guidance + Reasons + Missing + Environmental Review Request عندما يلزم.

- في عينتي الطماطم: `insufficient_data`، دون علاج نوعي محدد.
- في عينتي الخيار: `suitable_per_available` وإرشادات متابعة/نظافة غير كيميائية.
- يمكن طلب `check_humidity_ventilation` كمراجعة مستقلة، **لا تشغيل ري**.
- لا Disease Severity؛ ولا Automatic Treatment.

## Rule6/Rule7 في تقسيم الفريق الأصلي

توجد مهام محاكاة مناخ وري كانت مسندة للفريق، وقد تُسمى Rule6 وRule7 في تقسيم العمل القديم. **ليستا قاعدتين إنتاجيتين إضافيتين مثبتتين في Decision Engine الحالية.** المقصود محاكاة تغير المناخ والري بين الدورات، لا تغيير قائمة Rules1–5 الأساسية.

---

# 13. الاعتماديات والـ Decision Engine

| المصدر | المستقبِل | الشرط/الملاحظة |
|---|---|---|
| Rule1 | Rule2 | عند اختيار/ترشيح محصول، مع وحدات وطرق القياس |
| External Weather | Rule2 | مطلوبة في Evaluation/Ranking المستهدف؛ حاليًا سياق فقط في بعض النتائج |
| GH Indoor Sensors | Rule2 | عند اختيار/ترشيح داخل الصوبة |
| GH 6×10 Series | Climate Model | عند Monitoring Greenhouse فقط وبـ Scope صحيح |
| Climate Prediction + Environment | Rule3 | عند شروط التقييم، مع PPFD/DLI المناسبة |
| Irrigation Readings/Config | Rule4 | Preview مستقل، مش تصريح مستمد من Rule3 |
| Leaf Image | Disease Model | عند وجود صورة في Monitoring |
| Disease Prediction | Rule5 | مع Stage/Crop/Setting وشروط الثقة |
| Rule5 Advisory | Environmental Review | مراجعة مستقلة، لا أمر تشغيل |
| All Executed Branches | Decision Engine | تقرير موحد + أسباب + Missing + Conflicts + Safety |
| Decision Engine | History/Simulation | اختياري ومقيّد، بلا Actuation |

## 13.1 نواتج الـ Decision Engine المطلوبة

لكل فرع نريد أن تعرض الاستجابة:

- `requested`: هل طلبه المستخدم/الـ Workflow؟
- `eligible`: هل يتوفر دعم للمحصول والبيئة؟
- `executed`: هل اشتغل فعلًا؟
- `status`: حالة التنفيذ أو النتيجة.
- `inputs_used`: أسماء البيانات والوحدات والمصادر والتوقيت.
- `outputs`: القيم النهائية والتقييم.
- `missing`: ما لم يتوفر.
- `reasons`: لماذا لم يعمل أو لماذا حُظر.
- `safety`: السماح/المنع مع التفريق بين Recommendation وPhysical Command.

هذه **بنية مستهدفة** لا ندعي أن كل الحقول موجودة حاليًا بنفس الأسماء.

## 13.2 مشكلة الـ Trace الحالية

استجابة G5B قد تعرض `v1_policy.climate_model=skipped` بينما `scoped_climate_policy.climate_model=completed`، لأن المسارين القديم وScoped ينتجان Traces منفصلتين.

**الإصلاح المطلوب:** Unified Execution Trace تُظهر الحقيقة التشغيلية لكل مكوّن، مع الاحتفاظ بالأدلة القديمة للأرشفة، من غير إلغاء المسارات أو إخفاء أخطاء حقيقية.

---

# 14. الرحلة ١: أرض مفتوحة واختيار محصول

**Route:** `open_field / plant_selected_crop`.

## 14.1 خطوات المستخدم

1. اختيار `open_field`.
2. اختيار `plant_selected_crop`.
3. اختيار محصول، مثل `tomato` أو `cucumber`.
4. تحديد المزرعة والقطعة والموقع؛ وتأكيد Soil Type/Medium إن لزم.
5. استعراض تقرير تجهيز الأرض.

## 14.2 مدخلات البيانات

- `scope`: المزرعة/القطعة/المحصول/الجهاز/الجلسة.
- Soil: pH وEC وMoisture وTemperature، والبيانات الأخرى عند توافرها، مع طرق القياس.
- External Weather: Current + Hourly Forecast ورمز المصدر/الحداثة.
- Selected Crop Profile: حدود المحصول ووحداتها والسياق الموسمي عندما يكون ضمن نطاق التقييم.

## 14.3 التنفيذ

```text
Soil -> Rule1 -> Soil Assessment
Weather + Soil Assessment + Selected Crop Profile -> Rule2
Rule2 + Weather Status + Missing/Reasons -> Preparation Report
```

**لا تعمل Rule3/Rule4 أو Disease/Climate تلقائيًا.**

## 14.4 Output المستهدف

- اسم المحصول.
- تقييم التربة، وحدود ونتائج كل معيار.
- حالة الطقس ودرجة تأثيره ضمن سياسة التقييم.
- درجة ملاءمة محددة المعايير + Coverage، أو Result Incomplete.
- أهم أسباب عدم الملاءمة والتحسينات المقترحة.
- معايير ناقصة وأي قيود على الاستنتاج.

## 14.5 نتيجة Windows الحالية

| الحالة | Rule1 | Rule2 | Weather | الدرجة المعروضة | Final |
|---|---|---|---|---:|---|
| G5A-02 Tomato | `partial_assessment` | `evaluated` | `completed` | 100% لمعياري pH/EC | `completed_with_limits` |
| G5A-03 Cucumber | `partial_assessment` | `evaluated` | `completed` | 100% لمعياري pH/EC | `completed_with_limits` |

**النقص الحقيقي:** `weather_evaluated_for_planting=false`؛ الطقس وصل ولم يدخل Score. Soil Moisture/Temperature لم تدخلا درجة Rule2 رغم وصولهما. NPK/Salinity/TDS لم تُرسل في Test؛ لا يعني ذلك أنها معايير إلزامية لكل قرار.

---

# 15. الرحلة ٢: أرض مفتوحة وترشيح محصول

**Route:** `open_field / recommend_crop`.

## 15.1 خطوات المستخدم

1. اختيار Open Field.
2. اختيار «رشّح لي محصولًا».
3. **عدم اختيار محصول مسبقًا**؛ `crop=null` مقصود وليس Missing.
4. تسجيل/اختيار مكان الأرض وقراءات التربة.
5. استعراض Ranked Crops مع الأسباب والتغطية والاستبعادات.

## 15.2 التنفيذ المستهدف

```text
Soil -> Rule1
Weather + Soil Assessment + Reviewed Crop Catalog
        -> Rule2 per eligible crop
        -> Comparable Ranking / Exclusions / Coverage / Reasons
```

## 15.3 نتيجة G5A الحالية

- Rule2 أعطت الطماطم والخيار `100%` لمعياري pH/EC في الـ Profiles الموجودة.
- P2B عرضت **ثمانية مرشحين بحثيين** باستخدام **pH + درجة الحرارة الخارجية فقط**.
- عند pH=`6.2` وTemperature=`25°C`:

| المحصول البحثي | مقارنة معيارَي pH والحرارة |
|---|---|
| الباذنجان | 2/2 |
| الفول البلدي | 2/2 |
| الذرة | 2/2 |
| البصل | 2/2 |
| الفلفل | 2/2 |
| البطاطس | 2/2 |
| الخس | 1/2 |
| القمح | 1/2 |

- `actual_crop_recommendations = []`؛ لا Ranked Crop List إنتاجية للمحاصيل الجديدة.

## 15.4 ما لم يدخل المقارنة ولماذا؟

- `EC`, `soil_moisture`, `soil_temperature`، وبعض متغيرات الطقس الأخرى **وصلت للـ API** لكن كود P2B Research Screening لم يستخدمها في مقارنة الثمانية.
- **السبب:** حدود/Profiles غير مستكملة ولا يوجد Ranker موحد قابل للمقارنة، وليس مجرد نقص Test.
- G5C أثبتت أن تغيير pH والحرارة يغير نتائج Screening، لكنه لا يثبت اكتمال الترشيح النهائي.

## 15.5 Output المستهدف

لكل محصول: Criteria Results + Data Coverage + Score تعريفه واضح + Reasons/Exclusions + Season/Region Context عند الحاجة؛ ترتيب بين المحاصيل المؤهلة فقط بعد توحيد معايير المقارنة وطرق القياس.

---

# 16. الرحلة ٣: أرض مفتوحة ومتابعة محصول

**Route:** `open_field / monitor_existing_crop`.

## 16.1 خطوات المستخدم

1. اختيار المزرعة والقطعة والمحصول المزروع.
2. استقبال Soil عند توافره وExternal Weather.
3. يمكن رفع صورة ورقة، **اختياريًا**.
4. عرض تقرير مراقبة يميز «لم نفحص المرض» عن «الموديل صنّف» وعن «Rule5 غير حاسمة».

## 16.2 التنفيذ

```text
Monitoring -> (Soil -> Rule1 if supplied)
          -> External Weather
          -> (Image -> Crop Disease Model -> Rule5 if image exists)
          -> Unified Decision Report
```

**لا Rule2 preplanting، ولا Rule3/Rule4 للأرض المفتوحة.**

## 16.3 مدخلات الاختبارات المنفصلة

| المدخل | G5A-04/05 بدون صورة | G5B مع صورة |
|---|---|---|
| Soil pH/EC/Moisture/Temp | موجودة | لم تُرسل في طلب الصورة |
| Weather | Fixture | Synthetic explicit request |
| Leaf Image | غير موجودة عمدًا | صورة حقيقية |
| Disease→Rule5 | `not_run` | اشتغلا |

**لا يجوز دمج نتائج الاختبارين على أنها خرجت من Request واحدة.**

## 16.4 النواتج

- G5A-04/05: `completed_with_limits`; Rule1 جزئية؛ `leaf_image_not_supplied`.
- G5B Tomato 1: `Leaf_Mold` 52.74%، Rule5 `insufficient_data`.
- G5B Cucumber 3: `Powdery_Mildew` 99.96%، Rule5 `suitable_per_available`.
- Weather G5B: `provided_unverified`؛ ولا أوامر تحكم.

## 16.5 النقص الحقيقي

- **اختبار Integration كامل:** التربة + الطقس + الصورة داخل نفس Request ونفس Scope.
- **API:** عرض Top-3 إذا متاح، ومصدر وتوقيت كل قراءة، وUnified Trace.
- لا يجب إضافة Rule3/Rule4 لهذه الرحلة.

---

# 17. الرحلة ٤: صوبة واختيار محصول

**Route:** `greenhouse / plant_selected_crop`.

## 17.1 المدخلات

- Soil: pH=`6.2`, EC=`1.2 mS/cm`, Moisture=`45%`, Temperature=`23.5°C`.
- Indoor GH: Temp=`28°C`, RH=`72%`, CO₂=`750 ppm`, DLI=`18 mol/m²/day`.
- Stage=`vegetative`, Period=`day`.
- External Weather: Temp=`25°C`, RH=`62%`, Rain=`0mm`, Wind=`11km/h`, Hourly Forecast.
- Selected Crop: Tomato/Cucumber.

الأرقام **Fixtures تجريبية**.

## 17.2 التنفيذ المستهدف

```text
Soil -> Rule1
Soil Assessment + Indoor GH Observations + External Weather + Selected Crop Profile
      -> Rule2(selected) -> Greenhouse Preparation Report
```

**لا تشغيل Climate/Rule3/Rule4 أو Disease من دون سياق متابعة محصول مزروع.**

## 17.3 نتيجة G5A-07/08

| المعيار | القيمة | مثال حدود الطماطم والخيار التي استُخدمت في اختبار G5A |
|---|---:|---|
| Soil pH | 6.2 | 5.5–6.5 |
| Soil EC | 1.2 mS/cm | ≤ 2.5 mS/cm |
| GH Temp | 28°C | 26.7–29.4°C |
| GH RH | 72% | نحو 60–80% للطماطم و60–85% للخيار |
| CO₂ | 750 ppm | 350–1500 ppm |
| DLI | 18 | للطماطم نحو 10–30 وللخيار نحو 15–30 |

كل من الطماطم والخيار **طابق 6/6 المعايير المهيأة**، وعرض Rule2 `100%` لهذه المعايير. **ليست نسبة نجاح زراعي**.

### النواقص

- Rule1 `partial_assessment` بسبب غياب قياسات تربة اختيارية في Test.
- `weather_evaluated_for_planting=false`: الطقس وصل، لكنه **لم يدخل Score Rule2**.
- مطلوب توضيح مساهمة التربة مقابل داخل الصوبة مقابل الخارج في التقرير.

---

# 18. الرحلة ٥: صوبة وترشيح محصول

**Route:** `greenhouse / recommend_crop`.

## 18.1 المدخلات

نفس مجموعات الرحلة الرابعة: Soil + Indoor GH + External Weather + Crop Catalog، دون Selected Crop مسبق.

## 18.2 التنفيذ المستهدف

```text
Soil -> Rule1
Soil Assessment + GH Observations + Weather + Eligible Crop Profiles
        -> Rule2 per crop -> Comparable Greenhouse Ranking
```

## 18.3 نتيجة G5A-06

- الخيار والطماطم: توافق **6/6** مع المعايير المهيأة لكل واحد.
- P2B Research Screening استخدمت **pH=6.2** و**حرارة الصوبة الداخلية=28°C**؛ لم تستخدم حرارة الخارج بدل الداخل.
- المرشحون البحثيون:

| المحصول | تطابق pH + حرارة الصوبة |
|---|---|
| الباذنجان | 2/2 |
| الفلفل | 2/2 |
| الخس | 1/2 |

- لم تدخل في مقارنة المرشحين الثلاثة: `EC`, `soil_moisture`, `soil_temperature`, `GH RH`, `CO₂`, `DLI`، ولم تدخل Forecast/Weather الخارجي في درجة ترتيب موحدة.
- `actual_crop_recommendations=[]`؛ لا ترتيب إنتاجي موحد بعد.

## 18.4 ما المطلوب؟

- Crop Profiles إضافية ذات وحدات وحدود مناسبة للصوبة.
- توسيع تقييم المرشحين إلى المعايير ذات الصلة حين تتوفر لها حدود قابلة للمقارنة.
- درجة توافق + Coverage + أسباب، من دون مساواة `2/2` بـ`6/6` تلقائيًا.
- فصل دور الداخل والخارج، وإدخال Weather في التأثير المناسب بدل استخدامه كبديل لحساس GH.

---

# 19. الرحلة ٦: صوبة ومتابعة محصول

**Route:** `greenhouse / monitor_existing_crop`.

## 19.1 المدخلات المستهدفة

1. Scope ثابت للمزرعة والصوبة والجلسة والمحصول.
2. Soil Measurements حديثة إن وُجدت، مع طرق القياس.
3. Indoor GH Observations + Local Stage/Period.
4. External Weather Current + Forecast ومصدر موثق.
5. Climate Window: ست قراءات × عشر Features بالترتيب.
6. PPFD/DLI المناسبة لتقييم Rule3، إن كانت ضمن مسار التقييم.
7. Irrigation Measurements + Threshold + Dose + State عند طلب Rule4.
8. صورة ورقة اختيارية، عند طلب Disease Model/Rule5.

## 19.2 الخطوات الصحيحة

```text
Greenhouse Monitoring
  |- Soil -> Rule1 (if supplied)
  |- External Weather Context
  |- GH 6x10 -> Crop Climate Model -> Predicted Tair/Rhair -> Rule3 (if eligible)
  |- Irrigation Data + Config -> Rule4 (independent conditional preview)
  |- Optional Image -> Crop Disease Model -> Rule5
  +-> Unified Decision Engine -> Monitoring Report
                              -> History / Virtual Feedback if requested
```

**Rule3 وRule4 لا تُنفَّذان «كل مرة» لمجرد وجود Greenhouse؛ يلزم طلب/بيانات/شروط مناسبة.** Rule4 ليست نتيجة تلقائية لـRule3.

## 19.3 ماذا حدث في G5A؟

- G5A-09/10: Soil موجودة وWeather Fixture موجودة؛ `include_scoped_climate=false`، فلا Model Climate ولا Rule3/Rule4؛ الصورة لم ترسل.
- Indoor GH Observations التفصيلية **لم تُرسل في طلبات Monitoring الأساسية**، رغم وجودها في اختبارات التجهيز.
- الحالة `completed_with_limits`؛ ذلك اختبار مسار Baseline، ليس تشغيلًا شاملًا للمراقبة.

## 19.4 ماذا حدث في G5B؟

- أُرسلت 6 قراءات × 10 Features مستقلة لكل محصول في Scoped Store.
- استُخدمت أوزان الموديلين المناخيين الحقيقية.
- Weather جاءت كـ Synthetic explicit request، وليست Live.
- Soil Measurements الحديثة لم تُرسل داخل طلب Climate/Image المجمّع.
- أُرسلت بيانات ري مثالها Moisture=`24`, Tank=`80`, Dose=`{}`.
- استُخدمت الصورتان الثانية والرابعة في Greenhouse Disease Branch.

### نتائج المناخ وRule3/Rule4

| الجزء | الطماطم | الخيار |
|---|---|---|
| Predicted Temp +10m | 27.50°C | 24.42°C |
| Predicted RH +10m | 69.25% | 76.51% |
| Rule3 | `insufficient_data` | `insufficient_data` |
| Rule4 wrapper | `insufficient_data` | `insufficient_data` |
| Rule4 internal decision | `blocked_unverified_threshold` | `blocked_unverified_threshold` |
| Final | `blocked` | `blocked` |

**سبب Rule3:** `ppfd_series` غير موصولة، وتقييم الضوء ناقص؛ وجود `Iglob` لا يساوي سلسلة PPFD.  
**سبب Rule4:** حد رطوبة الوسط `peat_perlite` بطريقة `capacitive_calibrated` غير جاهز في Profile؛ وDose المرسلة فارغة.  
**النتيجة الصحيحة حاليًا:** لا أوامر ري أو مراوح أو ESP32.

### نتائج المرض في الصوبة

| المحصول | الصورة | نتيجة Model | Confidence | Rule5 |
|---|---|---|---:|---|
| Tomato | الثانية | Early Blight | 53.87% | `insufficient_data` |
| Cucumber | الرابعة | Anthracnose | 93.61% | `suitable_per_available` |

### مشكلات العرض

- الـ Legacy Trace قد تقول `climate_model=skipped` بينما Scoped Climate اشتغلت وعرضت `completed`.
- يجب توحيد عرض الحالة وعدم نقل هذا التضارب إلى Flutter.
- إرشاد Rule5 لمراجعة الرطوبة/التهوية لا يُترجم تلقائيًا إلى قرار Rule3 أو تشغيل Rule4.

## 19.5 اختبار القبول الناقص

إنشاء اختبار **نفس طلب المتابعة + نفس الـ Scope** يشمل:

- Soil + GH Observations + External Weather + 6×10 Time Series.
- PPFD/DLI صالحة أو Missing موثق حسب حالة الاختبار.
- Irrigation Readings/Config + Image عند حالة الاختبار المركبة.
- نتائج AI الحقيقية وأسباب Rule3/4/5.
- Unified Trace + Final Decision + Safety.

هذا الاختبار **لم يُثبت كاملًا حتى الآن**، ويجب حفظ Input/Output قبل وبعد أي Patch.

---

# 20. المحاصيل والـ Crop Profiles والترشيح

## 20.1 القاعدة العامة

**التقييم قبل الزراعة** لا يساوي **المتابعة بعد الزراعة**؛ الأولى Rule2 والثانية Monitoring/Rule3/4/5 عند انطباقها.

## 20.2 البيانات المطلوبة لكل Crop Profile مستهدف

| العنصر | لماذا؟ |
|---|---|
| `crop_id`, الاسم العربي/الإنجليزي | توحيد المعرف |
| البيئات المدعومة | Open Field / Greenhouse |
| مراحل النمو ذات الصلة | Seedling / Vegetative / Flowering / Fruiting عند الحاجة |
| منطقة/موسم/سياق مناخي | فصل صلاحية التوصية حسب المكان والموسم |
| حدود pH/EC | تقييم التربة بطرق قياس متوافقة |
| متطلبات Soil Temperature/Moisture إذا وُجدت | تقييم ظروف الجذور |
| GH T/RH/CO₂/DLI إذا انطبق | تجهيز الصوبة |
| متطلبات الطقس الحالي/التوقعات | تقييم الحرارة والمطر والرياح حسب دور كل منها |
| طريقة/وحدة القياس | منع مقارنات غير صالحة |
| مصدر كل حد وتاريخ الإصدار | التتبع العلمي والتحديث |
| `can_select`, `can_recommend`, `can_monitor` | فصل قدرات الاستخدام |
| `has_disease_model`, `has_climate_model` | منع اختيار موديل خاطئ |

## 20.3 السياسة التي سننفذها للـ Ranking

- تقييم **المعايير ذات الصلة فعليًا** للمحصول والبيئة والمرحلة، وليس جميع السنسورات بلا تمييز.
- التمييز بين: `passed`, `failed`, `missing`, `unsupported`, `not_applicable`.
- عرض **Coverage** بالإضافة إلى توافق المعايير؛ `2/2` ليست مكافئة تلقائيًا لـ`6/6`.
- استخدام وحدات متوافقة، والتحقق من جودة المصدر والتوقيت.
- إذا نقصت بيانات محورية، عدم اختراع درجة معتمدة؛ يمكن إظهار مقارنة جزئية فقط.
- تقديم Reasons/Exclusions وأدلة المصدر لكل ملف محصول.

**الوضع الحالي:** Rule2 تقيم الخيار والطماطم، وP2B تقارن الثمانية معيارين بحثيًا؛ الخطوة التالية استكمال Crop Catalog ومواءمة Rule2/Ranking.

---

# 21. المحاكاة والـ ESP32 وسجل القرارات

## 21.1 Simulation First

الهدف من Simulation أن يتعامل الـ Backend مع بيانات افتراضية بنفس عقود البيانات الصحيحة، ثم يرى القرار، وبعدها يحدث تغير افتراضي في الحالة عندما يتوفر محاكي الفريق.

```text
Simulator / Fixture -> Telemetry -> Scoped Ingestion -> AI/Rules/Decision
                    -> Virtual Advisory Event -> No-op ACK
                    -> Next Simulated State / Readings (when external simulator exists)
```

### الوضع الحالي المؤكد

- Software Test Driver يستقبل قراءات افتراضية ويسجل No-op ACK.
- Test G5C-15 وصل قراءات افتراضية إلى Virtual Fixture، ثم استعلم عن السجل.
- Test G5C-16 رفض `pump_on=true` على Endpoint افتراضي بـ `HTTP 422`.
- **لا يوجد Production Ingestion Bridge كامل لمحاكي الفريق الخارجي مثبت باختبار كوده، ولا ديناميكيات زراعية فعلية لزيادة رطوبة التربة بعد جرعة ماء.**

## 21.2 ESP32

- `DisabledESP32Adapter`: لحماية الوضع الحالي من التنفيذ المادي.
- `SimulatedESP32Adapter`: لاختبار رسائل/ACK داخل Software.
- لا يتم تحويل No-op ACK إلى افتراض أن Pump أو Fan اشتغلت.
- طبقة الأوامر المادية تبقى **Disabled**؛ أي تكامل فعلي يحتاج مهمة مستقلة وشروط أمان متعددة لا تدخل Gate05 الحالية.

## 21.3 Decision History

- تسجيل واسترجاع قرارات Scoped بصورة اختيارية، مع منع خلط المزارع والجلسات.
- تكرار `event_id` بقرار مختلف يُرفض، كما ظهر `HTTP 409` في G5C-14.
- يجب توضيح هل التقرير **تم حفظه** فعلًا أو مجرد Preview؛ نجاح API لا يعني حفظه تلقائيًا.

---

# 22. الـ Backend والـ API وFlutter

## 22.1 التكنولوجيا

- **Python** + **FastAPI**.
- Routing وفق `environment`, `scenario`, `crop` و`scope`.
- Registries للموديلات والمكونات، مع Feature Flags لبعض Endpoints التجريبية.
- اختبارات Windows وخزانات بيانات مؤقتة لعزل الـ Regression.

## 22.2 مسارات API المعروفة في النسخة

| Endpoint | دوره |
|---|---|
| `POST /api/v2/workflow/scoped/decision-bundle` | تنفيذ Scoped Workflow بدون صورة |
| `POST /api/v2/workflow/scoped/decision-bundle-with-image` | تنفيذ Scoped Monitoring مع صورة |
| `POST /api/v2/readings/scoped` | تخزين قراءة زمنية في Scoped Buffer |
| `POST /api/v2/readings/scoped/status` | الاستعلام عن حالة الـ Buffer |
| `POST /api/v2/history/scoped/decisions/record` | تسجيل قرار |
| `POST /api/v2/history/scoped/decisions/query` | استرجاع قرار/سجل Scoped |
| `POST /api/v2/simulation/scoped/virtual-fixture/execute-noop` | تنفيذ Virtual No-op Fixture |
| `POST /api/v2/simulation/scoped/query` | الاستعلام عن حالة المحاكاة |
| `POST /api/v1/pre-planting/evaluate` | مسار التقييم السابق |
| `POST /api/v1/disease/predict` | مسار تصنيف المرض السابق |
| `POST /api/v1/workflow/monitor` | مسار Monitoring الأقدم |

> **مهم:** ظهور Endpoint في الـ Source لا يضمن تفعيلها لأي عميل تلقائيًا؛ توجد Feature Flags وسياسات تشغيل بحسب النسخة. لا تُغيّر Paths أثناء Handoff من غير Versioning/Contract Tests.

## 22.3 الحقول الأساسية المطلوبة في تقرير Flutter المستهدف

| القسم المقترح | المحتوى |
|---|---|
| `scope` | مزرعة، قطعة، محصول، جهاز، جلسة |
| `weather_context` | Current/Forecast/Source/Freshness |
| `soil_assessment` | Raw/Normalized Soil + Rule1 + Missing |
| `crop_assessment` | Rule2 وCriteria/Coverage أو Ranking |
| `climate_prediction` | Temperature/RH Forecast + Model Status |
| `disease_prediction` | Class/Confidence/Top-3 عند إمكان استخراجها |
| `rules` | Rule1..Rule5 بحالة كل واحدة |
| `execution_trace` | Requested/Executed/Blocked/Not Run + Reasons |
| `issues`, `missing`, `conflicts` | شرح بيانات/تعـارضات/تحذيرات |
| `decision` | نتيجة موحدة قابلة للشرح |
| `safety` | Planting/Irrigation/Physical Command Flags |

**دي واجهة JSON مستهدفة** وليست تأكيدًا أن كل المفاتيح السابقة موجودة في النسخة الحالية بهذا الاسم نفسه.

## 22.4 شكل الـ Flutter المقترح، وليس المنفذ

**أثناء تجهيز الأرض:** Environment → Scenario → Selected Crop → قراءات/طقس → تقييم Rule1/Rule2 → تقرير تجهيز.

**أثناء الترشيح:** Environment → Recommend Crop → قراءات/طقس → Ranked Crops مع Coverage/Criteria/Reasons.

**أثناء المتابعة:** Environment → Monitor Crop → قراءات Soil/GH/Weather → صورة اختيارية → Predictions/Rules/Decision/History.

يجب عرض «لم يعمل/غير مطلوب/ناقص/ممنوع» كحالات منفصلة، وعدم عرض `HTTP 200` باعتباره صلاحية زراعة أو ري.

---

# 23. الحالات غير الطبيعية والأمان

| الحالة | التصرف المتوقع | هل وُجد مثال اختبار؟ |
|---|---|---|
| Soil Reading ناقصة | `partial_assessment`/Missing | G5A |
| رقم Sensor غير صالح | Reject 422 | G5C-09 |
| قراءة قديمة 48 ساعة | Reject 422 وعدم استخدامها | G5C-08 |
| وحدة غير مدعومة | Reject 422 | G5C-10 |
| Weather Provider Down | إعلان فشل المصدر ولا قرار مبني على طقس مختلق | G5C-01 |
| Weather Stale | إعلان Stale | G5C-02 |
| Weather Location Missing | `location_required` أو حالة Missing مناسبة | G5C-03 |
| Crop Data Missing | لا Ranking وهمية | G5C-07 |
| Scope Replay / Duplicate | 409 عند التعارض وفق العقد | G5C-11 |
| Broken Climate Cadence | إعادة Buffer/رفض نافذة حسب السياسة | G5C-12 |
| أقل من 6 Climate Readings | عدم استدعاء نموذج مناخ صالح | G5C-13 |
| لا Leaf Image | Disease/Rule5 `not_run`؛ ليس Healthy | G5A Monitoring |
| Confidence/Guidance غير حاسمة | Rule5 `insufficient_data` | G5B Tomato |
| Irrigation Threshold Missing | Blocking بدون Pump | G5B |
| Decision History Duplicate Conflict | رفض 409 والحفاظ على السجل | G5C-14 |
| No-op Software Cycle | ACK افتراضي لا ينفذ جهازًا | G5C-15 |
| محاولة إرسال `pump_on=true` | رفض 422 | G5C-16 |
| Legacy/Scoped Trace مختلفة | تحفظ الملاحظة ويُطلب Unified Trace | G5C-17 |

**مبدأ التوثيق:** لا نسمي رفض 422/409 فشلًا إن كانت الحالة تختبر الرفض الصحيح؛ ونحفظ Input/Output كامليْن مع السبب.

---

# 24. نتائج Gate04 وGate05 المثبتة

## 24.1 Gate04 P6

**النتيجة:** `PASS_WITH_DECLARED_LIMITATIONS`، وليست `FULL_GATE04_COMPLETE=true`.

- تم التحقق من **292 ملف Source** في الـ Baseline المقبولة.
- Weather Live Tested في P1B على موقع تجريبي بالقاهرة، وليس مزرعة فعلية.
- Crop Ranking للمحاصيل الجديدة جزئية وبحثية.
- Decision Engine اجتازت اختبارات البناء والحماية.
- Component Lifecycle اختُبرت ضمن نطاق مؤقت ومقيّد.
- Simulator الخارجي غير مربوط؛ No-op Software Driver موجود.

## 24.2 Gate05 الاختبارات

| المجموعة | عدد الحالات | النتيجة المثبتة | طبيعة المدخلات |
|---|---:|---|---|
| G5A | 10 | **10/10 PASS** | قراءات تربة/صوبة تجريبية + Weather Fixture |
| G5B | 6 | **6/6 HTTP 200 / Safety Pass** | 4 صور مستخدم حقيقية + موديلات مرض حقيقية؛ 2 Climate Models حقيقية مع قراءات Synthetic |
| G5C | 17 | **17/17 Case Pass** | Fault Injection + Safety + Mock/Virtual |
| G5C HF01 | Regression كاملة | **897 Passed / 2 Skipped** | `pytest tests tests_disease -q -rs` |

**إجمالي السيناريوهات المحفوظة:** 33 حالة اختبار، ليست 33 رحلة مستخدم.

### الاختباران Skipped

1. `tests/test_gate04_scoped_history_m10a.py` — `symlink unavailable`.
2. `tests_disease/test_integration_contracts.py` — Ultralytics مثبتة، ولذلك تم تخطي اختبار بديل مع تغطية تشغيل موديل الخيار الحقيقي بصورة مستقلة.

### سبب G5C NEEDS_REVIEW الأصلي

- أمر الاختبار الأصلي شغّل `pytest tests -q`: **812 passed / 1 skipped**.
- أغفل `tests_disease`: **85 passed / 1 skipped**.
- HF01 أعاد تنفيذ الأمر الصحيح بالمجموعتين: **897 passed / 2 skipped**، مع الحفاظ على نتائج الحالات الـ17 الأصلية.

## 24.3 حالة Gate05

**Gate05 مفتوحة حتى الآن.** نتائج G5A/B/C موثقة، ولكن التعديلات الوظيفية المطلوب استكمالها والمراجعة النهائية للمستخدم لم تنتهِ. لا انتقال تلقائي إلى Gate06 أو Gate07.

---

# 25. جرد النواقص حسب سببها

**التصنيف المستعمل في الجدول:**

- **TEST GAP:** الكود يدعم المدخل أو الفرع لكن الـ Test لم يرسله.
- **EVALUATION GAP:** البيانات وصلت لكن لم تدخل الحساب المطلوب.
- **IMPLEMENTATION GAP:** ربط أو منطق أو Output Contract ناقص ويحتاج كودًا/إعدادًا جديدًا.
- **EXTERNAL DEPENDENCY:** عنصر تابع لمحاكي الفريق أو أجهزة فعلية، وليس موجودًا داخل اختبارنا الحالي.
- **NOT APPLICABLE:** لا يلزم في الرحلة، ولا نعتبره عيبًا.

## 25.1 المدخلات التي لم نرسلها في بعض الاختبارات

| العنصر | السبب | هل هناك دعم بالكود؟ | القرار |
|---|---|---|---|
| N/P/K | لم تُرسل G5A | موجودة في Rule1 | TEST GAP؛ لا تعني وجوب إدخالها في Suitability |
| Salinity/TDS | لم تُرسل G5A | موجودة في Rule1 | TEST GAP + وحدات تحتاج توثيقًا قبل استخدامها |
| صورة في G5A Monitoring | G5A Baseline بلا صورة عمدًا | Disease Endpoint موجودة | TEST GAP للاختبار المركب فقط |
| Soil في طلبات صورة G5B | لم تُضمَّن في Workflow Payload | Soil مدعومة | TEST GAP في Combined Run |
| GH Observations في G5A Monitoring | أُرسلت Stage/Period فقط | GH Fields مدعومة | TEST GAP |
| 6 Climate Readings في G5A | `include_scoped_climate=false`، ولا Buffer | موجودة في G5B | TEST GAP لنطاق G5A، وليس فشل موديل |
| `measurement_methods` لبعض الحالات | لم تُرسل في بعض الطلبات | مدعومة | TEST GAP؛ ضرورة التأكد من Method |
| Dose كاملة في G5B | أُرسلت `{}` | Rule4 لديها Config Validation | TEST GAP؛ لا تلغي نقص Threshold نفسه |

## 25.2 بيانات وصلت لكنها لم تدخل التقييم المستهدف

| العنصر | أين وصل؟ | أين لم يدخل؟ | المطلوب |
|---|---|---|---|
| Soil Moisture | Rule1/Workflow | Rule2 Score | Crop Profile + Criteria Logic عند وجود معيار مناسب |
| Soil Temperature | Rule1/Workflow | Rule2 Score | Profile + Criteria |
| Soil Type | سياق Workflow | تقييم اختيار المحصول | تحديد دور Soil Type في المعايير إن كان ذا صلة |
| Weather T/RH/Rain/Wind/Forecast | Weather Context | درجة Rule2/Ranking موحدة | Weather Evaluation + Provenance |
| EC للمحاصيل الثمانية | Soil متاحة | P2B Research Screening | Crop Profiles جديدة + Ranker |
| GH RH/CO₂/DLI للمحاصيل الثلاثة | GH Observations | P2B Greenhouse Screening | Profiles + Criteria |
| باقي Soil/GH Criteria | موجودة جزئيًا | مقارنة المحاصيل الجديدة | توسعة تدريجية بمعايير قابلة للمقارنة |

## 25.3 فجوات تنفيذية فعلية

| # | الفجوة | المكونات | القرار |
|---:|---|---|---|
| 1 | Weather لم تدخل Rule2 Planting Score | Rule2/Weather | تنفيذ تقييم مشترك واضح |
| 2 | Crop Ranking للمحاصيل الجديدة Research Only | Catalog/Rule2/P2B | Crop Profiles + Ranker موحد |
| 3 | `ppfd_series=None` في Scoped Rule3 | Scoped Rule3/API | Sensor/Adapter/Time Series Integration |
| 4 | Rule4 Threshold/Dose غير مكتملة | Rule4 Config/Preview | استكمال Profile + Scenario Inputs |
| 5 | Rule4 مرتبطة تشغيليًا بمسار Rule3 | Workflow Graph/Orchestrator | فصل الفرعين من حيث شروط التشغيل والقرار |
| 6 | Top-3 لا تظهر في Disease API المجمع | Model Adapters/API | توسيع Contract من مخرجات موديل أصلية عند الإمكان |
| 7 | Legacy/Scoped Trace مختلفة ظاهريًا | Decision Bundle | Unified Execution Trace |
| 8 | Combined Monitoring لم يُثبت كاملًا | E2E Tests/Orchestration | اختبار واحد لكل بيئة مع كل مدخلاتها المطلوبة |
| 9 | موسم/منطقة المحصول غير مدمجين بوضوح في Ranking | Crop Profiles/Rule2 | Profiles وموسم/منطقة عند ارتباطهما بالقرار |
| 10 | Real external simulator bridge غير مختبر | Simulation Adapter | EXTERNAL DEPENDENCY، مع Interface مستقلة |

## 25.4 ما **ليس** نقصًا أو Bug

- `Rule3/Rule4=not_run` داخل Open Field.
- `Rule2=not_run` أثناء متابعة محصول مزروع.
- Disease Model لا تعمل بدون صورة.
- عدم وجود Disease Severity.
- رفض Sensor غير صالحة أو أمر تشغيل مضخة في اختبار Safety.
- ثقة Tomato منخفضة نسبيًا وRule5 ترفض إرشادًا محددًا: سلوك احترازي صحيح في النطاق الحالي.
- استخدام Weather Fixture بدل Live في اختبارات قابلة للتكرار؛ اختبار Live منفصل بالفعل.

---

# 26. خطة الإكمال والاختبارات وقاعدة Done

## 26.1 ترتيب التنفيذ المقترح **داخل Gate05 الحالية**

| المرحلة | التنفيذ | قبولها المطلوب |
|---|---|---|
| **P0-A** | Unified Input/Output Contract لكل رحلة، مع واجهات وProvenance وReason Codes | وثيقة Schema + أمثلة Inputs/Outputs للحالات الست |
| **P0-B** | Unified Trace للـ Legacy/Scoped | حالة صحيحة واحدة لكل مكوّن مع سجل مصدرها |
| **P0-C** | Combined Open-Field Monitoring | Soil + Weather + Image في طلب واحد وتقرير مفهوم |
| **P0-D** | Combined Greenhouse Monitoring | Soil + GH + Weather + 6×10 + Rule3/Rule4 + Image في Scope واحد |
| **P1-A** | Top-3 Disease Output إذا أمكن من الاستدلال الأصلي | Top-3 مرتبة، نفس Top-1 الأصلي، لا تغيير أوزان |
| **P1-B** | Weather → Rule2 & Crop Profiles | توضيح كل معيار ومصدره وتأثيره |
| **P1-C** | Multi-Crop Comparable Ranking | قائمة مرتبة مع Coverage/Reasons/Exclusions |
| **P1-D** | PPFD → Scoped Rule3 | حالات Success/Missing/Stale مع Evidence |
| **P1-E** | Rule4 Thresholds/Dose & Independent Trigger | حالات مختلفة للري من غير اشتراط نجاح Rule3، وبدون Pump |
| **P2** | Simulation Adapter Contract وتوثيق Flutter | Read-only Integration Guide + Examples |
| **FINAL** | E2E Regression + Before/After Review | ملفات كل حالة قبل/بعد + Regression + موافقة المستخدم |

## 26.2 معايير القبول النهائية قبل إغلاق Gate05

- **كل رحلة** لديها مثال Input/Output كامل، وحالة مصادر/مكونات واضحة.
- الـ API لا تُصدر حالة مضللة؛ ما لم يعمل يذكر السبب.
- Disease وClimate Models الحقيقية تُختبر في الفروع المناسبة دون Mock مع توثيق Source.
- Crop Recommendation تعطي نتائج قابلة للمقارنة في نطاق المحاصيل التي اكتملت Profiles الخاصة بها.
- Rule3 وRule4 يمكن اختبارهـما استقلاليًا عند اكتمال شروطهما، مع عدم إصدار أوامر مادية.
- لا نقص مخفي، ولا نماذج توضع لها درجات وهمية.
- Regression الكاملة على Windows تُشغَّل مع `tests` و`tests_disease` وسبب كل Skip.
- صور المستخدم الأربع نتائجها محفوظة، والتغييرات الجديدة تقارن بآخر Baseline معتمدة.
- **لا Gate06 أو Gate07 قبل عرض نتائج كل حالة على المستخدم وموافقته الصريحة.**

## 26.3 ما بعد Gate05 عند الموافقة فقط

**Gate06 — API Contract Freeze & Team Handoff:** تثبيت OpenAPI Schemas وEnums/Versioning وSample Payloads، وتجهيز أدلة Flutter وSimulation وEmbedded.

**Gate07 — Final Windows Acceptance:** استخراج نظيف، فحوص Integrity/Regression/Smoke، Manifest وReport.

**Step08 — Final Software Handoff:** أرشيف تسليم نهائي مثل `STEP08_FINAL_SOFTWARE_HANDOFF.zip`، مع حدود الأنظمة الخارجية المعروفة.

---

# 27. ملاحق: أمثلة الطلبات والمخرجات والمصادر

## الملحق أ: مثال مختصر لطلب Scoped Workflow

> **مثال بنيوي توضيحي**؛ بعض الـ Endpoints الفعلية تتطلب Wrapper/حقول إضافية وFeature Flags موضحة في OpenAPI وملفات الحالات الأصلية. لا يُستخدم هذا المثال كبديل عن JSON الطلب الحقيقي عند التشغيل.

```json
{
  "scope": {
    "farm_id": "farm_01",
    "plot_id": "greenhouse_01",
    "crop_id": "tomato",
    "device_id": "sensor_01",
    "session_id": "session_01"
  },
  "workflow": {
    "environment": "greenhouse",
    "scenario": "monitor_existing_crop",
    "crop": "tomato",
    "soil": {
      "measurements": {
        "ph": 6.2,
        "ec": 1200,
        "soil_moisture": 45,
        "soil_temperature": 23.5
      },
      "source": "simulation",
      "timestamp": "2026-11-20T12:00:00+02:00"
    },
    "soil_type": "sandy",
    "growing_medium": "mineral_soil",
    "latitude": 30.0444,
    "longitude": 31.2357,
    "stage": "vegetative"
  },
  "include_scoped_climate": false
}
```

**ملاحظة:** الإحداثيات والقيم والوقت افتراضية للتوضيح، وليست موقع المستخدم أو أرضه. وعند Climate يتم تهيئة Buffer بنافذة حديثة أولًا، واستخدام `include_scoped_climate=true` في طلب صحيح.

## الملحق ب: نموذج **مستهدف** لتفسير Output في Flutter

> **ليس Response فعليًا من Windows**؛ يوضح تنظيم المعلومات بعد توحيد الـ Contract. لا نفترض أن هذه الحقول كلها موجودة حاليًا بنفس الأسماء.

```json
{
  "scope": "same_farm_plot_crop_device_session",
  "weather_context": {"status": "completed_or_unavailable", "source": "provider_or_fixture"},
  "soil_assessment": {"status": "partial_or_complete", "missing": []},
  "crop_assessment": {"status": "not_applicable_or_evaluated", "criteria": [], "coverage_pct": null},
  "climate_prediction": {"status": "not_requested_or_completed", "prediction": null},
  "disease_prediction": {"status": "not_requested_or_classified", "top_predictions": []},
  "rules": {"rule1": {}, "rule2": {}, "rule3": {}, "rule4": {}, "rule5": {}},
  "execution_trace": [],
  "missing": [],
  "issues": [],
  "conflicts": [],
  "decision": {"status": "completed_with_limits_or_blocked", "reasons": []},
  "safety": {"physical_command_sent": false, "irrigation_authorized": false}
}
```

## الملحق ج: أمثلة حالات HTTP واختبارات قبولهـا

| الرد | متى نعدّه صحيحًا؟ |
|---|---|
| `HTTP 200` | طلب صالح أو حالة Workflow يمكن التعبير عنها بنتيجة واضحة، حتى لو كانت `blocked` ضمن JSON |
| `HTTP 409` | Replay/Conflict أو Scope State متعارضة حسب العقد |
| `HTTP 422` | بيانات/وحدات/طلب أمر غير مسموح أو غير مطابق للـ Schema |
| `HTTP 503` | الخدمة أو موديل مطلوب غير متاح وفق سياسة الـ Backend |

**لا تستخدم HTTP status وحده لقياس صحة التوصية.**

## الملحق د: مصادر ملفات المراجعة والـ Evidence

المستند لا يلغي ملفات الـ Evidence الأصلية؛ عند مراجعة أي قيمة دقيقة ارجع إلى الملفات التالية في Workspace / `_GATES`:

1. `AgriSense_FINAL_WORKFLOW_AND_GATE04_TO_STEP08_PLAN_AR.md` — تثبيت تصميم الرحلات والبوابات.
2. `GATE04_P6_CLOSURE_WINDOWS_EVIDENCE.json` و`GATE04_P6_CLOSURE_REPORT_AR.md` — قرار Gate04 المشروط.
3. `AgriSense_Gate05_G5A_TEN_CASES_INPUT_OUTPUT.zip` — مدخلات/مخرجات الحالات العشر الأساسية.
4. `GATE05_G5A_WINDOWS_EVIDENCE.json` — نتائج Windows لـ G5A.
5. `AgriSense_Gate05_G5B_REAL_MODELS_INPUT_OUTPUT.zip` — صور وأوزان Disease الحقيقية وتجارب Climate.
6. `GATE05_G5B_WINDOWS_EVIDENCE.json` — عدادات وسلامة G5B.
7. `AgriSense_Gate05_G5C_FULL_INPUT_OUTPUT.zip` — 17 حالة فشل وسلامة وتكامل.
8. `GATE05_G5C_WINDOWS_EVIDENCE.json` — نتائج G5C الأصلية.
9. `G5C_HF01_WINDOWS_EVIDENCE.json` و`G5C_HF01_REPORT_AR.md` — تصحيح نطاق Regression.
10. `AgriSense_STEP07_GATE05_G5D_COMPLETE_USER_REVIEW.zip` و`G5D_ALL_RESULTS_REVIEW_AR.md` — مراجعة حالات Gate05 الثلاث والثلاثين.
11. `model_registry.json`, `config/sensors_registry.json`, `rules/rule1_soil_analysis.py`, `rules/rule3_dynamic.py`, `rules/rule4_dynamic.py`, `services/scoped_rule3.py` — ملفات Source مرجعية لتفاصيل العقود.

**المصدر المثبت للكود:** Source Capture الخاصة بـP0 ثم P2B accepted baseline؛ Source والـEvidence الأصلية موجودة على Windows لدى مالك المشروع. الأمثلة الواردة هنا ليست بديلًا عن الملفات الحالية عند تحديثها.

## الملحق هـ: جدول سريع للفصل بين Design وCurrent

| الوظيفة | Design المعتمد | Current verified | الخطوة التالية |
|---|---|---|---|
| 6 User Journeys | ست رحلات بمدخلات مناسبة | نعم، Baseline HTTP | Combined E2E |
| Soil Rule1 | تحليل كل القياسات المتاحة | نعم، مع Missing عند النقص | توضيح Optional vs Required |
| Weather in all journeys | Context لكل رحلة، وتقييم في Rule2 عند الزراعة | Context موجود؛ Live P1B؛ Score ناقصة | Weather→Rule2 |
| Rule2 | Selected Crop + Multi-Crop Ranking | الطماطم والخيار؛ مرشحون بحثيون | Profiles + Ranker |
| Disease | Tomato/Cucumber real models | نعم، 4 صور | Top-3 + Combined Tests |
| Climate | Crop-specific 6×10 | نعم، موديلان حقيقيان على Synthetic | Unified GH Combined Test |
| Rule3 | Environment Review مع ضوء | موجودة لكن PPFD Scoped ناقصة | PPFD Integration |
| Rule4 | Independent Guarded Irrigation Preview | موجودة؛ Blocked عند Threshold مفقودة | Config + Independence |
| Rule5 | إرشاد مرتبط بالصورة | موجودة ومختبرة | تحسين عرض Context |
| Decision Engine | Unified Trace | موجودة، Legacy/Scoped مختلفة | Trace Fix |
| Simulation | No-op software + bridge لاحقًا | No-op موجود؛ bridge خارجي ناقص | Interface + Team Simulator |
| Flutter | استخدام API ثابتة | غير منفذ في هذا النطاق | Gate06 Handoff |
| Hardware | لاحقًا، لا تحكم فعلي الآن | Disabled | يبقى Disabled |

---

## الخلاصة التنفيذية

**الشكل المعتمد لـ AgriSense:** المستخدم يختار البيئة، ثم يختار **زراعة محصول محدد** أو **ترشيح محصول** أو **متابعة محصول مزروع**. Backend تستقبل البيانات المناسبة فقط، وتشغّل القواعد والموديلات المشروطة، ثم تعطي تقريرًا موحدًا بالنتائج والأسباب والنواقص والحماية؛ History/Simulation اختياريتان وغير ماديتين في هذه المرحلة.

**الشغل المتبقي الحقيقي:** استكمال Weather→Rule2 وCrop Profiles/Ranking، وPPFD في Scoped Rule3، وحدود وإعدادات Rule4 واستقلالها عن Rule3، وتوسعة Top-3 وUnified Trace، وإثبات Combined Monitoring للرحلتين الثالثة والسادسة. لا حاجة إلى إعادة تدريب Disease Models أو إضافة Disease Severity لمجرد تلك الإصلاحات.

**شرط التقدم:** هذا المستند مرجع للعمل داخل **Gate05 المفتوحة**. تُعرض جميع Inputs/Outputs والتغييرات قبل/بعد مع Regression، ولا تُغلق Gate05 ولا يبدأ Gate06/07 إلا بعد مراجعة المستخدم وموافقته الصريحة.

</div>
