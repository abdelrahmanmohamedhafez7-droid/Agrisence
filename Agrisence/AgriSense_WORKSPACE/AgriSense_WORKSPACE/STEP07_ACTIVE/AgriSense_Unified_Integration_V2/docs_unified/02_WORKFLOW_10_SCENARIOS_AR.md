# الـWorkflow النهائي — 10 سيناريوهات

تبدأ الواجهة باختيار **Open Field / Greenhouse**، ثم أحد 3 سيناريوهات: `recommend_crop`، `plant_selected_crop`، `monitor_existing_crop`. في الحالة الثانية والثالثة يدعم V1 الخيار والطماطم. يرفض النظام المحصول المعطل/المجهول في Crop Profile.

| رقم | البيئة | السيناريو | مكونات التنفيذ | قيود مهمة |
|---|---|---|---|---|
| 1 | Open Field | ترشيح محصول | Rule1 تربة → Rule2 ترشيح + فحص مخاطر طقس اختياري | درجة Rule2 ليست درجة مشتركة مكتملة مع الطقس، لا ترخيص زراعة |
| 2 | Open Field | زرع طماطم | Rule1 → Rule2 تقييم طماطم + طقس نوعي | نقص الطقس يبقى موضحًا |
| 3 | Open Field | زرع خيار | Rule1 → Rule2 تقييم خيار + طقس نوعي | حدود محلية غير معتمدة |
| 4 | Open Field | متابعة طماطم | Rule1 مع قراءات تربة متاحة + سياق طقس + صورة طماطم → Rule5 عند الإرسال | لا تشغَّل Rule3/4 ولا موديل مناخ الصوبة |
| 5 | Open Field | متابعة خيار | نفس مسار 4 مع موديل الخيار | عدم وجود صورة يؤدي إلى awaiting_leaf_image |
| 6 | Greenhouse | ترشيح محصول | Rule1 + Greenhouse Observations → Rule2 | Rule3/4 للتحكم لا يعملان في Pre-Planting |
| 7 | Greenhouse | زرع طماطم | Rule1 + المشاهدات → Rule2 طماطم | لا مضخة ولا ML أثناء التهيئة |
| 8 | Greenhouse | زرع خيار | Rule1 + المشاهدات → Rule2 خيار | لا مضخة ولا ML أثناء التهيئة |
| 9 | Greenhouse | متابعة طماطم | Rule1 اختياري + 6 قراءات مناخ → Tomato climate → Rule3، وRule4 لو طلبت بيانات الري، وصورة → Rule5 | التنبؤ المناخي والمرض فرعان مستقلان اختيارًا |
| 10 | Greenhouse | متابعة خيار | كما في 9، باستخدام Cucumber climate وCucumber leaf image | يجب تحقق التوقيت والمدخلات |

## API الموحد
- `POST /api/v1/workflow/evaluate`: JSON اختيار البيئة والسيناريو. هذا المسار لا ينفذ تحليل الصورة؛ في المتابعة يعيد `awaiting_leaf_image`.
- `POST /api/v1/workflow/monitor`: Multipart، الحقل `request_json` يحوي نفس JSON (scenario=monitor_existing_crop) والحقل `file` صورة اختيارية. عند وجودها يُعاد استخدام Disease API الأصلي وRule5.
- `POST /api/v1/disease/predict`: العقد الأصلي لتحليل صورة واحدة.
- `POST /api/v1/pre-planting/evaluate`: واجهة الفريق الأصلية.
- `POST /api/v1/readings` ثم `POST /api/v1/cycle`: دورة الفريق للمناخ عبر السلسلة الزمنية.
- `GET /api/v1/workflow/plan`, `GET /api/v1/components`, `GET /api/v1/integration/status`, `GET /api/v1/iot/status`: عرض مخطط ومكونات وحالة النظام.

## سير البيانات والأخطاء
- بيانات 7-in-1 يمررها المستقبل عبر Sensor Adapter، ولا يمكن استنتاج قيم NPK الفعلية من صورة.
- درجة الحرارة والرطوبة الخارجية في الـOpen Field ليست بديلًا لتاريخ طقس وتنبؤ متعدد الأيام. `outdoor_weather_risk_screen` يعرض `potential_heat_stress` / `potential_cold_stress` أو نقص/عدم تهيئة؛ ليس قرار زراعة.
- مدخلات الصوبة تحتاج 6 قراءات زمنية متتابعة بإطار 5 دقائق/10 features، ولا تُختلق قراءات عند غيابها.
- الصورة غير الموجودة لا تولّد مرضًا، والصورة غير الصحيحة تُرفض، وعدم الحسم يمنع خطة علاج مرضي محددة.
- لا تنفذ API أي Actuators؛ Controller output مقترح فقط، لا اتصال فعلي بالمضخة.

### فرز المحاصيل للأرض المفتوحة
إضافة إلى تقييم Rule2 للتربة، يظهر `combined_advisory_ranking` بترتيب استشاري جزئي يجمع مؤشر مخاطر الحرارة لكل محصول مع ترتيب ملاءمة التربة. لا ينتج **Weather Score** مستندًا إلى معايير محلية؛ لا تفسّر هذا الفرز على أنه أفضل محصول نهائي.

## تحديث عينات المرحلة الثالثة
- أُضيفت `measurement_methods` (`soil_water_1:2` و`saturated_paste`) للسيناريوهات الستة قبل الزراعة حتى تُقيّم Rule 2 قراءات pH/EC فعليًا.
- أُضيفت قراءات حرارة ورطوبة وCO2 وإضاءة يومية تجريبية لسيناريوهات الصوبة قبل الزراعة؛ هي **Simulation**، لا حساسات حقيقية.
- عند إرسال `greenhouse_observations` منفردة لسيناريو المتابعة، يوضح الـResponse أنها لم تدخل قرار المناخ؛ استخدم `/readings` بست قراءات زمنية.
- نتائج التشغيل للسيناريوهات العشرة في `../reports/STEP03_TEN_SCENARIO_RESULTS.json`، وموضع الاختبارات `../tests/test_unified_workflow_phase3.py`.
