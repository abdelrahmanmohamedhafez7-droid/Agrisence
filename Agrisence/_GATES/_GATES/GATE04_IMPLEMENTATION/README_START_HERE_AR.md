# AgriSense Step07 — Gate04 / First implementation slice (M01/M02)

**الحالة:** CODE PATCH READY FOR USER WINDOWS ACCEPTANCE — ليست Gate04 مكتملة.

## الهدف

إضافة مسار أولي **منفذ فعليًا** لاستقبال قراءات نموذجية Simulation/Development **معزولة** حسب farm_id/plot_id/crop_id/device_id/session_id. يظل الـv1 API كما هو لتجنب كسر التطبيقات السابقة؛ لا تستخدم buffer الـv1 المشترك لعدة أراضٍ/أجهزة. هذا المسار الجديد ليس بديلًا عن ESP32 driver، ولا يربط التنبؤات أو الري حتى الآن.

## ما الذي تم تغييره؟

- **معدل** `api/app.py`: تسجيل v2 router فقط، مع عدم تغيير الدوال أو مسارات v1 القديمة.
- **جديد** `api/scoped_v2.py`: v2 endpoints، schema، منع التشغيل إلا عند تفعيل محلي صريح، وقصرها على loopback.
- **جديد** `services/scoped_readings.py`: buffers مستقلة، قفل threads، فحص تكرار events وتسلسل sequences، حاجز عدد النطاقات، والتعامل مع cadence restart.
- **جديد** `tests/test_gate04_scoped_v2.py`: 8 اختبارات للعزل والسلامة والتوافق.
- يحدث installer سجل `SHA256SUMS.txt` داخل Step07 **فقط**، ويحفظ النسخة الأصلية وapp.py في backup خارج المشروع داخل فولدر Gate04.

## ما الذي لم ينفذ بعد؟

- لا Weather auto-fetch، ولا Crop Catalog، ولا Decision Engine جديد.
- لا v2 scoped climate inference cycle، ولا scoped irrigation persistence.
- لا ESP32 transport أو actuator commands.
- المخزن scoped مؤقت في الذاكرة، يفقد البيانات عند إعادة تشغيل السيرفر، ومحدد بـ128 scope وTTL ساعة؛ ليس إنتاجيًا ولا له authentication. يحظر استخدامه على سيرفر عام.
- `.ready_for_future_scoped_inference` تعني وجود ست قراءات صحيحة فقط، **ولا تعني** أن التنبؤ أو التحقق الزراعي/الحساسات تم.
- نموذج البيانات هنا يتوقع **الخصائص العشر المهيأة أصلًا** بالـfeature contract. لا يحول وحدات حساسات خام، ولا يجوز إرساله ببيانات ESP32 غير معايرة.

## اختبار المراجعة المحلي المنفذ

على نسخة كاملة من ملفات المصدر والآثار الثقيلة المأخوذة من أرشيف Step06 المعتمد، بعد تطبيق Patch في نسخة عمل منفصلة:

- `python -m pytest -q -p no:cacheprovider tests tests_disease` → **402 passed** على Linux / Python 3.13. قد يكون على Windows عدد ناجح واحد أقل وSkip واحد إضافي بسبب وجود Ultralytics، طبقًا للـbaseline السابق.
- تجربة Installer في فولدر تجريبي يحاكي STEP07_ACTIVE → **PASS**.
- تجربة Windows verifier على ذلك الفولدر → **PASS**.
- هذه ليست نتيجة اختبارات Windows عند المستخدم؛ تشغيل الجهاز الخاص به مطلوب قبل اعتماد slice.

## تعليمات المستخدم

1. احفظ ZIP في `STEP07_ACTIVE\_GATES`، وليس داخل فولدر المشروع.
2. افتح File Explorer على `STEP07_ACTIVE\_GATES`، ثم اضغط شريط العنوان واكتب `powershell` واضغط Enter.
3. نفذ أوامر الفك والتطبيق والتحقق التي أرسلها المساعد. لا تنفذ Installer مرتين؛ هو يرفض إعادة التطبيق لحماية المشروع.
4. ارفع ملف `GATE04_M01_M02_WINDOWS_EVIDENCE.json` من فولدر `GATE04_IMPLEMENTATION`.

## مسارات API المضافة — DEVELOPMENT / LOCAL LOOPBACK ONLY

- `POST /api/v2/readings/scoped`: قراءة نموذجية واحدة بـscope وevent_id وsequence وtimestamp وsource وfeatures العشرة.
- `POST /api/v2/readings/scoped/status`: فحص عدد القراءات في scope واحد (لا يُرجع القيم).
- Default-off: يجب ضبط `AGRISENSE_ENABLE_DEV_SCOPED_V2=1` قبل تشغيل السيرفر محليًا إذا أردت التجربة اليدوية؛ فحص pytest نفسه يفعّله لكل حالة في نطاق الاختبار ويزيله بعدها.

### مثال Request (التوقيت من جهازك، أدناه مجرد illustration)

```json
{
  "scope": {
    "farm_id": "farm1", "plot_id": "plotA", "crop_id": "cucumber",
    "device_id": "sim1", "session_id": "run1"
  },
  "event_id": "obs-001", "sequence": 1,
  "timestamp": "2026-11-18T02:30:00+02:00",
  "source": "simulation",
  "features": {
    "Tair": 25, "Rhair": 65, "CO2air": 500,
    "VentLee": 0, "Ventwind": 0, "Tout": 22,
    "Rhout": 60, "Windsp": 2, "Rain": 0, "Iglob": 100
  }
}
```

**لا تستخدم أرقام المثال لتوجيه أجهزة.** هي بيانات اختبارات واجهة فقط.

## قاعدة السلامة

لا تلمس `FINAL_HANDOFF/AgriSense_Unified_Integration_V2_Step06_Windows_Accepted.zip`. أي اختلاف غير متوقع في البصمة يوقف Installer **قبل** تعديل المشروع. يحتفظ Installer بنسخة من `api/app.py` و`SHA256SUMS.txt` للرجوع عند الحاجة. لا يستبدل ملفات موديلات أو أصول الـAI.
